"""H07. DraftKings total bases around Underdog MLB lineup posts."""
import argparse
from collections import Counter, defaultdict
from datetime import timedelta
from itertools import groupby
import json
from math import isfinite
from pathlib import Path
from random import Random
from statistics import fmean
from tempfile import TemporaryDirectory

import duckdb

from .contracts import devig, overround
from .fetch import checksum, curl

ROOT = Path("data/lineups")
SOURCE = "https://huggingface.co/datasets/SmartStake/mlb-lineup-reactions"
REVISION = "94c5b194a8d12c7f3a560a7c9569c28c7524d019"
SHA = {
    "2026-03": "5243c5ff693964ade65d639ec9236ed299e9305f69449ad6b50d47c7c6a1d46a",
    "2026-04": "da3a0bf675b824a33d31e126501c1144a904e4cca5cc371bcd7824bf3f8ec734",
    "2026-05": "5a82e54d23291081cab38bbc0a970b62cb7782438b6b7554ce410f7f51ede508",
    "2026-06": "234674dc77dfbd2098f7c8237dfcaf243cb24a472bd5eaf758d34f6ee35016d1",
    "2026-07": "d4c4cdf4491b0a5bcbd088bd34d0b9389f776b25fc238f5f6928ca24e2b98e13",
}
MARKS = {"lead": -150, "before": 0, "after": 150, "late": 450, "end": 600}


def prepare(offline):
    ROOT.mkdir(parents=True, exist_ok=True)
    paths = []
    for month, expected in SHA.items():
        path = ROOT / f"{month}.parquet"
        if not offline and not path.exists():
            with TemporaryDirectory(dir=ROOT) as folder:
                tmp = Path(folder) / path.name
                curl(f"{SOURCE}/resolve/{REVISION}/mon={month}/part-000.parquet", tmp)
                if checksum(tmp) != expected:
                    raise ValueError(f"Upstream drift in {month}")
                tmp.replace(path)
        if checksum(path) != expected:
            raise ValueError(f"Corrupt {month} partition")
        paths.append(str(path))
    return paths


def select_posts(posts):
    per_game, per_post = defaultdict(list), defaultdict(set)
    for event, game, stamp in posts:
        if not event or not game or stamp is None:
            raise ValueError("Missing post identity")
        per_game[game].append((stamp, event))
        per_post[event].add(game)
    ambiguous = [games for games in per_post.values() if len(games) > 1]
    dropped = set().union(*ambiguous)
    chosen, overlap = {}, 0
    for game, events in sorted(per_game.items()):
        if game in dropped:
            continue
        events.sort()
        stamp, event = events[0]
        if len(events) > 1 and events[1][0] - stamp <= timedelta(minutes=25):
            overlap += 1
            continue
        chosen[game] = event, stamp
    return chosen, dict(games=len(per_game), posts=len(per_post), post_game_links=len(posts),
                        ambiguous_posts=len(ambiguous), quarantined_games=len(dropped),
                        near_posts_games=overlap, chosen_games=len(chosen))


def snapshot(ticks, at):
    """Latest per side in [at-150, at). Keep invalidating updates in the lookup."""
    legs, offsets = [], []
    for side in ("over", "under"):
        window = [t for t in ticks if t[0] == side and at - 150 <= t[1] < at]
        if not window:
            return {"state": "missing"}
        latest = max(t[1] for t in window)
        unique = {t[2:] for t in window if t[1] == latest}
        if len(unique) != 1:
            return {"state": "conflict"}
        price, suspended, alt = unique.pop()
        if suspended is not False or price is None or not isfinite(price) or price <= 1.02:
            return {"state": "unavailable"}
        if alt is not False:
            return {"state": "alternate"}
        legs.append(price)
        offsets.append(latest)
    if abs(offsets[0] - offsets[1]) > 10:
        return {"state": "asynchronous"}
    if not 0 <= overround(legs) <= 0.20:
        return {"state": "margin"}
    return dict(state="ok", p=devig(legs)[0], prices=legs, seconds=offsets)


BOUNDS = {"pre": -150, "post": 0, "next": 150, "late": 450}


