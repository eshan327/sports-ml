"""H08. Signed late-run contrasts from frozen H06 deployment forecasts."""
from collections import defaultdict, deque
import csv
from datetime import date
import json
import math
from pathlib import Path
import random
from statistics import fmean, pstdev

from . import baseball, deployment, fetch, workload

OUT = Path("data/depletion")
REST = {"used1", "used2", "consecutive", "extra_bf1", "extra_bf2"}


def strength(records, day, prior):
    """A past-only relief K-minus-walk rate shrunk toward the frozen training pool."""
    recent = [a for when, a in records if 1 <= (day - when).days <= 365]
    return (sum(a.k_minus_bb for a in recent) + 100 * prior) / (sum(a.bf for a in recent) + 100)


def weighted(values, weights):
    return sum(v*w for v, w in zip(values, weights, strict=True)) / sum(weights)


def team_quality(rows, day, history, prior, beta):
    q, length, rest, usage = [], [], [], []
    for r in rows:
        q.append(strength(history[r["pitcher"]], day, prior))
        eta = sum(b * float(r[k]) for k, b in beta.items() if k not in REST)
        rest.append(1 / (1 + math.exp(-eta)))
        length.append(float(r["length"]))
        usage.append(float(r["usage"]))
    return dict(n=len(q), length=weighted(q, length), rest=weighted(q, rest), usage=weighted(q, usage))


def contrast(home, away, scores):
    h, a = map(workload.linescore, scores)
    if any(len(v) < 8 or None in v[:8] for v in (h, a)):
        return None
    # The away batting line counts runs allowed by the home staff.
    early, late = sum(a[:3]) - sum(h[:3]), sum(a[5:8]) - sum(h[5:8])
    out = dict(early=early, late=late, difference=late-early)
    for ref in ("rest", "usage"):
        out[ref] = 100 * ((home[ref]-home["length"]) - (away[ref]-away["length"]))
    for side, values in (("home", home), ("away", away)):
        out.update({f"{side}_{k}": v for k, v in values.items()})
    return out


def build(beta, pitching=None, games=None):
    if pitching is None:
        pitching = deployment.appearances(offline=True)
    if games is None:
        games = workload.logs(range(2018, 2027))
    days = defaultdict(list)
    for g, _, scores in games:
        if 2018 <= g.day.year <= 2026 and g.day == g.completed and not g.forfeit:
            days[g.day].append((g, scores))
    predictions = defaultdict(list)
    with (deployment.OUT / "predictions.csv").open() as fh:
        for r in csv.DictReader(fh):
            predictions[r["game"], r["team"]].append(r)
    history = defaultdict(deque)
    numerator = denominator = 0
    rows = []
    for day, slate in sorted(days.items()):
        if day.year >= 2024:
            for g, scores in slate:
                keys = [(g.game_id, team) for team in (g.home, g.away)]
                if not all(k in predictions for k in keys):
                    continue
                teams = [team_quality(predictions[k], day, history, numerator / denominator, beta)
                         for k in keys]
                values = contrast(*teams, scores)
                if values:
                    rows.append(dict(date=str(day), game=g.game_id, **values))
        # Make all prior-day results available together, never between games of a slate.
        for g, _ in slate:
            for team in (g.home, g.away):
                for a in pitching.get((g.game_id, team), []):
                    if a.start:
                        continue
                    if day.year < 2024:
                        numerator += a.k_minus_bb
                        denominator += a.bf
                    if day.year >= 2023:
                        records = history[a.pitcher]
                        while records and (day - records[0][0]).days >= 365:
                            records.popleft()
                        records.append((day, a))
    return rows, dict(k_minus_walks=numerator, batters=denominator, rate=numerator / denominator)


def slope(stats):
    n, sx, sy, sxx, sxy = map(sum, zip(*stats))
    return (sxy - sx * sy / n) / (sxx - sx * sx / n)


def summary(rows, ref, intervals):
    weeks = defaultdict(list)
    for r in rows:
        weeks[date.fromisoformat(r["date"]).isocalendar()[:2]].append(r)
    x = [r[ref] for r in rows]
    report = dict(games=len(rows), weeks=len(weeks), mean_pp=fmean(x), sd_pp=pstdev(x))
    for outcome in ("late", "early", "difference"):
        blocks = [(len(v), sum(r[ref] for r in v), sum(r[outcome] for r in v),
                   sum(r[ref]**2 for r in v), sum(r[ref]*r[outcome] for r in v))
                  for v in weeks.values()]
        estimate = slope(blocks)
        result = dict(slope=estimate, runs_per_sd=estimate*report["sd_pp"])
        if intervals:
            rng = random.Random(241213)
            samples = sorted(slope(rng.choices(blocks, k=len(blocks))) for _ in range(2000))
            result["week_ci95"] = [samples[50], samples[-51]]
        report[outcome] = result
    return report


def main(pitching=None, games=None):
    OUT.mkdir(exist_ok=True, parents=True)
    paths = [deployment.OUT / "predictions.csv", deployment.OUT / "summary.json",
             Path("research/protocol-v7.md")]
    source = json.loads(paths[1].read_text())
    for p, digest in source["inputs"].items():
        if fetch.checksum(Path(p)) != digest:
            raise ValueError(f"H06 input changed: {p}")
    rows, prior = build(source["betas"]["length"], pitching, games)
    with (OUT / "games.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report = dict(credit=baseball.CREDIT, prior=prior,
                  sha256={str(p): fetch.checksum(p) for p in paths},
                  h06_games=source["evaluation"]["games"])
    for ref in ("rest", "usage"):
        report[ref] = summary(rows, ref, True)
        report[ref]["annual"] = {year: summary([r for r in rows if r["date"].startswith(str(year))],
                                               ref, False) for year in (2024, 2025, 2026)}
    (OUT / "summary.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(baseball.CREDIT)
    print("H08 rest, late minus early", report["rest"]["difference"])


if __name__ == "__main__":
    main()
