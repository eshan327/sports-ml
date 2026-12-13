"""H06, historical individual relief deployment. No same-day features or roster hindsight."""
import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from io import BufferedReader
from itertools import chain, groupby
import json
import math
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import duckdb

from . import baseball, fetch, history, workload

OUT = Path("data/deployment")
URL = "https://retrosheet.org/downloads/pitching.zip"
SHA = "c3b26f1eb38d21757962f2fabb185a5ba2db67e415705b8017fd75e91f72ebc7"
ROLE = ["bias", "is_home", "games28", "games1", "team_load2", "outings", "mean_bf",
        "finish_rate", "k_minus_bb", "inactive7"]
USAGE = ROLE + ["used1", "used2", "consecutive", "outings34"]
LENGTH = USAGE + ["extra_bf1", "extra_bf2", "extra_bf34"]
MODELS = {"constant": ["bias"], "role": ROLE, "usage": USAGE, "length": LENGTH}


@dataclass(frozen=True)
class Appearance:
    pitcher: str
    start: bool
    bf: int
    finish: int
    k_minus_bb: int


def appearances(offline):
    path = OUT / "pitching.zip"
    if not path.exists() and not offline:
        with TemporaryDirectory(dir=OUT) as folder:
            temp = Path(folder) / path.name
            fetch.curl(URL, temp)
            if fetch.checksum(temp) != SHA:
                raise ValueError("Retrosheet pitching release changed. Review before repinning.")
            temp.replace(path)
    if fetch.checksum(path) != SHA:
        raise ValueError("Unexpected pitching archive hash")
    by_team = defaultdict(list)
    with ZipFile(path) as z, BufferedReader(z.open("pitching.csv"), 1 << 20) as f:
        # Skip older seasons before decoding. Retrosheet game IDs start TEAMYYYY.
        text = (b.decode("latin1") for b in f if b.startswith(b"gid,") or b"2018" <= b[3:7] <= b"2026")
        for r in csv.DictReader(text):
            if r["stattype"] != "value" or r["gametype"] != "regular":
                continue
            if (r["p_gs"] == "1") != (r["p_seq"] == "1") or r["gid"][3:11] != r["date"]:
                raise ValueError(f"Inconsistent pitching row {r['gid']}")
            by_team[r["gid"], r["team"]].append(Appearance(
                r["id"], r["p_gs"] == "1", int(r["p_bfp"]), int(r["p_gf"] or 0),
                int(r["p_k"]) - int(r["p_w"])))
    return by_team


def candidates(team, prior, latest):
    """Prior contains (calendar lag, appearance list) for each previous team game."""
    arms = defaultdict(list)
    recent = 0
    for lag, appearances in prior:
        if not 1 <= lag <= 28:
            raise ValueError("Prior game outside the window")
        for a in appearances:
            arms[a.pitcher].append((lag, a))
            recent += int(lag <= 2 and not a.start)
    games1 = sum(lag == 1 for lag, _ in prior)
    for pitcher, records in sorted(arms.items()):
        if (len(records) < 3 or latest.get(pitcher) != team
                or any(a.start for _, a in records)):
            continue
        n = len(records)
        bf = sum(a.bf for _, a in records)
        counts, extra = [0]*29, [0]*29
        for lag, a in records:
            counts[lag] += 1
            extra[lag] += a.bf - 4
        yield pitcher, dict(
            bias=1, games28=len(prior), games1=games1,
            team_load2=recent, outings=n, mean_bf=bf / n,
            finish_rate=sum(a.finish for _, a in records) / n,
            k_minus_bb=sum(a.k_minus_bb for _, a in records) / max(bf, 1),
            inactive7=int(not any(counts[1:8])), used1=int(counts[1] > 0), used2=int(counts[2] > 0),
            consecutive=int(counts[1] > 0 and counts[2] > 0), outings34=counts[3]+counts[4],
            extra_bf1=extra[1], extra_bf2=extra[2], extra_bf34=extra[3]+extra[4])


def examples(games, pitching, coverage):
    """Build each date's candidate pool before adding today's usage to history."""
    past, unknown = defaultdict(list), defaultdict(set)
    latest, opening = {}, {}
    for day, slate in groupby(sorted(games, key=lambda g: g[0].day), key=lambda g: g[0].day):
        first = opening.setdefault(day.year, day)
        staged = []
        for g, expected, _ in slate:
            stats = coverage[day.year]
            for team, count in zip((g.home, g.away), expected):
                stats["team_games"] += 1
                arms = pitching.get((g.game_id, team), [])
                valid = (len(arms) == count + 1 and sum(a.start for a in arms) == 1
                         and len({a.pitcher for a in arms}) == len(arms))
                if not valid or g.completed != day or g.forfeit:
                    stats["mismatch" if not valid else "uncertain_day"] += 1
                    unknown[team].update((day, g.completed))
                    continue
                staged.append((team, arms))
                past[team] = [(d, a) for d, a in past[team] if (day-d).days <= 28]
                if (day-first).days < 28:
                    stats["warmup"] += 1
                elif (g.number != "0" or not g.decisive or
                      g.outs < (51 if g.home_score > g.away_score else 54)):
                    stats["nonstandard_today"] += 1
                elif any(0 <= (day-d).days <= 28 for d in unknown[team]):
                    stats["uncertain_history"] += 1
                else:
                    actual = {a.pitcher for a in arms if not a.start}
                    stats["evaluated_team_games"] += 1
                    stats["actual_relief"] += len(actual)
                    prior = [((day-d).days, a) for d, a in past[team]]
                    for pid, values in candidates(team, prior, latest):
                        y = int(pid in actual)
                        stats["candidates"] += 1
                        stats["covered_relief"] += y
                        yield dict(year=day.year, date=str(day), game=g.game_id, team=team,
                                   pitcher=pid, y=y, is_home=int(team == g.home), **values)
        today = defaultdict(set)
        for team, arms in staged:
            past[team].append((day, arms))
            for a in arms:
                today[a.pitcher].add(team)
        for pid, teams in today.items():
            latest[pid] = next(iter(teams)) if len(teams) == 1 else None


