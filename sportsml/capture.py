"""Prospective observations of US two-way prices from The Odds API v4."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime, timedelta
import hashlib
from http.client import HTTPSConnection, HTTPException
import json
import math
import os
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

from . import credentials

DB = Path(__file__).resolve().parents[1] / "data" / "capture.sqlite3"
SPORTS = {"mlb": "baseball_mlb"}
EAST = ZoneInfo("America/New_York")
SLOTS = ("18:00", "18:05", "18:50")
MONTH_LIMIT = 100  # Per sport. Even a timeout burns its local slot.
RESERVE = 25
CORE = {"draftkings", "fanduel", "betmgm", "betrivers"}
BOOKS = CORE | {"pinnacle", "espnbet", "hardrockbet", "ballybet", "betparx", "betonlineag"}
MARKETS = ("h2h", "spreads", "totals")


def now():
    return datetime.now(UTC)


def parse(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("naive time")
    return stamp.astimezone(UTC)


def indexed(rows, key, rejected):
    """Reject both conflicting identities instead of picking a convenient row."""
    if not isinstance(rows, list):
        raise ValueError("expected list")
    keys = [r.get(key) if isinstance(r, dict) else None for r in rows]
    counts = Counter(k for k in keys if isinstance(k, str))
    for row, k in zip(rows, keys):
        if not isinstance(k, str) or not k.strip() or counts[k] != 1:
            rejected["invalid_or_duplicate_" + key] += 1
        else:
            yield k, row


def valid_quota(quota, maximum):
    return (isinstance(quota, dict) and set(quota) == {"last", "used", "remaining"}
            and all(type(x) is int and x >= 0 for x in quota.values())
            and quota["used"] + quota["remaining"] == 500 and quota["last"] <= maximum)


def positive_price(price):
    return type(price) in (float, int) and 1 < price and math.isfinite(price)


def normalize(events, sport, received, kind="h2h", books=BOOKS):
    if kind not in MARKETS:
        raise ValueError("Unknown contract")
    pairs, rejected = [], Counter()
    for event_id, event in indexed(events, "id", rejected):
        try:
            home, away = event["home_team"], event["away_team"]
            if (event["sport_key"] != SPORTS[sport] or home == away
                    or not all(isinstance(x, str) and x.strip() for x in (home, away))
                    or not isinstance(event["bookmakers"], list)):
                raise ValueError()
            start = parse(event["commence_time"])
        except (ValueError, TypeError, KeyError, OverflowError):
            rejected["event_schema"] += 1
            continue
        if start <= received + timedelta(minutes=2):
            rejected["started_or_too_close"] += 1
            continue
        for name, book in indexed(event["bookmakers"], "key", rejected):
            if name not in books:
                rejected["other_book"] += 1
                continue
            try:
                market, = [m for m in book["markets"] if m["key"] == kind]
                outcomes = market["outcomes"]
                prices = {x["name"]: x["price"] for x in outcomes}
                first, second = ("Over", "Under") if kind == "totals" else (home, away)
                if (len(outcomes) != 2 or set(prices) != {first, second}
                        or not all(positive_price(p) for p in prices.values())):
                    raise ValueError()
                if kind == "h2h":
                    if any("point" in x for x in outcomes):
                        raise ValueError()
                else:
                    points = {x["name"]: x["point"] for x in outcomes}
                    if any(type(x) not in (float, int) or not math.isfinite(x) or x % .5
                           for x in points.values()):
                        raise ValueError()
                    line = points[first]
                    if kind == "spreads" and line != -points[second]:
                        raise ValueError()
                    if kind == "totals" and (line <= 0 or line != points[second]):
                        raise ValueError()
                level = "market" if "last_update" in market else "book"
                updated = parse((market if level == "market" else book)["last_update"])
            except (KeyError, TypeError, ValueError, OverflowError):
                rejected["invalid_pair"] += 1
                continue
            age = (received - updated).total_seconds()
            if not 0 <= age <= 300:
                rejected["stale_or_future"] += 1
                continue
            pair = (event_id, start.isoformat(), home, away, name,
                    prices[first], prices[second], updated.isoformat(), level, age)
            pairs.append(pair if kind == "h2h" else (*pair, kind, line))
    return pairs, dict(rejected)


def fetch(path, key):
    # A fixed TLS host, no redirects, no credentials in query strings.
    with closing(HTTPSConnection("api.the-odds-api.com", timeout=12)) as conn:
        conn.request("GET", path, headers={"x-api-key": key})
        response = conn.getresponse()
        body = response.read()
        quota = {}
        for field in ("remaining", "used", "last"):
            value = response.getheader("x-requests-" + field, "")
            if value.isascii() and value.isdecimal() and len(value) <= 9:
                quota[field] = int(value)
        return response.status, quota, body


def odds_path(sport):
    return (f"/v4/sports/{SPORTS[sport]}/odds/?bookmakers={','.join(sorted(BOOKS))}"
            f"&markets={','.join(MARKETS)}&oddsFormat=decimal")


def acquire(sport, key, started, *, probe_only=False):
    meta = {}
    raw, pairs, lines = None, [], []

    def finish(state):
        return dict(meta, state=state, pairs=len(pairs), line_pairs=len(lines)), raw, pairs, lines

    for phase, path in [
        ("check", "/v4/sports/"),
        ("odds", odds_path(sport)),
    ]:
        sent = now()
        meta[phase] = {"path": path, "sent": sent.isoformat()}
        try:
            status, quota, body = fetch(path, key)
        except (OSError, HTTPException, ValueError):
            meta[phase]["failed"] = now().isoformat()
            return finish("network_error")
        received = now()
        meta[phase].update(received=received.isoformat(), http=status, quota=quota)
        if status != 200:
            return finish("http_error")
        if key.encode() in body:
            return finish("credential_echo")
        if phase == "odds":
            raw = body
            meta.update(sha256=hashlib.sha256(raw).hexdigest(), size=len(raw))
        if not started <= sent <= received < started + timedelta(minutes=1):
            return finish("clock_or_late")
        if not valid_quota(quota, len(MARKETS) if phase == "odds" else 0):
            return finish("unexpected_quota")
        try:
            payload = json.loads(body)
            if not isinstance(payload, list):
                return finish("schema_error")
            if phase == "check":
                if quota["remaining"] < RESERVE + (1 if probe_only else len(MARKETS)):
                    return finish("reserve_reached")
                if not any(s["key"] == SPORTS[sport] and s["active"] is True for s in payload):
                    return finish("offseason")
                if probe_only:
                    return finish("active")
            else:
                meta["events"] = len(payload)
                pairs, meta["rejected"] = normalize(payload, sport, received)
                for kind in MARKETS[1:]:
                    entries, rejected = normalize(payload, sport, received, kind)
                    meta[kind] = dict(pairs=len(entries), rejected=rejected)
                    lines.extend(entries)
        except (ValueError, TypeError, KeyError, RecursionError):
            return finish("schema_error")
    return finish("ok" if pairs else "no_pairs")


SCHEMA = """
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY, sport TEXT NOT NULL, slot TEXT NOT NULL,
    started TEXT NOT NULL, mode TEXT NOT NULL, UNIQUE(sport, slot)
);
CREATE TABLE IF NOT EXISTS receipts (
    id INTEGER PRIMARY KEY REFERENCES attempts, metadata TEXT NOT NULL, raw BLOB
);
CREATE TABLE IF NOT EXISTS pairs (
    id INTEGER REFERENCES receipts, event TEXT, scheduled TEXT, home TEXT, away TEXT,
    book TEXT, home_decimal REAL, away_decimal REAL, updated TEXT, update_level TEXT,
    age_seconds REAL, PRIMARY KEY(id, event, book)
);
CREATE VIEW IF NOT EXISTS quotes AS
    SELECT sport, slot, json_extract(metadata,'$.odds.received') AS received, pairs.*
    FROM attempts JOIN receipts USING (id) JOIN pairs USING (id);
