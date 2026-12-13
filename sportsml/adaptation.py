"""A01. Replay three fixed schedules for blending prior team strength into consensus."""
import csv
import json
import math
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from .baseball import CREDIT
from .fetch import checksum
from .history import evaluate, load, logit

OUT = Path("data/adaptation")
METHODS = ["p_60", "frozen", "expanding", "recency"]


def estimate(training, decay):
    sample = []
    later = 0
    previous = None
    for i, r in enumerate(reversed(training)):
        if r["date"] != previous:
            later, previous = i, r["date"]
        w = 2 ** (-later / 2430) if decay else 1.0
        m = logit(r["p_60"])
        sample.append((m, logit(r["elo"]) - m, r["y"], w))
    beta = 0.0
    for _ in range(30):
        derivative, curvature = 100 * beta, 100.0
        for m, d, y, w in sample:
            p = 1 / (1 + math.exp(-m - beta * d))
            derivative += w * d * (p - y)
            curvature += w * d * d * p * (1 - p)
        update = min(1.0, max(0.0, beta - derivative / curvature))
        if abs(update - beta) < 1e-10:
            weights = [entry[-1] for entry in sample]
            return dict(beta=update, games=len(sample), through=training[-1]["date"],
                        weight_ess=sum(weights)**2 / sum(w*w for w in weights))
        beta = update
    raise ValueError("Non-convergent blend")


def replay(rows):
    rows = sorted(rows, key=lambda r: (r["date"], r["source_id"]))
    by_month = defaultdict(list)
    for r in rows:
        if 2021 <= r["year"] <= 2023:
            by_month[r["date"][:7]].append(r)
    forecasts, origins = [], {}
    frozen = estimate([r for r in rows if r["year"] < 2021], False)
    for month, games in by_month.items():
        cutoff = (date.fromisoformat(month + "-01") - timedelta(days=2)).isoformat()
        train = [r for r in rows if r["date"] <= cutoff]
        fits = dict(frozen=frozen, expanding=estimate(train, False), recency=estimate(train, True))
        origins[month] = fits
        for r in games:
            out = {k: r[k] for k in ("source_id", "date", "p_60", "age_minutes_60", "elo", "y")}
            market = logit(out["p_60"])
            gap = logit(out["elo"]) - market
            for name, model in fits.items():
                out[name] = 1 / (1 + math.exp(-market - model["beta"] * gap))
            forecasts.append(out)
    return forecasts, origins


def main():
    history, _, _ = load()
    rows, origins = replay(history)
    source = Path("data/history/h02.csv")
    with source.open() as f:
        expected = [(int(r["source_id"]), float(r["p_60"]), int(r["y"])) for r in csv.DictReader(f)]
    if expected != [(r["source_id"], r["p_60"], r["y"]) for r in rows]:
        raise ValueError("Forecast population differs from H02")
    groups = defaultdict(list)
    for r in rows:
        groups[r["date"][:4]].append(r)
        groups["stale" if r["age_minutes_60"] > 60 else "recent"].append(r)
        p = r["p_60"]
        groups["strong" if max(p, 1-p) >= .60 else "competitive"].append(r)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "forecasts.csv"
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    total = evaluate(rows, METHODS, "p_60")
    splits = {k: evaluate(v, METHODS, "p_60", intervals=False) for k, v in groups.items()}
    delta = total["metrics"]["recency"]["delta_log_loss"]
    advance = (delta["mean"] <= -.0002 and delta["week_ci95"][1] < 0 and all(
        splits[str(year)]["metrics"]["recency"]["log_loss"] <
        splits[str(year)]["metrics"]["p_60"]["log_loss"] for year in (2021, 2022, 2023)))
    report = dict(credit=CREDIT, overall=total, origins=origins, splits=splits,
                  trial_warranted=advance, sha256={str(p): checksum(p) for p in
                  (source, path, Path("research/protocol-v13.md"))})
    (OUT / "report.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    print("A01 recency minus market", delta, "fresh trial warranted", advance)


if __name__ == "__main__":
    main()
