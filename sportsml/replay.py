"""H01. Replay paired moneylines, then attach retrospective outcome labels."""
import argparse
from bisect import bisect_right
from operator import attrgetter
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import groupby
from math import isfinite
from pathlib import Path
from random import Random
from statistics import fmean, median
from zoneinfo import ZoneInfo
import csv
import json

from .contracts import devig, grade, overround
from .fetch import RAW, PIN, inputs, checksum, prepare
from .teams import SMARTSTAKE

TARGET = "draftkings"
REFERENCES = ("betmgm", "caesars", "fanatics", "fanduel")
LEADS = (120, 90, 60, 30, 15)
EAST = ZoneInfo("America/New_York")
OUT = Path("data/replay")
LABELS = Path("data/baseball/forecasts.csv")

@dataclass(frozen=True)
class Tick:
    ts: datetime
    odds: float | None
    state: str


def collapse(rows):
    """Rows with the same key and timestamp have no reliable ordering."""
    ticks = []
    for stamp, group in groupby(sorted(rows, key=lambda x: x[0]), lambda x: x[0]):
        values = set(group)
        if len(values) > 1:
            ticks.append(Tick(stamp, None, "conflict"))
            continue
        _, price, deleted, suspended = values.pop()
        if deleted:
            state = "deleted"
        elif suspended:
            state = "suspended"
        elif (deleted is None or suspended is None or price is None
              or not isfinite(price) or price <= 1.02):
            state = "invalid"
        else:
            state = "open"
        ticks.append(Tick(stamp, price if state == "open" else None, state))
    return ticks


_stamp = attrgetter("ts")


def board(streams, book, at, max_age=7200, method="proportional"):
    prices, stamps = [], []
    for side in ("home", "away"):
        ticks = streams.get((book, side), ())
        index = bisect_right(ticks, at, key=_stamp)
        if not index:
            return {"state": "absent"}
        tick = ticks[index - 1]
        if tick.state != "open":
            return {"state": tick.state, "ts": tick.ts}
        if (at - tick.ts).total_seconds() > max_age:
            return {"state": "stale", "ts": tick.ts}
        prices.append(tick.odds)
        stamps.append(tick.ts)
    margin = overround(prices)
    if not 0 <= margin <= 0.10:
        return {"state": "margin", "margin": margin}
    return dict(state="open", prices=prices, ts=stamps, margin=margin,
                home=devig(prices, method=method)[0])


def panel(streams, at, max_age, method):
    books = {b: board(streams, b, at, max_age, method) for b in (TARGET, *REFERENCES)}
    eligible = [books[b]["home"] for b in REFERENCES if books[b]["state"] == "open"]
    ref = median(eligible) if len(eligible) >= 3 else None
    return dict(at=at, books=books, reference=ref, target=books[TARGET].get("home"))


def signal(snapshot):
    p = snapshot["reference"]
    if p is None or snapshot["target"] is None:
        return None
    prices = snapshot["books"][TARGET]["prices"]
    edges = [prices[0] * p - 1, prices[1] * (1 - p) - 1]
    side = int(edges[1] > edges[0])
    if edges[side] >= 0.01:
        return dict(at=snapshot["at"], pick=("home", "away")[side],
                    price=prices[side], proxy_edge=edges[side])
    return None


def decide(streams, start, max_age=7200, method="proportional"):
    """Freeze the first decision. No later state or score is an argument to signal()."""
    panels, order, first = [], None, None
    for lead in LEADS:
        snap = panel(streams, start - timedelta(minutes=lead), max_age, method)
        panels.append(snap)
        if snap["target"] is not None and snap["reference"] is not None:
            first = first or snap
            order = order or signal(snap)
    fills = {}
    if order:
        for wait in (0, 60, 300):
            arrival = order["at"] + timedelta(seconds=wait)
            book = board(streams, TARGET, arrival, max_age, method)
            state = book["state"]
            if state == "open":
                actual = book["prices"][int(order["pick"] == "away")]
                state = "survived" if actual >= order["price"] else "below_limit"
            fills[str(wait)] = dict(at=arrival, state=state, board=book)
    close = panel(streams, start - timedelta(minutes=5), max_age, method)
    return dict(panels=panels, first=first, order=order, arrivals=fills, close=close)


