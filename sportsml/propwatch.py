"""H17's three scheduled prop snapshots. Version 1 stays in sportsml.extra."""

import json
import math
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import UTC, date, timedelta
from hashlib import sha256
from statistics import median

from . import capture as c
from . import extra

START = date(2026, 12, 14)
MIN = timedelta(minutes=1)
TB = extra.PROPS[0]
ROLES = ("initial", "delay", "late")
SCHEMA = """
CREATE TABLE IF NOT EXISTS prop_reads (
    slot TEXT PRIMARY KEY, origin INTEGER NOT NULL REFERENCES receipts,
    role TEXT NOT NULL CHECK(role IN ('initial','delay','late')),
    reserved TEXT NOT NULL, path TEXT NOT NULL, UNIQUE(origin,role)
);
CREATE TABLE IF NOT EXISTS prop_receipts (
    slot TEXT PRIMARY KEY REFERENCES prop_reads, metadata TEXT NOT NULL, raw BLOB
);
CREATE TABLE IF NOT EXISTS prop_index (
    slot TEXT PRIMARY KEY REFERENCES prop_receipts, summary TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS prop_observer (
    slot TEXT PRIMARY KEY REFERENCES prop_receipts, state TEXT NOT NULL
);
CREATE VIEW IF NOT EXISTS prop_quotes AS
    SELECT r.slot,r.origin,r.role,json_extract(t.metadata,'$.received') AS received,
           j.value ->> 0 AS event, j.value ->> 1 AS scheduled,
           j.value ->> 2 AS home, j.value ->> 3 AS away, j.value ->> 4 AS book,
           j.value ->> 5 AS market, j.value ->> 6 AS player, j.value ->> 7 AS line,
           j.value ->> 8 AS over_decimal, j.value ->> 9 AS under_decimal,
           j.value ->> 10 AS updated, j.value ->> 12 AS age_seconds
    FROM prop_reads r JOIN prop_receipts t USING(slot) JOIN prop_index i USING(slot),
         json_each(i.summary,'$.pairs') j;
"""
for table in ("prop_reads", "prop_receipts", "prop_index", "prop_observer"):
    for op in ("UPDATE", "DELETE"):
        SCHEMA += f"""CREATE TRIGGER IF NOT EXISTS fixed_{table}_{op} BEFORE {op} ON {table}
            BEGIN SELECT RAISE(ABORT, 'append only'); END;"""