def revisions(ticks):
    """H07b. Count only explicit updates, including status breaks on invalid prices."""
    states = []
    for stamp, batch in groupby(sorted((t for t in ticks if t[0] == "over"), key=lambda t: t[1]),
                                key=lambda t: t[1]):
        values = {t[2:] for t in batch}
        raw = None
        if len(values) == 1:
            price, suspended, alt = values.pop()
            if (suspended is False and alt is False and price is not None
                    and isfinite(price) and price > 1.02):
                raw = 1 / price
        states.append((stamp, raw))

    observed, comparable, moves, first = set(), set(), set(), None
    for i, (stamp, raw) in enumerate(states):
        if raw is None:
            continue
        span = next((k for k, start in BOUNDS.items() if start <= stamp < start + 150), None)
        if span is None:
            continue
        observed.add(span)
        if i:
            prev_stamp, prev = states[i-1]
            if prev is not None and stamp - prev_stamp <= 150:
                comparable.add(span)
                if abs(raw - prev) < .01:
                    continue
                moves.add(span)
                if span == "post" and first is None:
                    first = (prev, raw)
    retained = None
    end = [raw for t, raw in states if 450 <= t < 600]
    if first and end and end[-1] is not None:
        retained = (end[-1] - first[0]) / (first[1] - first[0]) >= .5
    return dict(observed=sorted(observed), comparable=sorted(comparable),
                moves=sorted(moves), retained=retained)


def activity(panels, chosen):
    by_game = defaultdict(list)
    refreshed, movers = [], 0
    for row in panels:
        by_game[row["game"]].append(row)
        if "post" in row["moves"]:
            movers += 1
            if row["retained"] is not None:
                refreshed.append((row["date"], row["game"], {"half_preserved": row["retained"]}))

    def rates(field):
        games = []
        for game, (_, stamp) in chosen.items():
            any_event = {k: any(k in row[field] for row in by_game[game]) for k in BOUNDS}
            games.append((stamp.date().isoformat(), game, dict(
                any_event, post_less_pre=any_event["post"]-any_event["pre"],
                post_less_late=any_event["post"]-any_event["late"])))
        result = estimate(games)
        del result["players_by_game"]
        result["game_counts"] = {k: sum(r[2][k] for r in games) for k in BOUNDS}
        result["player_game_counts"] = {k: sum(k in row[field] for row in panels) for k in BOUNDS}
        return result

    return dict(observed=rates("observed"), revisions=rates("moves"), movers=movers,
                comparable=rates("comparable"), retained_count=sum(v["half_preserved"] for _, _, v in refreshed),
                missing_end=movers-len(refreshed), persistence=estimate(refreshed))


def load(paths):
    with duckdb.connect(config={"threads": 3}) as db:
        db.read_parquet(paths).create_view("ticks")
        mapping = db.sql("""
            SELECT event_id, game_id, tweet_ts, count(*) FROM ticks GROUP BY ALL
        """).fetchall()
        chosen, flow = select_posts([row[:3] for row in mapping])
        flow["rows"] = sum(row[3] for row in mapping)
        db.execute("CREATE TABLE chosen(game_id VARCHAR, event_id VARCHAR)")
        db.executemany("INSERT INTO chosen VALUES(?,?)", [(g, e) for g, (e, _) in chosen.items()])
        # Keep alternate flags until after the time lookup. offset_sec is rounded upstream.
        query = db.execute("""
            SELECT game_id, player_id, side, epoch(ts - tweet_ts), odds, is_suspended, is_alt
            FROM ticks JOIN chosen USING(game_id,event_id)
            WHERE book='draftkings' AND market='bases' AND line=1.5
                AND player_id IS NOT NULL AND ts IS NOT NULL AND side IN ('over','under')
            ORDER BY game_id, player_id, ts, side
        """)
        stream = (row for batch in iter(lambda: query.fetchmany(4096), []) for row in batch)
        panels = []
        for (game, player), rows in groupby(stream, lambda row: row[:2]):
            ticks = [row[2:] for row in rows]
            event, stamp = chosen[game]
            panels.append(dict(game=game, player=player, post=event, date=stamp.date().isoformat(),
                               **revisions(ticks),
                               **{key: snapshot(ticks, t) for key, t in MARKS.items()}))
    flow.update(players_by_game=len(panels), games_with_ticks=len({r["game"] for r in panels}))
    flow["mark_states"] = {k: dict(Counter(r[k]["state"] for r in panels)) for k in MARKS}
    return panels, flow, chosen


