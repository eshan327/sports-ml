"""Supplemental MLB book and prop observations. Kept outside the P01 forecast."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import timedelta
from hashlib import sha256
from http.client import HTTPException
import json
import math
import re
import sqlite3

from . import capture as c

OTHER = {"betus", "bovada", "lowvig", "mybookieag", "betanysports",
         "betsson", "coolbet", "unibet_nl", "williamhill", "onexbet"}
PROPS = ("batter_total_bases", "pitcher_strikeouts")
BASE = "/v4/sports/baseball_mlb/"
HALT = {"unexpected_quota", "credential_echo", "denied", "schema_error"}
MINUTE = timedelta(minutes=1)
REPLAY_ERRORS = (ValueError, LookupError, TypeError, AttributeError, OverflowError,
                 RecursionError, sqlite3.Error, OSError)


def pick_event(payload, slot):
    """Nearest game an hour or more away this evening, breaking ties by ID."""
    choices = []
    for event, row in c.indexed(payload, "id", Counter()):
        try:
            start = c.parse(row["commence_time"])
            if (row["sport_key"] == c.SPORTS["mlb"] and re.fullmatch("[A-Za-z0-9_-]{1,80}", event)
                    and slot+60*MINUTE <= start <= slot+300*MINUTE):
                choices.append((start, event))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    return min(choices)[1] if choices else None


def plan(db, slot, raw):
    local = slot.astimezone(c.EAST).strftime("%H:%M")
    if local == c.SLOTS[1]:
        return BASE+"odds/?bookmakers="+",".join(sorted(OTHER))+"&markets=h2h&oddsFormat=decimal", 1
    if local == c.SLOTS[0]:
        event = pick_event(json.loads(raw), slot)
        markets = PROPS
    else:
        initial = (slot-50*MINUTE).isoformat(timespec="minutes")
        first = db.execute("SELECT path FROM extra_reads JOIN attempts USING(id) "
                           "WHERE sport='mlb' AND slot=?", (initial,)).fetchone()
        if not first or not first[0].startswith(BASE+"events/"):
            return None
        event = first[0].split("/events/")[1].split("/")[0]
        markets = PROPS[:1]
        if not any(e == event for e, row in c.indexed(json.loads(raw), "id", Counter())):
            return None
    if event and re.fullmatch("[A-Za-z0-9_-]{1,80}", event):
        path = BASE+f"events/{event}/odds/?bookmakers="+",".join(sorted(c.BOOKS))
        return path+"&markets="+",".join(markets)+"&oddsFormat=decimal", len(markets)


def read(path, key, sent, clock, fetch, cost):
    meta = dict(path=path, state="network_error")
    raw = None
    try:
        status, quota, body = fetch(path, key)
        received = clock()
        meta.update(http=status, received=received.isoformat(), quota=quota)
        if status != 200:
            meta["state"] = "denied" if status in (400, 401, 402, 403) else "http_error"
        elif key.encode() in body:
            meta["state"] = "credential_echo"
        else:
            raw = body
            meta["sha256"] = sha256(body).hexdigest()
            if not c.valid_quota(quota, cost):
                meta["state"] = "unexpected_quota"
            elif not sent <= received < sent+MINUTE:
                meta["state"] = "clock_error"
            else:
                meta["state"] = "schema_error"
                payload = json.loads(body)
                if "/events/" in path:
                    if (isinstance(payload, dict) and payload.get("sport_key") == c.SPORTS["mlb"]
                            and payload.get("id") == path.split("/events/")[1].split("/")[0]
                            and isinstance(payload.get("bookmakers"), list)):
                        meta["state"] = "ok"
                elif isinstance(payload, list):
                    meta["state"] = "ok"
    except (OSError, HTTPException, ValueError, RecursionError):
        pass
    return meta, raw


def collect(db, ident, slot, odds, raw, key, clock, fetch):
    if odds.get("prop_version") == 2:
        from . import propwatch
        local = slot.astimezone(c.EAST).strftime("%H:%M")
        if local == c.SLOTS[-1]:
            return
        if propwatch.origin(db, slot):
            role = "initial" if local == c.SLOTS[0] else "delay"
            propwatch.collect(db, slot, role, key, odds["odds"])
            return
        # A day with no draw retains the separate secondary moneyline sweep.
        if local != c.SLOTS[1] or propwatch.paused(db):
            return
    last = db.execute("SELECT metadata FROM extra_receipts ORDER BY id DESC LIMIT 1").fetchone()
    if last and json.loads(last[0])["state"] in HALT:
        return
    request = plan(db, slot, raw)
    if not request:
        return
    path, cost = request
    header = odds["odds"]
    score = db.execute("SELECT metadata FROM score_receipts WHERE id=?", (ident,)).fetchone()
    if score:
        header = json.loads(score[0])
        if header["state"] != "ok":
            return
    sent = clock()
    # Protect the rest of this month's primary schedule and score checks.
    tomorrow = slot.date()+timedelta(days=1)
    next_month = (slot.date().replace(day=28)+timedelta(days=4)).replace(day=1)
    future = (next_month-tomorrow).days * 11
    idx = c.SLOTS.index(slot.astimezone(c.EAST).strftime("%H:%M"))
    protected = c.RESERVE + future + (8, 5, 0)[idx]
    if (header["quota"]["remaining"] < protected+cost or
            not slot <= c.parse(header["received"]) <= sent < slot+MINUTE):
        return
    with db:
        db.execute("INSERT INTO extra_reads VALUES(?,?,?)", (ident, sent.isoformat(), path))
    meta, body = read(path, key, sent, clock, fetch, cost)
    with db:
        db.execute("INSERT INTO extra_receipts VALUES(?,?,?)", (ident, json.dumps(meta), body))


def props(event, game, received, requested, rejected):
    """Provider descriptions identify subjects within a market only."""
    for name, book in c.indexed(game["bookmakers"], "key", rejected):
        if name not in c.BOOKS or not isinstance(book.get("markets"), list):
            rejected["unexpected_book_or_schema"] += 1
            continue
        for kind, market in c.indexed(book["markets"], "key", rejected):
            if kind not in requested or not isinstance(market.get("outcomes"), list):
                rejected["unexpected_market_or_schema"] += 1
                continue
            try:
                # Props require the market's own clock. A book-wide heartbeat is insufficient.
                updated = c.parse(market["last_update"])
                age = (received-updated).total_seconds()
                if not 0 <= age <= 300:
                    raise ValueError()
            except (KeyError, ValueError, TypeError, OverflowError):
                rejected["invalid_prop_clock"] += 1
                continue
            grouped = defaultdict(list)
            for side in market["outcomes"]:
                try:
                    player, line = side["description"], side["point"]
                    if (not isinstance(player, str) or not player.isprintable() or not player.strip()
                            or type(line) not in (int, float) or not math.isfinite(line)
                            or line <= 0 or line % .5):
                        raise ValueError()
                    grouped[" ".join(player.split()).casefold(), line].append(side)
                except (KeyError, TypeError, ValueError, OverflowError):
                    rejected["invalid_player_or_point"] += 1
            if not grouped:
                rejected["no_prop_contracts"] += 1
            for (_, line), sides in grouped.items():
                try:
                    prices = {x["name"]: x["price"] for x in sides}
                    if (len(sides) != 2 or set(prices) != {"Over", "Under"}
                            or sides[0]["description"] != sides[1]["description"]
                            or not all(c.positive_price(p) for p in prices.values())):
                        raise ValueError()
                except (KeyError, ValueError, TypeError, OverflowError):
                    rejected["incomplete_or_conflicting_prop"] += 1
                    continue
                yield (event, c.parse(game["commence_time"]).isoformat(), game["home_team"],
                       game["away_team"], name, kind, sides[0]["description"], line,
                       prices["Over"], prices["Under"], updated.isoformat(), "market", age)


def normalize(primary, payload, received, request):
    """Cross-check teams, scheduled start and sport against the same primary receipt."""
    source = dict(c.indexed(primary, "id", Counter()))
    rejected, raw, pairs = Counter(), Counter(), []
    prop = "/events/" in request
    if prop:
        if not isinstance(payload, dict) or payload.get("id") != request.split("/events/")[1].split("/")[0]:
            raise ValueError("prop_event_mismatch")
        requested = request.split("&markets=")[1].split("&")[0].split(",")
        payload = [payload]
    for event, game in c.indexed(payload, "id", rejected):
        books = game.get("bookmakers")
        if not isinstance(books, list):
            rejected["event_schema"] += 1
            continue
        for book, row in c.indexed(books, "key", Counter()):
            if isinstance(row.get("markets"), list):
                for market, data in c.indexed(row["markets"], "key", Counter()):
                    if isinstance(data.get("outcomes"), list):
                        raw[book+"/"+market] += len(data["outcomes"])
        try:
            start = c.parse(game["commence_time"])
            h, a = game["home_team"], game["away_team"]
            parent = source[event]
            if (game["sport_key"] != c.SPORTS["mlb"] or h == a
                    or not all(isinstance(t, str) and t.strip() for t in (h, a))
                    or any(game[k] != parent[k] for k in ("sport_key", "home_team", "away_team"))
                    or start != c.parse(parent["commence_time"]) or start <= received+2*MINUTE):
                raise ValueError()
        except (ValueError, TypeError, KeyError, OverflowError):
            rejected["identity_or_start"] += 1
            continue
        if prop:
            pairs.extend(props(event, game, received, requested, rejected))
        else:
            rows, failures = c.normalize([game], "mlb", received, books=OTHER)
            rejected.update(failures)
            pairs.extend((*r[:5], "h2h", "", 0, *r[5:]) for r in rows)
    return pairs, dict(rejected=rejected, raw_outcome_counts=raw, pairs=len(pairs))


READS = """
SELECT a.id,a.slot,a.started,a.mode,r.metadata,r.raw,x.sent,x.path,e.metadata,e.raw
FROM extra_reads x JOIN attempts a USING(id) LEFT JOIN receipts r USING(id)
LEFT JOIN extra_receipts e USING(id)
"""


def replay(db, row, now):
    _, slot, _, mode, text, primary, sent, path, metadata, raw = row
    when, sent = c.parse(slot), c.parse(sent)
    parent = json.loads(text)
    expected = plan(db, when, primary)
    if parent.get("prop_version") == 2:
        from . import propwatch
        if when.astimezone(c.EAST).strftime("%H:%M") != c.SLOTS[1] or propwatch.origin(db, when):
            raise ValueError("unexpected_legacy_sweep")
    if (mode != "tick" or parent["state"] not in {"ok", "no_pairs"} or not expected
            or parent["odds"]["path"] != c.odds_path("mlb") or path != expected[0]
            or not when <= c.parse(parent["odds"]["received"]) <= sent < when+MINUTE
            or sent > now or sha256(primary).hexdigest() != parent["sha256"]):
        raise ValueError("invalid_request")
    if metadata is None:
        return "unfinished", [], None
    meta = json.loads(metadata)
    state = meta["state"]
    if (meta["path"] != path or (sha256(raw).hexdigest() if raw is not None else None) != meta.get("sha256")
            or state not in HALT | {"ok", "http_error", "clock_error", "network_error"}):
        raise ValueError("invalid_supplement")
    if state != "ok":
        retained = state in {"clock_error", "schema_error", "unexpected_quota"}
        if retained != (raw is not None):
            raise ValueError("unexpected_supplement_body")
        return state, [], None
    received = c.parse(meta["received"])
    if (meta["http"] != 200 or not c.valid_quota(meta["quota"], expected[1]) or raw is None
            or not sent <= received < sent+MINUTE or received > now):
        raise ValueError("invalid_receipt")
    pairs, summary = normalize(json.loads(primary), json.loads(raw), received, path)
    if received >= when+MINUTE:
        summary["rejected"]["late_slot"] += 1
        summary["pairs"] = 0
        pairs = []
    return state, [(row[0], *p) for p in pairs], summary


def sync(path=c.DB):
    """Append only missing successful receipts. Failure rolls back the batch."""
    from . import health, propwatch

    if not path.is_file():
        return 0
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=rw", uri=True)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("BEGIN IMMEDIATE;\n"+c.SCHEMA+propwatch.SCHEMA)
        now, count = c.now(), 0
        pending = READS + """ WHERE a.sport='mlb' AND json_extract(e.metadata,'$.state')='ok'
          AND NOT EXISTS (SELECT 1 FROM extra_index i WHERE i.id=a.id) ORDER BY a.id"""
        for row in db.execute(pending):
            if isinstance(health.audit(db, row[:6], True, now), str):
                raise ValueError("invalid_primary_receipt")
            _, pairs, summary = replay(db, row, now)
            db.execute("INSERT INTO extra_index VALUES (?,?)", (row[0], json.dumps(summary, sort_keys=True)))
            db.executemany("INSERT INTO extra_pairs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", pairs)
            count += 1
        return count + propwatch.sync(db)


def audit(db, now):
    available = {r[0] for r in db.execute("SELECT name FROM sqlite_master")}
    if "extra_index" not in available:
        if "extra_reads" in available and db.execute("SELECT 1 FROM extra_reads").fetchone():
            raise ValueError("sync_required")
        return {"state": "awaiting_first_tick"}
    states, quoted, rejected, paired = Counter(), Counter(), Counter(), Counter()
    latest = None
    if db.execute("SELECT 1 FROM extra_reads JOIN attempts USING(id) WHERE sport!='mlb'").fetchone():
        raise ValueError("wrong_sport")
    for row in db.execute(READS+" ORDER BY x.sent"):
        state, pairs, summary = replay(db, row, now)
        ident = row[0]
        stored = db.execute("SELECT summary FROM extra_index WHERE id=?", (ident,)).fetchone()
        if ((json.loads(stored[0]) if stored else None) != summary or
                Counter(db.execute("SELECT * FROM extra_pairs WHERE id=?", (ident,))) != Counter(pairs)):
            raise ValueError("supplement_replay_mismatch")
        states[state] += 1
        latest = dict(sent=row[6], state=state, pairs=len(pairs),
                      remaining=json.loads(row[8]).get("quota", {}).get("remaining") if row[8] else None)
        if summary:
            quoted.update(summary["raw_outcome_counts"])
            rejected.update(summary["rejected"])
            paired.update(p[5]+"/"+p[6] for p in pairs)
    timeline = dict(db.execute("SELECT panel,count(*) FROM mlb_timeline GROUP BY panel"))
    state = "awaiting_first_tick" if not latest else latest["state"]
    if state == "ok" and not latest["pairs"]:
        state = "no_pairs"
    if timeline.get("supplement", 0) > paired.total():
        raise ValueError("supplement_count_mismatch")
    versioned = {}
    if "prop_reads" in available:
        from . import propwatch
        versioned["v2"] = propwatch.audit(db, now)
    return dict(**versioned, state=state, states=states, latest=latest, raw_outcome_counts=quoted,
                pairs=paired.total(), by_book_market=paired, rejected=rejected,
                timeline=timeline, suppressed_updates=paired.total()-timeline.get("supplement", 0))


def report(path=c.DB):
    from . import health
    check = health.report(path)
    if not check["integrity_ok"]:
        return {"state": "replay_error", "issues": check["issues"]}
    return check.get("supplement", {"state": "no_history"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sync", action="store_true", help="install additive schema and index missing receipts offline")
    if parser.parse_args().sync:
        sync(c.DB)
    result = report()
    print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit(2 if result["state"] == "replay_error" else 0)