CREATE TABLE IF NOT EXISTS lines (
    id INTEGER REFERENCES receipts, event TEXT, scheduled TEXT, home TEXT, away TEXT,
    book TEXT, first_decimal REAL, second_decimal REAL, updated TEXT, update_level TEXT,
    age_seconds REAL, market TEXT, line REAL, PRIMARY KEY(id, event, book, market)
);
CREATE VIEW IF NOT EXISTS boards AS
    SELECT q.*, s.line AS home_handicap, s.first_decimal AS home_cover,
           s.second_decimal AS away_cover, s.updated AS spread_updated,
           t.line AS total, t.first_decimal AS over_price, t.second_decimal AS under_price,
           t.updated AS total_updated
    FROM quotes AS q
    JOIN lines AS s USING (id,event,scheduled,home,away,book)
    JOIN lines AS t USING (id,event,scheduled,home,away,book)
    WHERE s.market='spreads' AND t.market='totals' AND q.sport='mlb';
CREATE TRIGGER IF NOT EXISTS fixed_update BEFORE UPDATE ON receipts
    BEGIN SELECT RAISE(ABORT, 'append only'); END;
CREATE TRIGGER IF NOT EXISTS fixed_delete BEFORE DELETE ON receipts
    BEGIN SELECT RAISE(ABORT, 'append only'); END;