def late_slot(start):
    t = start.astimezone(UTC) - 5 * MIN
    return t.replace(minute=t.minute // 5 * 5, second=0, microsecond=0)


def selection(payload, slot):
    """The draw uses only identifiers and the event list at 18:00, including empty books."""
    day = slot.astimezone(c.EAST).date().isoformat()
    choices = {}
    for event, row in c.indexed(payload, "id", Counter()):
        try:
            start = c.parse(row["commence_time"])
            home, away = row["home_team"], row["away_team"]
            if (
                row["sport_key"] == c.SPORTS["mlb"]
                and re.fullmatch("[A-Za-z0-9_-]{1,80}", event)
                and all(isinstance(t, str) and t.strip() for t in (home, away))
                and home != away
                and slot + 60 * MIN <= start <= slot + 120 * MIN
            ):
                choices[event] = dict(
                    event=event,
                    start=start.isoformat(),
                    home=home,
                    away=away,
                    late=late_slot(start).isoformat(timespec="minutes"),
                )
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    if not choices:
        return None
    seed = f"H17-v2|{day}|"
    winner = min(choices, key=lambda k: sha256((seed + k).encode()).digest())
    return dict(choices[winner], eligible=sorted(choices))


def pick_event(payload, slot):
    draw = selection(payload, slot)
    return draw["event"] if draw else None


def stamp(meta, body, slot):
    local = slot.astimezone(c.EAST)
    if local.date() < START:
        return
    meta["prop_version"] = 2
    if (
        local.strftime("%H:%M") == c.SLOTS[0]
        and meta["state"] in {"ok", "no_pairs"}
        and slot <= c.parse(meta["odds"]["received"]) < slot + MIN
    ):
        meta["draw"] = selection(json.loads(body), slot)


def origin(db, slot):
    initial = slot.astimezone(c.EAST).replace(
        hour=18, minute=0, second=0, microsecond=0
    )
    return db.execute(
        """SELECT id,json_extract(metadata,'$.draw') FROM attempts
        JOIN receipts USING(id) WHERE sport='mlb' AND mode='tick' AND slot=?
        AND json_extract(metadata,'$.prop_version')=2
        AND json_extract(metadata,'$.draw') IS NOT NULL""",
        (initial.astimezone(UTC).isoformat(timespec="minutes"),),
    ).fetchone()


def due(now):
    """Late reads have their own reservation, independent of the primary counters."""
    local = now.astimezone(c.EAST)
    if (
        local.date() < START
        or local.minute % 5
        or not c.DB.is_file()
        or not "18:55" <= local.strftime("%H:%M") <= "19:55"
    ):
        return False
    with closing(sqlite3.connect(c.DB.as_uri() + "?mode=ro", uri=True)) as db:
        row = origin(db, now)
        return bool(
            row and json.loads(row[1])["late"] == now.isoformat(timespec="minutes")
        )


def verify_draw(db, ident, slot, draw):
    """Require the same unmodified primary slate before spending on any follow-up."""
    data, body = db.execute(
        "SELECT metadata,raw FROM receipts WHERE id=?", (ident,)
    ).fetchone()
    meta = json.loads(data)
    first = slot.astimezone(c.EAST).replace(hour=18, minute=0).astimezone(UTC)
    if (
        meta["state"] not in {"ok", "no_pairs"}
        or meta["odds"]["path"] != c.odds_path("mlb")
        or not first <= c.parse(meta["odds"]["received"]) < first + MIN
        or sha256(body).hexdigest() != meta["sha256"]
        or selection(json.loads(body), first) != draw
    ):
        raise ValueError("invalid_original_draw")


def planned_slot(slot, role, draw):
    if role == "late":
        return draw["late"]
    when = slot.astimezone(c.EAST).replace(
        hour=18, minute=0 if role == "initial" else 5
    )
    return when.astimezone(UTC).isoformat(timespec="minutes")


def request(draw, role):
    markets = extra.PROPS if role == "initial" else (TB,)
    path = (
        extra.BASE
        + "events/"
        + draw["event"]
        + "/odds/?bookmakers="
        + ",".join(sorted(c.BOOKS))
    )
    return path + "&markets=" + ",".join(
        markets
    ) + "&oddsFormat=decimal&includeSids=true&includeBetLimits=true", len(markets)


def protection(slot, role):
    """Count remaining primary and score windows in this UTC credit month."""
    tomorrow = slot.date() + timedelta(days=1)
    next_month = (slot.date().replace(day=28) + timedelta(days=4)).replace(day=1)
    future = (next_month - tomorrow).days * 11
    today = {"initial": 8, "delay": 5, "late": 0}[role]
    if slot.date() != slot.astimezone(c.EAST).date():
        today = 11  # Late winter tick after 00:00 UTC, before today's primary slate.
    return c.RESERVE + future + today


def paused(db):
    for table in ("extra_receipts", "prop_receipts"):
        row = db.execute(f"""SELECT metadata FROM {table}
            WHERE json_extract(metadata,'$.state')!='paused' ORDER BY rowid DESC LIMIT 1""").fetchone()
        if row and json.loads(row[0])["state"] in extra.HALT:
            return True
    return False


def collect(db, slot, role, key, header=None):
    """Reserve even a failed late check. No second try or retrospective paper forecast."""
    reserved = c.now()
    text = slot.isoformat(timespec="minutes")
    with db:
        db.execute("BEGIN IMMEDIATE")
        first = origin(db, slot)
        if not first or not slot <= reserved < slot + MIN:
            return "not_due"
        ident, draw = first[0], json.loads(first[1])
        if planned_slot(slot, role, draw) != text:
            return "not_due"
        if db.execute("SELECT 1 FROM prop_reads WHERE slot=?", (text,)).fetchone():
            return "duplicate"
        verify_draw(db, ident, slot, draw)
        path, cost = request(draw, role)
        db.execute(
            "INSERT INTO prop_reads VALUES(?,?,?,?,?)",
            (text, ident, role, reserved.isoformat(), path),
        )
    body = None
    meta = {"state": "paused"}
    if not paused(db):
        if role == "late":
            # DST can put two different ET dates' late reads on the same UTC day.
            count = db.execute(
                "SELECT count(*) FROM prop_reads WHERE role='late' AND slot LIKE ?",
                (text[:7] + "%",),
            ).fetchone()[0]
            if count > 31:
                meta = {"state": "month_cap"}
            else:
                probe, *_ = c.acquire("mlb", key, reserved, probe_only=True)
                meta = {"state": probe["state"], "check": probe["check"]}
                if probe["check"].get("http") in (400, 401, 402, 403):
                    meta["state"] = "denied"
                if probe["state"] == "active":
                    header = probe["check"]
        if header:
            sent = c.now()
            if not slot <= c.parse(header["received"]) <= sent < slot + MIN:
                meta["state"] = "late_slot"
            elif header["quota"]["remaining"] < protection(slot, role) + cost:
                meta["state"] = "protected"
            else:
                reply, body = extra.read(path, key, sent, c.now, c.fetch, cost)
                meta.update(reply, sent=sent.isoformat())
    with db:
        db.execute(
            "INSERT INTO prop_receipts VALUES(?,?,?)", (text, json.dumps(meta), body)
        )
    if meta["state"] != "ok":
        return meta["state"]
    with db:
        summary = index_one(db, text)
    if not summary["eligible"]:
        return "no_pairs"
    try:
        from . import paper

        with db:
            paper.observe(
                db,
                slot,
                c.parse(meta["received"]),
                role,
                [pair for pair in summary["pairs"] if pair[5] == TB],
                meta["sha256"],
            )
        state = "observed"
    except Exception:
        # A disabled or failing model cannot invalidate a raw observation.
        state = "error"
    with db:
        db.execute("INSERT INTO prop_observer VALUES(?,?)", (text, state))
    return "ok" if summary["pairs"] else "no_pairs"


def inactive(row):
    """Only explicit source flags count. Absence or a stopped timestamp is ambiguous."""
    status = str(row.get("status", "")).casefold()
    for reason in ("suspended", "removed", "closed", "inactive"):
        if (
            status == reason
            or row.get(reason) is True
            or row.get("is_" + reason) is True
        ):
            return reason
    if row.get("active") is False:
        return "inactive"


def attribute(value):
    """Keep only scalar source metadata in the index. The original body is authoritative."""
    if type(value) in (int, str) or (type(value) is float and math.isfinite(value)):
        return value


def describe(draw, slot, payload, received, path, primary_state):
    """Retain all raw fields in the hashed body. Index per-book and per-line availability."""
    rejected, books, offers = Counter(), {}, []
    source = dict(
        id=draw["event"],
        commence_time=draw["start"],
        home_team=draw["home"],
        away_team=draw["away"],
        sport_key=c.SPORTS["mlb"],
    )
    pairs, counts = extra.normalize([source], payload, received, path)
    rejected.update(counts["rejected"])
    eligible = not rejected["identity_or_start"]
    if received >= slot + MIN:
        rejected["late_slot"] += 1
        eligible = False
    if inactive(payload):
        rejected["event_" + inactive(payload)] += 1
        eligible = False
    if primary_state == "conflict":
        rejected["primary_identity_change"] += 1
        eligible = False
    accepted = {(p[4], p[6], p[7]) for p in pairs if p[5] == TB}
    blocked = set()
    for book in payload["bookmakers"]:
        if (
            isinstance(book, dict)
            and isinstance(book.get("key"), str)
            and book["key"] in c.BOOKS
        ):
            books[book["key"]] = "book_conflict"
    for name, book in c.indexed(payload["bookmakers"], "key", Counter()):
        if name not in c.BOOKS or not isinstance(book.get("markets"), list):
            continue
        markets = dict(c.indexed(book["markets"], "key", Counter()))
        for kind, data in markets.items():
            if kind != TB and isinstance(data.get("outcomes"), list):
                for side in data["outcomes"]:
                    if not isinstance(side, dict) or not (
                        inactive(book) or inactive(data) or inactive(side)
                    ):
                        continue
                    if isinstance(side.get("description"), str) and type(
                        side.get("point")
                    ) in (int, float):
                        blocked.add((name, kind, side["description"], side["point"]))
        market = markets.get(TB)
        if not market:
            books[name] = (
                "market_absent"
                if not any(
                    isinstance(m, dict) and m.get("key") == TB for m in book["markets"]
                )
                else "market_conflict"
            )
            continue
        try:
            age = (received - c.parse(market["last_update"])).total_seconds()
            stale = not 0 <= age <= 300
        except (KeyError, TypeError, ValueError, OverflowError):
            stale = True
        stopped = inactive(book) or inactive(market)
        outcomes = market.get("outcomes")
        if not isinstance(outcomes, list):
            books[name] = "invalid_outcomes"
            continue
        books[name] = stopped or (
            "invalid_clock" if stale else "present" if outcomes else "empty"
        )
        groups = {}
        for side in outcomes:
            if not isinstance(side, dict):
                continue
            player, line = side.get("description"), side.get("point")
            if (
                not isinstance(player, str)
                or type(line) not in (int, float)
                or not 0 < line < float("inf")
            ):
                continue
            groups.setdefault((player, line), []).append(side)
        for (player, line), sides in groups.items():
            k = name, player, line
            reason = stopped or next(filter(None, map(inactive, sides)), None)
            if reason:
                state = reason
                blocked.add((name, TB, player, line))
            elif stale:
                state = "invalid_clock"
            elif k in accepted and eligible:
                state = "paired"
            else:
                state = "one_sided" if len(sides) == 1 else "rejected"
            offers.append(
                dict(
                    book=name,
                    player=player,
                    line=line,
                    state=state,
                    updated=attribute(market.get("last_update")),
                    market_sid=attribute(market.get("sid")),
                    sides=[
                        dict(
                            name=attribute(s.get("name")),
                            sid=attribute(s.get("sid")),
                            limit=attribute(s.get("bet_limit")),
                        )
                        for s in sides
                    ],
                )
            )
    for book in c.BOOKS - books.keys():
        books[book] = "book_absent"
    if blocked:
        rejected["explicit_inactive"] += len(blocked)
    pairs = [p for p in pairs if eligible and p[4:8] not in blocked]
    return dict(
        eligible=eligible,
        primary_event=primary_state,
        books=books,
        offers=offers,
        pairs=pairs,
        rejected=dict(rejected),
        raw_outcome_counts=dict(counts["raw_outcome_counts"]),
    )


def replay(db, text):
    slot = c.parse(text)
    role, reserved, path, data, body, ident = db.execute(
        """
        SELECT role,reserved,path,metadata,raw,origin FROM prop_reads
        LEFT JOIN prop_receipts USING(slot) WHERE slot=?""",
        (text,),
    ).fetchone()
    first = origin(db, slot)
    if not first or first[0] != ident or not slot <= c.parse(reserved) < slot + MIN:
        raise ValueError("invalid_prop_reservation")
    draw = json.loads(first[1])
    url, cost = request(draw, role)
    if planned_slot(slot, role, draw) != text or path != url:
        raise ValueError("wrong_prop_plan")
    if not data:
        return "unfinished", None
    meta = json.loads(data)
    if meta.get("sha256") != (sha256(body).hexdigest() if body is not None else None):
        raise ValueError("prop_digest")
    if meta["state"] != "ok":
        if meta["state"] not in extra.HALT | {
            "http_error",
            "network_error",
            "clock_error",
            "clock_or_late",
            "paused",
            "month_cap",
            "offseason",
            "protected",
            "late_slot",
            "reserve_reached",
        }:
            raise ValueError("unknown_prop_state")
        if "sent" in meta:
            if meta["path"] != url or (body is not None) != (
                meta["state"] in {"schema_error", "unexpected_quota", "clock_error"}
            ):
                raise ValueError("invalid_failed_prop_receipt")
        elif body is not None:
            raise ValueError("unexpected_unrequested_body")
        return meta["state"], None
    sent, received = c.parse(meta["sent"]), c.parse(meta["received"])
    if (
        not c.parse(reserved) <= sent < slot + MIN
        or not sent <= received < sent + MIN
        or meta["path"] != url
        or meta["http"] != 200
        or not c.valid_quota(meta["quota"], cost)
    ):
        raise ValueError("invalid_prop_receipt")
    primary_state = "independent"
    if role == "late":
        parent = meta["check"]
        if (
            parent["path"] != "/v4/sports/"
            or parent["http"] != 200
            or not c.valid_quota(parent["quota"], 0)
        ):
            raise ValueError("invalid_late_probe")
    else:
        raw_meta, raw = db.execute(
            """SELECT metadata,raw FROM attempts JOIN receipts USING(id)
            WHERE sport='mlb' AND mode='tick' AND slot=?""",
            (text,),
        ).fetchone()
        tick = json.loads(raw_meta)
        parent = tick["odds"]
        if (
            tick["state"] not in {"ok", "no_pairs"}
            or tick.get("prop_version") != 2
            or sha256(raw).hexdigest() != tick["sha256"]
            or parent["path"] != c.odds_path("mlb")
        ):
            raise ValueError("invalid_prop_parent")
        matches = [
            g
            for g in json.loads(raw)
            if isinstance(g, dict) and g.get("id") == draw["event"]
        ]
        primary_state = "conflict" if matches else "absent"
        if len(matches) == 1:
            game = matches[0]
            try:
                if (
                    game["sport_key"] == c.SPORTS["mlb"]
                    and game["home_team"] == draw["home"]
                    and game["away_team"] == draw["away"]
                    and c.parse(game["commence_time"]) == c.parse(draw["start"])
                ):
                    primary_state = "matched"
            except (KeyError, ValueError, TypeError, OverflowError):
                pass
    if (
        not slot <= c.parse(parent["received"]) <= sent
        or parent["quota"]["remaining"] < protection(slot, role) + cost
    ):
        raise ValueError("invalid_prop_budget_or_clock")
    return "ok", describe(draw, slot, json.loads(body), received, path, primary_state)


def index_one(db, text):
    _, summary = replay(db, text)
    encoded = json.dumps(summary, sort_keys=True, allow_nan=False)
    db.execute("INSERT INTO prop_index VALUES(?,?)", (text, encoded))
    return summary


def sync(db):
    """Repair only indices. Never call paper.observe during offline replay."""
    pending = db.execute("""SELECT slot FROM prop_receipts LEFT JOIN prop_index USING(slot)
        WHERE json_extract(metadata,'$.state')='ok' AND summary IS NULL""").fetchall()
    for (text,) in pending:
        index_one(db, text)
    return len(pending)


def transitions(initial, later):
    """Compare receipt-level states, retaining gaps even for a totally missing book."""
    lookup = {(r["book"], r["player"], r["line"]): r for r in later["offers"]}
    old_prices = {(r[4], r[6], r[7]): r[8:10] for r in initial["pairs"] if r[5] == TB}
    new_prices = {(r[4], r[6], r[7]): r[8:10] for r in later["pairs"] if r[5] == TB}
    for old in initial["offers"]:
        if old["line"] != 1.5 or old["state"] != "paired":
            continue
        book, player, line = old["book"], old["player"], old["line"]
        key = book, player, line
        new = lookup.get(key)
        if not later["eligible"]:
            yield "invalid_receipt"
        elif not new:
            if later["books"][book] != "present":
                yield later["books"][book]
            elif any(k[:2] == key[:2] for k in lookup):
                yield "line_changed"
            else:
                yield "player_absent"
        elif new["state"] != "paired":
            yield new["state"]
        else:
            diff = c.parse(new["updated"]) - c.parse(old["updated"])
            moved = old_prices[key] != new_prices[key]
            if diff.total_seconds() < 0 or (not diff and moved):
                yield "clock_conflict"
            elif not diff:
                yield "repeated"
            elif (
                old["market_sid"]
                and new["market_sid"]
                and old["market_sid"] != new["market_sid"]
            ):
                yield "market_id_changed"
            elif any(
                a.get("sid") and b.get("sid") and a["sid"] != b["sid"]
                for a in old["sides"]
                for b in new["sides"]
                if a["name"] == b["name"]
            ):
                yield "outcome_id_changed"
            else:
                yield "updated_moved" if moved else "updated_unchanged"


def audit(db, now):
    """Validate each draw and reservation. Only elapsed slots contribute to misses."""
    days, selected, seen = 0, 0, 0
    states = {role: Counter() for role in ROLES}
    recent_issues = Counter()
    changes = {role: Counter() for role in ROLES[1:]}
    elapsed = {role: [] for role in ROLES[1:]}
    observer, rejected, offers, books = Counter(), Counter(), Counter(), Counter()
    primary = Counter()
    last = None
    for (
        ident,
        text,
        data,
        body,
    ) in db.execute("""SELECT id,slot,metadata,raw FROM attempts JOIN receipts
        USING(id) WHERE sport='mlb' AND mode='tick' AND json_extract(metadata,'$.prop_version')=2
        ORDER BY slot"""):
        slot, meta = c.parse(text), json.loads(data)
        if slot.astimezone(c.EAST).strftime("%H:%M") != c.SLOTS[0]:
            continue
        days += 1
        if (
            meta["state"] not in {"ok", "no_pairs"}
            or c.parse(meta["odds"]["received"]) >= slot + MIN
        ):
            continue
        draw = selection(json.loads(body), slot)
        if meta["draw"] != draw:
            raise ValueError("prop_draw_mismatch")
        if not draw:
            continue
        selected += 1
        initial, initial_time = None, None
        for role, when in zip(ROLES, (slot, slot + 5 * MIN, c.parse(draw["late"]))):
            key = when.isoformat(timespec="minutes")
            row = db.execute(
                """SELECT role,reserved,metadata,summary,state FROM prop_reads
                LEFT JOIN prop_receipts USING(slot) LEFT JOIN prop_index USING(slot)
                LEFT JOIN prop_observer USING(slot) WHERE origin=? AND slot=?""",
                (ident, key),
            ).fetchone()
            recent = now - timedelta(days=7) <= when
            if not row:
                states[role]["missing" if now >= when + MIN else "pending"] += 1
                if recent and now >= when + MIN:
                    recent_issues[role] += 1
                continue
            seen += 1
            if row[0] != role or c.parse(row[1]) > now:
                raise ValueError("prop_clock_or_role")
            state, summary = replay(db, key)
            if (json.dumps(summary, sort_keys=True) if summary else None) != row[3]:
                raise ValueError("prop_replay_mismatch")
            receipt = json.loads(row[2]) if row[2] else {}
            if receipt.get("received") and c.parse(receipt["received"]) > now:
                raise ValueError("future_prop_receipt")
            if summary:
                received = c.parse(receipt["received"])
                if role == "initial":
                    initial, initial_time = summary, received
                elif initial:
                    elapsed[role].append((received - initial_time).total_seconds())
                    changes[role].update(transitions(initial, summary))
                primary[summary["primary_event"]] += 1
                rejected.update(summary["rejected"])
                books.update(summary["books"].values())
                offers.update(r["state"] for r in summary["offers"])
                if summary["eligible"]:
                    observer[row[4] or "unfrozen"] += 1
                    if recent and row[4] != "observed":
                        recent_issues["observer"] += 1
                if not any(p[5] == TB for p in summary["pairs"]):
                    state = "no_pairs"
            last = dict(
                slot=key,
                role=role,
                state=state,
                remaining=receipt.get("quota", {}).get("remaining"),
            )
            if recent and state != "ok":
                recent_issues[role] += 1
            states[role][state] += 1
    if seen != db.execute("SELECT count(*) FROM prop_reads").fetchone()[0]:
        raise ValueError("unmatched_prop_read")
    delays = {role: median(times) if times else None for role, times in elapsed.items()}
    state = (
        last["state"] if last else "awaiting_draw" if not selected else "awaiting_read"
    )
    return dict(
        version=2,
        state=state,
        days=days,
        selected=selected,
        slots=states,
        transitions=changes,
        median_elapsed_seconds=delays,
        observer=observer,
        primary_events=primary,
        rejected=rejected,
        offers=offers,
        books=books,
        latest=last,
        issues_last_week=recent_issues,
    )