def fit(db, columns):
    """Newton steps using DuckDB to sum sufficient statistics on training seasons."""
    beta = [0.0] * len(columns)
    gradients = [f"sum((y-p)*{x})" for x in columns]
    info = [f"sum(p*(1-p)*{x}*{z})" for i, x in enumerate(columns) for z in columns[:i+1]]
    for _ in range(25):
        linear = " + ".join(f"({v})*{x}" for v, x in zip(beta, columns))
        sums = db.sql(f"""SELECT {','.join(gradients + info)}
                     FROM (SELECT *, 1/(1+exp(-({linear}))) AS p FROM training)""").fetchone()
        entries = iter(sums[len(beta):])
        matrix = [[0.0] * len(beta) for _ in beta]
        for i in range(len(beta)):
            for j in range(i+1):
                matrix[i][j] = matrix[j][i] = next(entries)
        delta = history.solve(matrix, sums[:len(beta)])
        beta = [a + b for a, b in zip(beta, delta)]
        if max(map(abs, delta)) < 1e-8:
            return dict(zip(columns, beta))
    raise ValueError("Logistic regression did not converge")


def ranking(rows):
    """Mean within-team concordance, equal weight for each informative team-game."""
    ranks = defaultdict(list)
    for _, group in groupby(rows, key=lambda r: (r["game"], r["team"])):
        arms = list(group)
        pairs = [(x, z) for x in arms for z in arms if x["y"] and not z["y"]]
        if pairs:
            for model in MODELS:
                ranks[model].append(fmean((x[model] > z[model]) + .5 * (x[model] == z[model])
                                          for x, z in pairs))
    return dict(informative_team_games=len(ranks["usage"]), **{m: fmean(v) for m, v in ranks.items()})


def describe(rows, intervals=False):
    summary = history.counts(rows)
    summary["candidates"] = summary.pop("games")
    summary["games"] = len({r["game"] for r in rows})
    summary["pitchers"] = len({r["pitcher"] for r in rows})
    summary["use_rate"] = fmean(r["y"] for r in rows)
    summary["ranking"] = ranking(rows)
    metrics = {}
    for m in MODELS:
        ll = [baseball.logloss(r[m], r["y"]) for r in rows]
        bs = [(r[m] - r["y"])**2 for r in rows]
        metrics[m] = dict(log_loss=fmean(ll), brier=fmean(bs), prediction=fmean(r[m] for r in rows))
        if intervals and m != "usage":
            metrics[m]["delta_ll_vs_usage"] = history.paired(
                rows, [x - baseball.logloss(r["usage"], r["y"]) for x, r in zip(ll, rows)])
            metrics[m]["delta_brier_vs_usage"] = history.paired(
                rows, [x - (r["usage"]-r["y"])**2 for x, r in zip(bs, rows)])
    summary["metrics"] = metrics
    groups = defaultdict(list)
    for r in rows:
        groups[f"used_d1_{r['used1']}_d2_{r['used2']}"].append(r)
        groups[f"length_decile_{int(10*r['length'])}"].append(r)
    summary["calibration"] = {
        k: dict(n=len(v), observed=fmean(r["y"] for r in v),
                **{m: fmean(r[m] for r in v) for m in MODELS}) for k, v in groups.items()}
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Require a cached pitching archive")
    parser.add_argument("--with-depletion", action="store_true", help="Reuse the checked pitching and game logs for H08")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    pitching = appearances(args.offline)
    print(baseball.CREDIT, flush=True)
    coverage = defaultdict(Counter)
    games = list(workload.logs(range(2018, 2027)))
    source = OUT / "features.csv"
    with source.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, ["year", "date", "game", "team", "pitcher", "y", *LENGTH])
        writer.writeheader()
        writer.writerows(examples(games, pitching, coverage))
    with duckdb.connect(config={"threads": 1}) as db:
        db.execute("CREATE TABLE training AS SELECT * FROM read_csv_auto(?) WHERE year < 2024",
                   [str(source)])
        betas = {m: fit(db, cols) for m, cols in MODELS.items()}
    rows = []
    with source.open() as fh, (OUT / "predictions.csv").open("w", newline="") as out:
        # Generated records have no multiline fields and begin with YYYY.
        reader = csv.DictReader(chain([next(fh)], (line for line in fh if line[:4] >= "2024")))
        writer = csv.DictWriter(out, [*reader.fieldnames, *MODELS])
        writer.writeheader()
        for r in reader:
            r["y"] = int(r["y"])
            for m, coef in betas.items():
                eta = sum(float(r[x]) * b for x, b in coef.items())
                r[m] = 1 / (1 + math.exp(-eta))
            writer.writerow(r)
            rows.append(r)
    summary = describe(rows, True)
    by_year = {year: describe([r for r in rows if int(r["year"]) == year])
               for year in (2024, 2025, 2026)}
    inputs = [Path("research/protocol-v4.md"), *[workload.ROOT / "raw" / f for f in baseball.FILES]]
    report = dict(credit=baseball.CREDIT, pitching_url=URL, pitching_hash=SHA,
                  inputs={str(p): fetch.checksum(p) for p in inputs}, coverage=coverage,
                  betas=betas, evaluation=summary, annual=by_year)
    (OUT / "summary.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(summary["metrics"])
    if args.with_depletion:
        from . import depletion
        depletion.main(pitching, games)


if __name__ == "__main__":
    main()
