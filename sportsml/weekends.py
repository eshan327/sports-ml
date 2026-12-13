"""H15. Paired forecast losses near first pitch on weekend days and other starts."""
from collections import Counter, defaultdict
import csv
from datetime import date, datetime
import json
from pathlib import Path
from random import Random
from statistics import fmean, median
from zoneinfo import ZoneInfo

import duckdb

from . import baseball, fetch, history
from .teams import TEAMS

OUT = Path("data/weekends")
EAST = ZoneInfo("America/New_York")
GROUPS = ("weekend_day", "other")
INPUTS = ("data/raw/games.parquet", "data/raw/line_history.parquet", "data/baseball/forecasts.csv")


def segment(local):
    return "weekend_day" if local.weekday() >= 5 and 12 <= local.hour < 17 else "other"


def load():
    retro, series = defaultdict(list), defaultdict(lambda: defaultdict(set))
    with Path(INPUTS[2]).open() as fp:
        for g in csv.DictReader(fp):
            retro[g["date"], g["home"], g["away"]].append(g)
    with duckdb.connect() as db:
        games = db.sql("""
            SELECT game_id, season::INT, date, home_team, away_team, home_score, away_score,
                   status, epoch(start_time_utc) FROM 'data/raw/games.parquet'
            WHERE season_type='regular' AND season::INT BETWEEN 2018 AND 2023
            ORDER BY date, game_id
        """).fetchall()
        for gid, t, h, a in db.sql("""
            SELECT game_id, epoch(quote_time_utc), home_american, away_american
            FROM 'data/raw/line_history.parquet' WHERE bookmaker='TeamRankings consensus'
                AND market='moneyline' AND line IS NULL AND quote_time_utc IS NOT NULL
        """).fetchall():
            series[gid][t].add((h, a))
    if len({g[0] for g in games}) != len(games):
        raise ValueError("Nonunique source IDs")
    keys = [(d, TEAMS.get(h), TEAMS.get(a)) for _, _, d, h, a, *_ in games]
    copies = Counter(keys)
    rows, exclusions = [], Counter()
    for game, key in zip(games, keys, strict=True):
        gid, year, day, _, _, hs, aws, status, start = game
        reason = history.join_reason(key, copies[key], retro[key], hs, aws, status)
        if not reason and (start is None or datetime.fromtimestamp(start, EAST).date().isoformat() != day):
            reason = "schedule_date"
        if reason or not series[gid]:
            exclusions[reason or "no_history"] += 1
            continue
        local = datetime.fromtimestamp(start, EAST)
        r = dict(game=gid, retro_id=retro[key][0]["game_id"], date=day, year=year,
                 eastern=local.isoformat(), group=segment(local), y=int(hs > aws))
        for horizon in (90, 5):
            cutoff = start - horizon*60
            obs, reason = history.snapshot(series[gid], cutoff)
            if reason:
                exclusions[f"{reason}_{horizon}"] += 1
                break
            t, pair = obs
            r[f"time_{horizon}"] = history.clock(t)
            r[f"age_{horizon}"] = (cutoff-t)/60
            r[f"home_{horizon}"], r[f"away_{horizon}"] = pair
            r[f"p_{horizon}"] = history.home_prob(pair)
        else:
            r["delta_brier"] = (r["p_5"]-r["y"])**2 - (r["p_90"]-r["y"])**2
            r["delta_log"] = baseball.logloss(r["p_5"], r["y"]) - baseball.logloss(r["p_90"], r["y"])
            rows.append(r)
    return rows, dict(source_rows=len(games), excluded=dict(exclusions), eligible=len(rows))


def summarize(rows):
    changed = [r for r in rows if r["p_90"] != r["p_5"]]
    better = sum((r["p_5"] > r["p_90"]) == bool(r["y"]) for r in changed)
    age = {}
    for h in (90, 5):
        a = sorted(r[f"age_{h}"] for r in rows)
        age[str(h)] = dict(median=median(a), p90=a[(9*len(a)-1)//10], over_120=sum(x > 120 for x in a))
    return dict(history.evaluate(rows, ["p_90", "p_5"], "p_90", intervals=False),
                age_minutes=age, updated=sum(r["time_90"] != r["time_5"] for r in rows),
                unchanged=len(rows)-len(changed), toward_winner=better, away_from_winner=len(changed)-better,
                mean_abs_move_changed=fmean(abs(r["p_5"]-r["p_90"]) for r in changed) if changed else None,
                delta_brier=fmean(r["delta_brier"] for r in rows), delta_log=fmean(r["delta_log"] for r in rows))


def contrast(rows):
    """Pool games within sampled weeks, preserving both groups in each draw."""
    weeks = defaultdict(lambda: [[0, 0.0, 0.0], [0, 0.0, 0.0]])
    for r in rows:
        block = weeks[date.fromisoformat(r["date"]).isocalendar()[:2]][GROUPS.index(r["group"])]
        block[0] += 1
        block[1] += r["delta_brier"]
        block[2] += r["delta_log"]
    rng = Random(1515)
    chunks = [weeks[w] for w in sorted(weeks)]
    result = {g: summarize([r for r in rows if r["group"] == g]) for g in GROUPS}
    result["weekend_minus_other"] = {}
    draws = defaultdict(list)
    for _ in range(2000):
        sample = rng.choices(chunks, k=len(chunks))
        n = [sum(w[i][0] for w in sample) for i in range(2)]
        if not all(n):
            continue
        for k, metric in enumerate(("delta_brier", "delta_log"), 1):
            values = [sum(w[i][k] for w in sample) / n[i] for i in range(2)]
            for group, value in zip(GROUPS, values):
                draws[group, metric].append(value)
            draws["weekend_minus_other", metric].append(values[0] - values[1])
    for metric in ("delta_brier", "delta_log"):
        result["weekend_minus_other"][metric] = result[GROUPS[0]][metric] - result[GROUPS[1]][metric]
        for g in (*GROUPS, "weekend_minus_other"):
            d = sorted(draws[g, metric])
            result[g][metric+"_ci95"] = [d[len(d)//40], d[-len(d)//40-1]]
    return result


def run():
    known = json.loads(Path("research/runs/history.json").read_bytes())["sha256"]
    inputs = {p: fetch.checksum(Path(p)) for p in INPUTS}
    if any(known[p] != inputs[p] for p in INPUTS):
        raise ValueError("H02 input vintage mismatch")
    rows, coverage = load()
    OUT.mkdir(exist_ok=True, parents=True)
    path = OUT / "games.csv"
    with path.open("w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    annual = {}
    for year in range(2018, 2024):
        annual[str(year)] = {}
        for group in GROUPS:
            subset = [r for r in rows if r["year"] == year and r["group"] == group]
            annual[str(year)][group] = dict(games=len(subset), delta_brier=fmean(r["delta_brier"] for r in subset),
                                            delta_log=fmean(r["delta_log"] for r in subset))
    report = dict(credit=baseball.CREDIT, source="Archangel0x01 v4, TeamRankings consensus",
                  inputs=inputs, protocol=fetch.checksum(Path("research/protocol-v16.md")),
                  games_sha256=fetch.checksum(path), coverage=coverage, primary=contrast(rows),
                  both_ages_le_120=contrast([r for r in rows if max(r["age_90"], r["age_5"]) <= 120]),
                  annual=annual)
    (OUT / "weekends.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n")
    return report


if __name__ == "__main__":
    data = run()
    print(baseball.CREDIT)
    for key in ("primary", "both_ages_le_120"):
        for segment_name, stats in data[key].items():
            print(key, segment_name, stats["delta_brier"], stats["delta_brier_ci95"])