def game_means(rows):
    """A player is one row per game. Give each game one vote."""
    games = defaultdict(list)
    for day, game, values in rows:
        games[day, game].append(values)
    return [(day, {k: fmean(v[k] for v in values) for k in values[0]})
            for (day, _), values in sorted(games.items())]


def estimate(rows):
    games = game_means(rows)
    days = defaultdict(list)
    for day, metrics in games:
        days[day].append(metrics)
    stats = dict(players_by_game=len(rows), games=len(games), days=len(days))
    if not rows:
        return stats
    stats["means"] = {k: fmean(v[k] for _, v in games) for k in games[0][1]}
    if len(days) < 2:
        return stats
    stats["intervals"] = {}
    rng = Random(707)
    # Draw once per day block, sharing the game counts across metrics.
    counts = [len(d) for d in days.values()]
    indices = list(range(len(days)))
    draws = [rng.choices(indices, k=len(days)) for _ in range(2000)]
    sizes = [sum(map(counts.__getitem__, draw)) for draw in draws]
    for k in stats["means"]:
        totals = [sum(v[k] for v in d) for d in days.values()]
        reps = sorted(sum(map(totals.__getitem__, draw)) / n for draw, n in zip(draws, sizes))
        stats["intervals"][k] = [reps[49], reps[1949]]
    return stats


def analyze(panels):
    primary, later, retained = [], [], []
    count = Counter()
    for row in panels:
        if any(row[k]["state"] != "ok" for k in ("lead", "before", "after")):
            continue
        day, game = row["date"], row["game"]
        before = row["before"]["p"]
        prior = abs(before - row["lead"]["p"])
        change = row["after"]["p"] - before
        post = abs(change)
        metrics = dict(prior=prior, post=post, excess=post-prior,
                       large_prior=prior >= .01, large_post=post >= .01)
        primary.append((day, game, metrics))
        if row["end"]["state"] == row["late"]["state"] == "ok":
            drift = abs(row["end"]["p"] - row["late"]["p"])
            later.append((day, game, dict(metrics, drift=drift, post_less_drift=post-drift)))
        if post >= .01:
            count["moves"] += 1
            if row["end"]["state"] != "ok":
                count["missing_end"] += 1
                continue
            p = row["end"]["p"]
            follow, fade = row["after"]["prices"]
            if change < 0:
                p, follow, fade = 1 - p, fade, follow
            retained.append((day, game, dict(half_preserved=(row["end"]["p"] - before)/change >= .5,
                                             follow_mark=p*follow-1, fade_mark=(1-p)*fade-1)))
    return dict(primary=estimate(primary), early=estimate([r for r in primary if r[0] < "2026-06"]),
                later=estimate([r for r in primary if r[0] >= "2026-06"]),
                late_control=estimate(later), persistence=estimate(retained),
                large_moves=count["moves"], missing_end=count["missing_end"])


def run(offline=False):
    panels, flow, chosen = load(prepare(offline))
    details = ROOT / "panels.jsonl"
    with details.open("w") as out:
        for row in panels:
            print(json.dumps(row, allow_nan=False), file=out)
    report = dict(credit="SmartStake (2026). SmartStake MLB Lineup Reactions. CC BY 4.0. "
                         "Filtered paired quotes, removed margin and aggregated game changes.",
                  source=f"{SOURCE}/tree/{REVISION}", sha256=SHA,
                  protocol=checksum(Path("research/protocol-v5.md")),
                  panels_sha256=checksum(details), flow=flow, **analyze(panels),
                  h07b=activity(panels, chosen))
    (ROOT / "lineups.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    print(json.dumps(run(parser.parse_args().offline), indent=2))