def read_archive(books=(TARGET, *REFERENCES)):
    import duckdb

    paths = [str(RAW / key) for key in inputs() if key.endswith(".parquet")]
    with duckdb.connect(config={"threads": 4}) as db:
        db.read_parquet(paths).create_view("ticks")
        ids = db.sql("""
            select game_id, home_team, away_team, min(start_time), max(start_time),
                   count(*), countif(ts >= start_time or ts is null or start_time is null)
            from ticks group by all order by game_id
        """).fetchall()
        if len(ids) != len(set(row[0] for row in ids)):
            raise ValueError("Game identifier has multiple team pairs")
        quotes = db.execute("""
            select game_id, book, side, ts, odds, is_deleted, is_suspended, max_bet_size
            from ticks where market='moneyline' and line is null and is_alt=false
            and side in ('home','away') and book in (select unnest(?))
        """, [list(books)]).fetchall() if books else ()
    streams = defaultdict(lambda: defaultdict(list))
    counts = Counter()
    for gid, book, side, stamp, price, deleted, suspended, size in quotes:
        counts[book] += 1
        if stamp is not None:
            streams[gid][book, side].append((stamp, price, deleted, suspended))
        if book == TARGET and size is not None:
            counts["target_with_size"] += 1
    audit = dict(raw_rows=sum(r[5] for r in ids), raw_ids=len(ids),
                 multiple_starts=sum(r[3] != r[4] for r in ids),
                 invalid_times=sum(r[6] for r in ids), target_rows_with_size=counts["target_with_size"],
                 filtered_rows=dict(sorted(counts.items())))
    return ids, streams, audit


def universe(ids):
    def key(row):
        _, home, away, start, *_ = row
        return (start.replace(tzinfo=UTC).astimezone(EAST).date().isoformat(),
                SMARTSTAKE.get(home), SMARTSTAKE.get(away))
    counts = Counter(map(key, ids))
    for row in ids:
        gid, home, away, start, last, n, bad = row
        day, h, a = key(row)
        if bad:
            reason = "invalid_time"
        elif start != last:
            reason = "schedule_changed"
        elif not h or not a or h == a:
            reason = "unknown_team"
        elif counts[day, h, a] > 1:
            reason = "duplicate_matchup"
        else:
            reason = "kept"
        yield dict(id=gid, day=day, home=h, away=a, start=start, last_start=last,
                   home_name=home, away_name=away, rows=n, eligibility=reason)


def label(event, results):
    games = results.get((event["day"], event["home"], event["away"]), [])
    if len(games) != 1 or games[0]["game_number"] != "0":
        return {"state": "missing_or_doubleheader"}
    game = games[0]
    scores = [int(game[k + "_score"]) for k in ("home", "away")]
    minimum_outs = 51 if scores[0] > scores[1] else 54
    if (int(game["outs"]) < minimum_outs or game["forfeit"] or game["completed"] != event["day"]
            or scores[0] == scores[1]):
        return {"state": "nonstandard_finish"}
    return dict(state="matched", game_id=game["game_id"], scores=scores)


def interval(pairs):
    """Percentile bootstrap of the ratio of sums, resampling entire game dates."""
    groups = defaultdict(list)
    for day, value in pairs:
        groups[day].append(value)
    blocks = [(sum(group), len(group)) for _, group in sorted(groups.items())]
    n = len(pairs)
    stats = dict(n=n, days=len(blocks), mean=fmean(v for _, v in pairs) if n else None)
    # Tiny samples can produce degenerate intervals, especially when every pick loses.
    if len(blocks) >= 10:
        rng = Random(20261213)
        draws = []
        for _ in range(4000):
            sample = rng.choices(blocks, k=len(blocks))
            draws.append(sum(s for s, _ in sample) / sum(i for _, i in sample))
        draws.sort()
        stats["day_bootstrap_95"] = [draws[99], draws[3899]]
    return stats