CREATE TABLE IF NOT EXISTS shadow (
    id INTEGER PRIMARY KEY REFERENCES receipts, frozen TEXT NOT NULL,
    decisions TEXT NOT NULL, sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS score_reads (
    id INTEGER PRIMARY KEY REFERENCES attempts, sent TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS score_receipts (
    id INTEGER PRIMARY KEY REFERENCES score_reads, metadata TEXT NOT NULL, raw BLOB
);
CREATE TABLE IF NOT EXISTS extra_reads (
    id INTEGER PRIMARY KEY REFERENCES attempts, sent TEXT NOT NULL, path TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS extra_receipts (
    id INTEGER PRIMARY KEY REFERENCES extra_reads, metadata TEXT NOT NULL, raw BLOB
);
CREATE TABLE IF NOT EXISTS extra_index (
    id INTEGER PRIMARY KEY REFERENCES extra_receipts, summary TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS extra_pairs (
    id INTEGER NOT NULL REFERENCES extra_index, event TEXT NOT NULL,
    scheduled TEXT NOT NULL, home TEXT NOT NULL, away TEXT NOT NULL, book TEXT NOT NULL,
    market TEXT NOT NULL, player TEXT NOT NULL, line REAL NOT NULL,
    first_decimal REAL NOT NULL CHECK(first_decimal>1),
    second_decimal REAL NOT NULL CHECK(second_decimal>1), updated TEXT NOT NULL,
    update_level TEXT NOT NULL, age_seconds REAL NOT NULL CHECK(age_seconds BETWEEN 0 AND 300),
    PRIMARY KEY(id,event,book,market,player,line)
);
CREATE VIEW IF NOT EXISTS mlb_timeline AS
    WITH observations AS (
        SELECT id,slot,received,event,scheduled,home,away,book,'h2h' AS market,
               NULL AS player,NULL AS line,home_decimal AS first_decimal,
               away_decimal AS second_decimal,updated,update_level,age_seconds,'primary' AS panel
        FROM quotes WHERE sport='mlb'
        UNION ALL
        SELECT id,slot,json_extract(metadata,'$.odds.received'),event,scheduled,home,away,
               book,market,NULL,line,first_decimal,second_decimal,updated,update_level,
               age_seconds,'primary'
        FROM lines JOIN attempts USING(id) JOIN receipts USING(id) WHERE sport='mlb'
        UNION ALL
        SELECT id,slot,json_extract(metadata,'$.received'),event,scheduled,home,away,
               book,market,nullif(player,''),CASE WHEN market!='h2h' THEN line END,
               first_decimal,second_decimal,updated,update_level,age_seconds,'supplement'
        FROM extra_pairs JOIN attempts USING(id) JOIN extra_receipts USING(id) WHERE sport='mlb'
    ), ordered AS (
        SELECT *, max(updated) OVER (
            PARTITION BY event,scheduled,home,away,book,market,player,line
            ORDER BY received,id ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS prior_update FROM observations
    )
    SELECT * FROM ordered WHERE prior_update IS NULL OR updated>prior_update;
"""
for table in ("shadow", "score_reads", "score_receipts", "extra_reads", "extra_receipts",
              "extra_index", "extra_pairs"):
    for op in ("UPDATE", "DELETE"):
        SCHEMA += f"""CREATE TRIGGER IF NOT EXISTS fixed_{table}_{op} BEFORE {op} ON {table}
            BEGIN SELECT RAISE(ABORT, 'append only'); END;"""


def capture(sport, mode):
    if sport not in SPORTS:
        raise ValueError("Unsupported sport")
    from . import propwatch
    started = now()
    if mode == "once" and propwatch.due(started):
        return {"state": "duplicate"}
    if mode == "late" and not propwatch.due(started):
        return {"state": "not_due"}
    if mode == "tick" and started.astimezone(EAST).strftime("%H:%M") not in SLOTS:
        return {"state": "not_due"}
    key = os.environ.get("ODDS_API_KEY", "").strip()
    if not key or not key.isascii() or not key.isalnum():
        return {"state": "missing_or_invalid_key"}
    DB.parent.mkdir(parents=True, exist_ok=True)
    slot = started.isoformat(timespec="minutes")
    with closing(sqlite3.connect(DB)) as db:
        db.executescript(SCHEMA + propwatch.SCHEMA)
        if mode == "late":
            return {"state": propwatch.collect(db, parse(slot), "late", key)}
        # A crashed worker leaves a visible reservation. Never retry an ambiguous charge.
        with db:
            db.execute("BEGIN IMMEDIATE")
            used, duplicate = db.execute(
                "SELECT count(*), max(slot=?) FROM attempts WHERE sport=? AND slot LIKE ?",
                (slot, sport, slot[:7] + "%")).fetchone()
            if duplicate:
                return {"state": "duplicate"}
            if used >= MONTH_LIMIT:
                return {"state": "monthly_limit"}
            attempt = db.execute("INSERT INTO attempts VALUES(NULL,?,?,?,?)",
                                 (sport, slot, started.isoformat(), mode)).lastrowid

        meta, raw, pairs, lines = acquire(sport, key, started)
        if mode == "tick":
            propwatch.stamp(meta, raw, parse(slot))
        with db:
            db.execute("INSERT INTO receipts VALUES(?,?,?)", (attempt, json.dumps(meta), raw))
            db.executemany("INSERT INTO pairs VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                           ((attempt, *row) for row in pairs))
            db.executemany("INSERT INTO lines VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           ((attempt, *row) for row in lines))
        if mode == "tick":
            local = started.astimezone(EAST).strftime("%H:%M")
            if local == SLOTS[0] and meta["state"] in {"ok", "no_pairs"}:
                from .shadow import freeze
                freeze(db, attempt, parse(slot), meta, raw, now)
            if local == SLOTS[-1] and meta["state"] in {"ok", "no_pairs", "offseason"}:
                from .shadow import collect_scores
                collect_scores(db, attempt, parse(slot), meta, key, now, fetch)
            if meta["state"] in {"ok", "no_pairs"}:
                from .extra import collect
                collect(db, attempt, parse(slot), meta, raw, key, now, fetch)
    return dict(meta, sport=sport, slot=slot, id=attempt)


def status():
    current = now()
    month = current.strftime("%Y-%m")
    midnight = current.astimezone(EAST).replace(hour=0, minute=0, second=0, microsecond=0)
    due = [(midnight + timedelta(days=day, hours=int(t[:2]), minutes=int(t[3:]))).astimezone(UTC)
           for day in (-1, 0, 1) for t in SLOTS]
    result = {"utc_month": month, "limit_each": MONTH_LIMIT, "key_set": bool(os.getenv("ODDS_API_KEY")),
              "key_file_present": credentials.present("odds")}
    if not DB.exists():
        return dict(result, state="no_history")
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        for sport in SPORTS:
            counts = Counter()
            seen = set()
            first_tick = None
            latest = last_good = None
            for slot, mode, metadata in db.execute(
                "SELECT slot, mode, metadata FROM attempts LEFT JOIN receipts USING(id) "
                "WHERE sport=? ORDER BY slot", (sport,)):
                seen.add(slot)
                if mode == "tick" and first_tick is None:
                    first_tick = parse(slot)
                latest = dict(json.loads(metadata), slot=slot) if metadata else dict(slot=slot, state="unfinished")
                if slot.startswith(month):
                    counts[latest["state"]] += 1
                if latest["state"] == "ok":
                    last_good = latest["odds"]["received"]
            missing = [d.isoformat(timespec="minutes") for d in due
                       if first_tick and first_tick <= d and current-timedelta(days=1) <= d
                       and d+timedelta(minutes=1) <= current and d.isoformat(timespec="minutes") not in seen]
            result[sport] = dict(
                month_counts=dict(counts), slots_left=MONTH_LIMIT - counts.total(),
                latest=latest, last_good=last_good, missing_last_24h=missing,
                next_slot=next(d for d in due if d > current).isoformat(timespec="minutes"),
            )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    commands.add_parser("status", help="read local history, no network")
    for mode in ("once", "tick"):
        commands.add_parser(mode).add_argument("sport", choices=SPORTS)
    args = parser.parse_args()
    result = status() if args.mode == "status" else capture(args.sport, args.mode)
    if args.mode == "tick" and result["state"] in {"ok", "no_pairs"}:
        from .extra import sync
        sync(DB)
    print(json.dumps(result, sort_keys=True))
    return int(args.mode != "status" and result["state"] not in
               {"ok", "not_due", "duplicate", "offseason"})


if __name__ == "__main__":
    raise SystemExit(main())
