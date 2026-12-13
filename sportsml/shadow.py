"""P01. Freeze prospective forecasts and compare them with later prices and score vintages."""
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, timedelta
from hashlib import sha256
import json
import sqlite3
from statistics import fmean, median

from . import capture as c
from .extra import HALT, read
from .coverage import in_window, snapshot
from .replay import TARGET, signal

MINUTE = timedelta(minutes=1)
DAY = timedelta(days=1)
SCORES = "/v4/sports/baseball_mlb/scores/?daysFrom=3"


def boards(meta, raw, day):
    """Work from one receipt only. Include listed games with no usable sides."""
    if sha256(raw).hexdigest() != meta["sha256"]:
        raise ValueError("Odds digest mismatch")
    at = c.parse(meta["odds"]["received"])
    events = json.loads(raw)
    grouped = defaultdict(dict)
    for event, _, _, _, book, h, a, stamp, level, _ in c.normalize(events, "mlb", at)[0]:
        grouped[event][book] = dict(prices=[h, a], stamp=stamp, level=level)
    result = {}
    for event, row in c.indexed(events, "id", Counter()):
        try:
            start = c.parse(row["commence_time"])
            h, a = row["home_team"], row["away_team"]
            if (row["sport_key"] != c.SPORTS["mlb"] or h == a or
                    not all(isinstance(t, str) and t.strip() for t in (h, a)) or
                    (day and not in_window(start, day))):
                continue
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
        books = grouped[event]
        snap = snapshot(at, {book: data["prices"] for book, data in books.items()})
        order = signal(snap)
        if order:
            del order["at"]
        result[event] = dict(key=[start.isoformat(), h, a], received=at.isoformat(),
                             target=snap["target"], reference=snap["reference"],
                             books=books, order=order)
    return result


def freeze(db, ident, slot, meta, raw, clock):
    day = slot.astimezone(c.EAST).date().isoformat()
    decisions = dict(policy="P01", source=meta["sha256"], events=boards(meta, raw, day))
    text = json.dumps(decisions, sort_keys=True, allow_nan=False)
    frozen = clock()
    if slot <= c.parse(meta["odds"]["received"]) <= frozen < slot + MINUTE:
        with db:
            db.execute("INSERT INTO shadow VALUES (?,?,?,?)",
                       (ident, frozen.isoformat(), text, sha256(text.encode()).hexdigest()))


def collect_scores(db, ident, slot, odds, key, clock, fetch):
    # One chance per day. The enclosing capture already reserved this 18:50 slot.
    local = slot.astimezone(c.EAST).replace(hour=0, minute=0)
    prior = db.execute("SELECT 1 FROM shadow WHERE frozen>=? AND frozen<? "
                       "AND EXISTS(SELECT 1 FROM json_each(decisions,'$.events')) LIMIT 1",
                       ((local-3*DAY).astimezone(UTC).isoformat(),
                        local.astimezone(UTC).isoformat())).fetchone()
    header = odds.get("odds", odds["check"])
    sent = clock()
    if (not prior or header["quota"]["remaining"] < c.RESERVE+2 or
            not slot <= c.parse(header["received"]) <= sent < slot+MINUTE):
        return
    last = db.execute("SELECT metadata FROM score_receipts ORDER BY id DESC LIMIT 1").fetchone()
    if last and json.loads(last[0])["state"] in HALT:
        return
    with db:
        db.execute("INSERT INTO score_reads VALUES(?,?)", (ident, sent.isoformat()))
    meta, raw = read(SCORES, key, sent, clock, fetch, 2)
    with db:
        db.execute("INSERT INTO score_receipts VALUES(?,?,?)", (ident, json.dumps(meta), raw))


def score_history(db):
    history, states, latest = defaultdict(list), Counter(), None
    remaining = None
    for sent, text, raw in db.execute("""
        SELECT sent, metadata, raw FROM score_reads LEFT JOIN score_receipts USING(id)
        ORDER BY sent
    """):
        meta = json.loads(text) if text else {"state": "unfinished"}
        latest = dict(sent=sent, state=meta["state"])
        states[meta["state"]] += 1
        if raw is not None and sha256(raw).hexdigest() != meta["sha256"]:
            raise ValueError("Score digest mismatch")
        if meta["state"] != "ok":
            continue
        remaining = meta["quota"]["remaining"]
        at = c.parse(meta["received"])
        if not c.parse(sent) <= at < c.parse(sent)+MINUTE:
            raise ValueError("Invalid score clock")
        rows = json.loads(raw)
        ids = Counter(r["id"] for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str))
        for r in rows:
            if isinstance(r, dict) and isinstance(r.get("id"), str):
                history[r["id"]].append((at, r if ids[r["id"]] == 1 else {}))
    return history, dict(states=states, latest=latest, last_success_remaining=remaining)