def summarize(records):
    first = [r for r in records if r["first"]]
    signals = [r for r in first if r["order"]]
    valid = [r for r in first if r["close"]["target"] is not None]
    gaps = [r["first"]["reference"] - r["first"]["target"] for r in valid]
    moves = [r["close"]["target"] - r["first"]["target"] for r in valid]
    deltas = [(move - gap / 2)**2 - move**2 for move, gap in zip(moves, gaps)]
    diagnostic = dict(no_change_mse=fmean(m*m for m in moves) if moves else None,
                      half_gap_mse=fmean((m-g/2)**2 for m,g in zip(moves, gaps)) if moves else None,
                      mse_change=interval([(r["day"], d) for r,d in zip(valid, deltas)]))
    if gaps and sum(g*g for g in gaps):
        diagnostic["slope_through_zero"] = sum(g*m for g,m in zip(gaps, moves)) / sum(g*g for g in gaps)
    delays = {}
    for wait in ("0", "60", "300"):
        states = Counter(r["arrivals"][wait]["state"] for r in signals)
        fills = [r for r in signals if r["arrivals"][wait]["state"] == "survived"]
        realized, close_values = [], []
        for row in fills:
            order = row["order"]
            p = row["close"]["reference"]
            if p is not None:
                fair = p if order["pick"] == "home" else 1-p
                close_values.append((row["day"], fair * order["price"] - 1))
            if row["label"]["state"] == "matched":
                ticket = grade(market="moneyline", pick=order["pick"], stake=1,
                               decimal=order["price"], score_final=row["label"]["scores"])
                realized.append((row["day"], ticket["net"]))
        observed = sum(
            r["arrivals"][wait]["board"]["ts"][int(r["order"]["pick"] == "away")]
            > r["order"]["at"] for r in fills)
        delays[wait] = dict(states=dict(states), ungraded=len(fills)-len(realized),
                            new_picked_side_tick=observed, carry_only=len(fills)-observed,
                            total_net=sum(v for _, v in realized),
                            roi=interval(realized), closing_value=interval(close_values),
                            roi_after_1pct=interval([(d, v-0.01) for d,v in realized]))
    return dict(games=len(records), eligible=len(first), diagnostic=diagnostic,
                signals=len(signals), signal_proxy=interval([(r["day"], r["order"]["proxy_edge"])
                                                            for r in signals]),
                delays=delays)


def encode(value):
    if isinstance(value, datetime):
        return value.isoformat() + "Z"
    raise TypeError(type(value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-coverage", action="store_true", help="Reuse the same ticks for H04")
    args = parser.parse_args()
    prepare(offline=True)
    OUT.mkdir(parents=True, exist_ok=True)
    books = (TARGET, *REFERENCES)
    if args.with_coverage:
        from . import coverage
        books = tuple(dict.fromkeys((*books, *coverage.BOOKS)))
    ids, quotes, audit = read_archive(books)
    streams = {gid: {k: collapse(rows) for k, rows in data.items()} for gid, data in quotes.items()}
    del quotes
    if args.with_coverage:
        for book in set(coverage.BOOKS) - {TARGET, *REFERENCES}:
            audit["filtered_rows"].pop(book, None)
        coverage.write("historical", (ids, streams))
    events = list(universe(ids))
    audit["eligibility"] = dict(Counter(e["eligibility"] for e in events))
    games = defaultdict(list)
    with LABELS.open() as f:
        for g in csv.DictReader(f):
            games[g["date"], g["home"], g["away"]].append(g)
    with (OUT / "universe.jsonl").open("w") as ledger:
        for event in events:
            print(json.dumps(event, default=encode), file=ledger)
    variants = {}
    for name, age, method in [("primary", 7200, "proportional"),
                              ("fresh", 1800, "proportional"), ("power", 7200, "power")]:
        records = []
        with (OUT / f"{name}.jsonl").open("w") as ledger:
            for e in events:
                if e["eligibility"] != "kept":
                    continue
                replay = decide(streams.get(e["id"], {}), e["start"], age, method)
                row = dict(e, **replay, label=label(e, games))
                records.append(row)
                print(json.dumps(row, default=encode, allow_nan=False), file=ledger)
        variants[name] = summarize(records)
        if name == "primary":
            audit["labels"] = dict(Counter(r["label"]["state"] for r in records))
            audit["panel_target_states"] = dict(Counter(
                s["books"][TARGET]["state"] for r in records for s in r["panels"]))
    report = dict(audit=audit, variants=variants, manifest=checksum(PIN),
                  forecasts=checksum(LABELS), protocol=checksum(Path("research/protocol-v1.md")),
                  ledgers={f.name: checksum(f) for f in sorted(OUT.glob("*.jsonl"))})
    (OUT / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(audit, indent=2))
    print(json.dumps(variants["primary"], indent=2))


if __name__ == "__main__":
    main()
