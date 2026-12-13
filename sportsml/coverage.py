"""Compare sparse free-feed coverage with a historical schedule simulation (H04)."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
import json
from pathlib import Path
import sqlite3
from statistics import median

from .capture import DB, EAST, SLOTS, parse
from .contracts import devig, overround
from .fetch import prepare
from .replay import TARGET, board, collapse, interval, read_archive, signal, universe

BOOKS = (TARGET, "betmgm", "betrivers", "fanduel")


def in_window(start, day):
    local = start.astimezone(EAST)
    return local.date().isoformat() == day and 19 * 3600 <= (
        local.hour * 3600 + local.minute * 60 + local.second) <= 20 * 3600


def snapshot(at, prices):
    pairs = {k: v for k, v in prices.items() if k in BOOKS and 0 <= overround(v) <= 0.1}
    refs = [devig(v)[0] for k, v in pairs.items() if k != TARGET]
    return dict(at=at, books={k: {"prices": v} for k, v in pairs.items()},
                target=devig(pairs[TARGET])[0] if TARGET in pairs else None,
                reference=median(refs) if len(refs) == 3 else None)


def historical(archive=None):
    if archive is None:
        prepare(offline=True)
        ids, quotes, _ = read_archive(BOOKS)
    else:
        ids, streams = archive
    for event in universe(ids):
        start, day = event["start"].replace(tzinfo=UTC), event["day"]
        if event["eligibility"] != "kept" or not in_window(start, day):
            continue
        if archive is None:
            stream = {k: collapse(rows) for k, rows in quotes[event["id"]].items()}
        else:
            stream = streams.get(event["id"], {})
        slots = []
        for time in SLOTS:
            at = datetime.fromisoformat(day + "T" + time).replace(tzinfo=EAST).astimezone(UTC)
            states = {b: board(stream, b, at.replace(tzinfo=None)) for b in BOOKS}
            slots.append(snapshot(at, {b: s["prices"] for b, s in states.items()
                                       if s["state"] == "open"}))
        yield day, slots


def receipts(sport, path=DB):
    if not path.exists():
        return
    grouped = defaultdict(dict)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for event, slot, received, start, home, away, book, h, a in db.execute("""
            SELECT event, slot, received, scheduled, home, away, book, home_decimal, away_decimal
            FROM quotes JOIN attempts USING (id, sport, slot)
            WHERE sport=? AND mode='tick' ORDER BY slot, event, book
        """, (sport,)):
            local = parse(slot).astimezone(EAST)
            day, time = local.date().isoformat(), local.strftime("%H:%M")
            if not in_window(parse(start), day) or time not in SLOTS:
                continue
            windows = grouped[day, event, start, home, away]
            windows.setdefault(time, (parse(received), {}))[1][book] = [h, a]
    for (day, *_), windows in sorted(grouped.items()):
        if SLOTS[0] in windows:
            yield day, [snapshot(*windows[t]) if t in windows else None for t in SLOTS]


def report(rows):
    counts = Counter(games=0, target_at_start=0, complete_at_start=0,
                     signals=0, survived=0, missing_after_signal=0)
    differences, elapsed = [], []
    for day, (initial, delayed, late) in rows:
        counts["games"] += 1
        if initial["target"] is None:
            continue
        counts["target_at_start"] += 1
        if initial["reference"] is None:
            continue
        counts["complete_at_start"] += 1
        order = signal(initial)
        if delayed and delayed["target"] is not None:
            counts["target_after_five_minutes"] += 1
            elapsed.append((delayed["at"] - initial["at"]).total_seconds())
        if order:
            counts["signals"] += 1
            if delayed is None or delayed["target"] is None:
                counts["missing_after_signal"] += 1
            else:
                odds = delayed["books"][TARGET]["prices"][int(order["pick"] == "away")]
                counts["survived" if odds >= order["price"] else "below_limit"] += 1
        if late and late["target"] is not None:
            move = late["target"] - initial["target"]
            gap = initial["reference"] - initial["target"]
            differences.append((day, (move - gap / 2)**2 - move**2))
    return dict(counts=counts, median_delay_seconds=median(elapsed) if elapsed else None,
                half_gap_minus_no_change_mse=interval(differences))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=("historical", "mlb"))
    write(parser.parse_args().source)


def write(source, archive=None):
    result = dict(source=source, **report(historical(archive) if source == "historical" else receipts(source)))
    summary = json.dumps(result, indent=2) + "\n"
    if source == "historical":
        Path("data/coverage.json").write_text(summary)
    print(summary, end="")


if __name__ == "__main__":
    main()