def label(game, history):
    start, h, a = game["key"]
    final = None
    for at, r in history:
        if at <= c.parse(start):
            continue
        try:
            if (r["sport_key"] != c.SPORTS["mlb"] or r["home_team"] != h or r["away_team"] != a
                    or c.parse(r["commence_time"]).isoformat() != start):
                return "identity_change", None
            if r["completed"] is not True:
                if final is not None:
                    return "retracted", None
                continue
            scores = {s["name"]: str(s["score"]) for s in r["scores"]}
            if (len(r["scores"]) != 2 or set(scores) != {h, a} or
                    not all(v.isascii() and v.isdigit() for v in scores.values()) or
                    not c.parse(start) <= c.parse(r["last_update"]) <= at):
                return "invalid", None
            result = int(scores[h]), int(scores[a])
            if final is not None and result != final:
                return "revised", None
            final = result
        except (KeyError, ValueError, TypeError, OverflowError):
            return "invalid", None
    if final is None or final[0] == final[1]:
        return ("missing" if final is None else "tie"), None
    return "decisive", int(final[0] > final[1])


def compare(first, later):
    if later is None:
        return "missing"
    if later["key"] != first["key"]:
        return "identity_change"
    if later["target"] is None:
        return "no_pair"
    a, b = first["books"][TARGET], later["books"][TARGET]
    if c.parse(later["received"]) <= c.parse(first["received"]) or b["level"] != a["level"]:
        return "incomparable"
    dt = c.parse(b["stamp"]) - c.parse(a["stamp"])
    if dt.total_seconds() < 0 or (not dt and b["prices"] != a["prices"]):
        return "clock_conflict"
    if not dt:
        return "repeated"
    return "updated_" + b["level"]


def inspect(db):
    db.execute("BEGIN")
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='shadow'").fetchone():
        return dict(state="awaiting_first_tick")
    history, scores = score_history(db)
    later, starts = {}, []
    counts, delays, marks, labels = Counter(), Counter(), Counter(), Counter()
    loss, elapsed = defaultdict(list), defaultdict(list)
    for slot, text, raw, frozen, payload, digest in db.execute("""
        SELECT slot,metadata,raw,frozen,decisions,sha256 FROM attempts JOIN receipts USING(id)
        LEFT JOIN shadow USING(id) WHERE mode='tick' AND sport='mlb' ORDER BY slot
    """):
        meta = json.loads(text)
        if meta["state"] not in {"ok", "no_pairs"}:
            continue
        local = c.parse(slot).astimezone(c.EAST)
        day, hm = local.date().isoformat(), local.strftime("%H:%M")
        if not c.parse(slot) <= c.parse(meta["odds"]["received"]) < c.parse(slot)+MINUTE:
            counts["late_receipts"] += 1
            continue
        if hm != c.SLOTS[0]:
            later[day, hm] = boards(meta, raw, None)
        elif payload is None:
            counts["unfrozen"] += 1
        else:
            events = boards(meta, raw, day)
            if (sha256(payload.encode()).hexdigest() != digest or
                    not c.parse(meta["odds"]["received"]) <= c.parse(frozen) < c.parse(slot)+MINUTE
                    or json.loads(payload) != dict(policy="P01", source=meta["sha256"], events=events)):
                raise ValueError("Decision replay differs from original")
            starts.append((day, events))
    for day, events in starts:
        for event, game in events.items():
            counts["listed"] += 1
            p, q = game["target"], game["reference"]
            if p is None or q is None:
                continue
            counts["complete"] += 1
            state, y = label(game, history[event])
            labels[state] += 1
            if y is not None:
                loss["target_brier"].append((p-y)**2)
                loss["reference_brier"].append((q-y)**2)
                loss["reference_minus_target_brier"].append((q-y)**2 - (p-y)**2)
            order = game["order"]
            if order:
                counts["signals"] += 1
                follow = later.get((day, c.SLOTS[1]), {}).get(event)
                change = compare(game, follow)
                delays[change] += 1
                if change in ("repeated", "updated_book", "updated_market"):
                    elapsed["delay"].append((c.parse(follow["received"]) -
                                              c.parse(game["received"])).total_seconds())
                    price = follow["books"][TARGET]["prices"][int(order["pick"] == "away")]
                    if price >= order["price"]:
                        counts["at_limit_or_better_" + change] += 1
                    else:
                        counts["below_limit"] += 1
            late = later.get((day, c.SLOTS[2]), {}).get(event)
            mark = compare(game, late)
            marks[mark] += 1
            if mark in ("repeated", "updated_book", "updated_market"):
                elapsed["mark"].append((c.parse(late["received"]) -
                                         c.parse(game["received"])).total_seconds())
                z = late["target"]
                diff = ((p+q)/2-z)**2 - (p-z)**2
                loss["halfway_minus_static_mse"].append(diff)
                if mark != "repeated":
                    loss["refreshed_halfway_minus_static_mse"].append(diff)
    return dict(state="observing" if starts else "awaiting_boards", policy="P01",
                frozen_slates=len(starts), counts=counts, delays=delays, marks=marks,
                median_elapsed_seconds={k: median(v) for k, v in elapsed.items()},
                scores=scores, labels=labels, metrics={k: dict(n=len(v), mean=fmean(v))
                                                      for k, v in loss.items()})


def report(path=c.DB):
    if not path.exists():
        return dict(state="no_history")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        return inspect(db)


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
