"""Offline integrity, coverage and recent feed changes for MLB receipts."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from statistics import median

from . import capture, extra

DAY = timedelta(days=1)
MINUTE = timedelta(minutes=1)
STATES = {"ok", "no_pairs", "offseason", "reserve_reached", "unexpected_quota",
          "http_error", "network_error", "credential_echo", "clock_or_late", "schema_error"}


def gaps(attempts, now):
    """Only budget scheduled slots from the first observed MLB attempt onward."""
    today = now.astimezone(capture.EAST).date()
    observed = {a["slot"]: a for a in attempts}
    first = min(observed, default=now)
    counts, missed = Counter(), []
    for offset in range(6, -1, -1):
        for hm in capture.SLOTS:
            local = datetime.fromisoformat(f"{today - offset*DAY}T{hm}").replace(tzinfo=capture.EAST)
            slot = local.astimezone(UTC)
            if first <= slot <= now - 2*MINUTE:
                row = observed.get(slot)
                if not row or row["mode"] != "tick":
                    counts["manual_only" if row else "missing"] += 1
                    missed.append(local.isoformat(timespec="minutes"))
                else:
                    counts[row["state"]] += 1
    return dict(due=sum(counts.values()), states=dict(counts), missed_eastern=missed)


def audit(db, row, with_lines, now, *, share=False):
    """Replay raw bytes against the installed parser, including precise update ages."""
    ident, slot_text, started, mode, text, raw = row
    slot, start = capture.parse(slot_text), capture.parse(started)
    if (mode not in {"once", "tick"} or not slot <= start < slot+MINUTE or start > now
            or slot.second or slot.microsecond or (mode == "tick" and
            slot.astimezone(capture.EAST).strftime("%H:%M") not in capture.SLOTS)):
        return "attempt_clock"
    result = dict(slot=slot, mode=mode, state="unfinished" if now-start >= 2*MINUTE else "pending")
    if text is None:
        return result
    meta = json.loads(text)
    state = meta["state"]
    if state not in STATES:
        return "unknown_state"
    result["state"] = state
    received = start
    for phase in ("check", "odds"):
        if phase == "odds" and phase not in meta:
            break
        call = meta[phase]
        sent = capture.parse(call["sent"])
        finished = capture.parse(call.get("received") or call["failed"])
        if not received <= sent <= finished <= now:
            return "clock_order"
        received = finished
        if "quota" in call and state != "unexpected_quota":
            remaining = call["quota"].get("remaining")
            if type(remaining) is int:
                result["remaining"] = remaining
        if state in {"offseason", "ok", "no_pairs"}:
            if call["http"] != 200 or received >= start+MINUTE:
                return "receipt_clock_or_http"
            quota = call["quota"]
            if not capture.valid_quota(quota, len(capture.MARKETS) if phase == "odds" else 0):
                return "quota_mismatch"
    if state != "network_error":
        result["received"] = received
    if mode == "tick":
        result["lag"] = (received-slot).total_seconds()
    result["seconds"] = (received-start).total_seconds()
    if raw is not None:
        if len(raw) != meta.get("size") or sha256(raw).hexdigest() != meta.get("sha256"):
            return "raw_digest"
        result["bytes"] = len(raw)
    elif "sha256" in meta or (meta.get("odds", {}).get("http") == 200 and state != "credential_echo"):
        return "missing_raw"

    stored = list(db.execute("SELECT * FROM pairs WHERE id=?", (ident,)))
    if with_lines:
        stored.extend(db.execute("SELECT * FROM lines WHERE id=?", (ident,)))
    if state not in {"ok", "no_pairs"}:
        if state == "offseason" and ("odds" in meta or raw is not None):
            return "unexpected_offseason_payload"
        return "unexpected_quotes" if stored or meta["pairs"] or meta.get("line_pairs") else result
    if raw is None or "odds" not in meta:
        return "missing_raw"
    payload = json.loads(raw)
    if not isinstance(payload, list) or len(payload) != meta["events"]:
        return "event_count"
    if (state == "ok") != (meta["pairs"] > 0):
        return "receipt_state"
    requested = capture.MARKETS if "line_pairs" in meta else ("h2h",)
    normalized, rejects = {}, {}
    books = capture.CORE if "regions=us" in meta["odds"].get("path", "") else capture.BOOKS
    for market in requested:
        rows, rejected = capture.normalize(payload, "mlb", received, market, books)
        recorded = meta if market == "h2h" else meta[market]
        if recorded["pairs"] != len(rows) or recorded["rejected"] != rejected:
            return "parser_counts"
        normalized[market] = rows
        rejects[market] = rejected
    expected = [(ident, *q) for collection in normalized.values() for q in collection]
    if (Counter(expected) != Counter(stored)
            or len(expected) != meta["pairs"] + meta.get("line_pairs", 0)):
        return "normalized_rows"
    excluded = sum(rejects["h2h"].get(k, 0) for k in
                   ("invalid_or_duplicate_id", "event_schema", "started_or_too_close"))
    result.update(eligible=len(payload)-excluded, normalized=normalized, rejects=rejects)
    if share and mode == "tick":
        # Only hand off parser output from verified raw bytes in this read transaction.
        # P01 used all books even when the legacy health contract requested a subset.
        result["_primary"] = meta, payload, normalized["h2h"] if books == capture.BOOKS else None
    return result


def coverage(rows):
    counts, reasons, ages, books = Counter(), defaultdict(Counter), [], defaultdict(Counter)
    last, specs, last_new = {}, {}, None
    for r in rows:
        boards = Counter()
        counts["event_snapshots"] += r["eligible"]
        for kind, quotes in r["normalized"].items():
            reasons[kind].update(r["rejects"][kind])
            for quote in quotes:
                event, start, home, away, book, p1, p2, stamp, level, age = quote[:10]
                ages.append(age)
                books[kind][book] += 1
                boards[event, book] += 1
                if level == "book":
                    counts["book_time_fallbacks"] += 1
                if event in specs:
                    old = specs[event]
                    counts["schedule_changes"] += int(start != old[0])
                    counts["team_changes"] += int((home, away) != old[1:])
                specs[event] = start, home, away
                key = event, start, home, away, book, kind
                value = (p1, p2, *quote[11:])
                if key in last:
                    previous, previous_value = last[key]
                    counts["repeat_checks"] += 1
                    if stamp == previous:
                        counts["same_update_time"] += 1
                        counts["changed_at_same_time"] += int(previous_value != value)
                    elif capture.parse(stamp) < capture.parse(previous):
                        counts["backwards_updates"] += 1
                if key not in last or value != last[key][1]:
                    last_new = r["received"].isoformat()
                last[key] = stamp, value
        counts["three_market_boards"] += sum(n == 3 for n in boards.values())
    return dict(odds_receipts=len(rows), events_with_pairs=len(specs), pairs=len(ages),
                latest_new_or_changed_price=last_new, median_age_seconds=median(ages) if ages else None,
                by_market_book={m: dict(c) for m, c in books.items()},
                rejected={m: dict(c) for m, c in reasons.items()}, counts=dict(counts))


def drift(rows, now):
    """Use only completed days and match requested market mix and weekday/slot."""
    today = now.astimezone(capture.EAST).date()
    ticks = {r["slot"].astimezone(capture.EAST): r for r in rows if r["mode"] == "tick"}
    matched = [(ticks[t-7*DAY], r) for t, r in ticks.items()
               if today-7*DAY <= t.date() < today and t-7*DAY in ticks
               and r["normalized"].keys() == ticks[t-7*DAY]["normalized"].keys()]
    if not matched:
        return {"matched_slots": 0}
    def period(items):
        eligible = sum(r["eligible"] for r in items)
        ages = [q[9] for r in items for q in r["normalized"]["h2h"]]
        books = Counter(q[4] for r in items for q in r["normalized"]["h2h"])
        return dict(event_snapshots=eligible, median_age_seconds=median(ages) if ages else None,
                    moneyline_share={b: books[b]/eligible if eligible else None for b in sorted(capture.BOOKS)})
    earlier, recent = zip(*matched)
    return dict(matched_slots=len(matched), earlier=period(earlier), recent=period(recent))


def inspect(db, now, *, with_shadow=False):
    db.execute("PRAGMA query_only=ON")
    db.execute("BEGIN")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("structural")
    errors, attempts, issues = [], [], []
    replay = None
    if with_shadow:
        from . import shadow
        try:
            replay = shadow.Replay(db)
        except extra.REPLAY_ERRORS:
            pass  # Independent P01 failures must never short-circuit the receipt audit.
    if db.execute("PRAGMA foreign_key_check").fetchone():
        errors.append("orphaned_rows")
    with_lines = bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lines'").fetchone())
    for row in db.execute("""
        SELECT id, slot, started, mode, metadata, raw
        FROM attempts LEFT JOIN receipts USING(id)
        WHERE sport='mlb' ORDER BY slot, id
    """):
        try:
            item = audit(db, row, with_lines, now, share=replay is not None)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
            item = "malformed_receipt"
        if isinstance(item, str):
            errors.append(f"receipt_{row[0]}_{item}")
        else:
            if "_primary" in item:
                meta, events, prices = item.pop("_primary")
                try:
                    replay.observe(db, row[0], item["slot"], meta, row[-1], verified=(events, prices))
                except extra.REPLAY_ERRORS:
                    replay = None
            if item["slot"] < now-16*DAY:
                item.pop("normalized", None)
                item.pop("rejects", None)
            attempts.append(item)
    try:
        supplement = extra.audit(db, now)
    except extra.REPLAY_ERRORS:
        errors.append("supplement_replay_failed")
        supplement = {"state": "replay_error"}
    if supplement["state"] not in {"awaiting_first_tick", "ok", "replay_error"}:
        issues.append("supplement_"+supplement["state"])
    v2 = supplement.get("v2", {})
    for role in v2.get("issues_last_week", {}):
        issues.append(f"prop_{role}_incomplete")
    active = [a for a in attempts if "normalized" in a]
    recent = [a for a in active if a["slot"] >= now-7*DAY]
    schedule, stats = gaps(attempts, now), coverage(recent)
    if schedule["missed_eastern"]:
        issues.append("missed_slots")
    if any(a["state"] not in {"ok", "offseason", "pending"} and a["slot"] >= now-7*DAY for a in attempts):
        issues.append("recent_collection_failures_or_empty_boards")
    for reason in ("backwards_updates", "team_changes", "changed_at_same_time"):
        if stats["counts"].get(reason):
            issues.append(reason)
    if recent and not all(any(q[4] == book for r in recent for q in r["normalized"]["h2h"])
                          for book in capture.CORE):
        issues.append("incomplete_moneyline_book_coverage")
    if any(a.get("lag", 0) >= 60 and a["slot"] >= now-7*DAY for a in attempts):
        issues.append("late_completion")
    state = "no_history" if not attempts else attempts[-1]["state"]
    if errors or issues or state not in {"no_history", "ok", "offseason"}:
        state = "error" if errors else "review"
    elapsed = [a["seconds"] for a in attempts if "seconds" in a]
    lags = [a["lag"] for a in attempts if "lag" in a and a["slot"] >= now-7*DAY]
    schedule.update(median_completion_seconds=median(lags) if lags else None,
                    completed_outside_minute=sum(lag >= 60 for lag in lags))
    result = dict(state=state, integrity_ok=not errors, issues=errors+issues, checked_utc=now.isoformat(),
                states=dict(Counter(a["state"] for a in attempts)),
                verified_payloads=sum("bytes" in a for a in attempts),
                latest_receipt=next((a["received"].isoformat() for a in reversed(attempts) if "received" in a), None),
                latest_credits_remaining=next((a["remaining"] for a in reversed(attempts) if "remaining" in a), None),
                median_request_seconds=median(elapsed) if elapsed else None,
                schedule=schedule, coverage=stats, drift=drift(active, now), supplement=supplement)
    if with_shadow and not errors:
        try:
            result["prospective"] = replay.summary() if replay else {"state": "replay_error"}
        except extra.REPLAY_ERRORS:
            result["prospective"] = {"state": "replay_error"}
    return result


def report(path=capture.DB, now=None, *, with_shadow=False):
    path = Path(path)
    if not path.exists():
        return dict(state="no_history", integrity_ok=True, issues=[], schedule={}, coverage={}, drift={})
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
            return inspect(db, now or capture.now(), with_shadow=with_shadow)
    except (sqlite3.Error, ValueError):
        return dict(state="error", integrity_ok=False, issues=["database_unreadable_or_invalid"],
                    schedule={}, coverage={}, drift={})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=capture.DB)
    data = report(parser.parse_args().db)
    print(json.dumps(data, indent=2, sort_keys=True))
    raise SystemExit(0 if data["integrity_ok"] else 2)
