"""Offline CORP decomposition, forward calibration and H02 margin sensitivity."""

from bisect import bisect_left
from collections import Counter
import json
from math import fsum, isclose
from pathlib import Path
from statistics import fmean

from . import history
from .fetch import checksum
from .contracts import american_to_decimal, devig


def pav(rows, name):
    """Monotone least squares blocks (low price, high price, home wins, games)."""
    games = Counter(r[name] for r in rows)
    wins = Counter(r[name] for r in rows if r["y"])
    blocks = []
    for high, n in sorted(games.items()):
        low, w = high, wins[high]
        while blocks and blocks[-1][2] * n >= w * blocks[-1][3]:
            low, _, prev_w, prev_n = blocks.pop()
            w += prev_w
            n += prev_n
        blocks.append((low, high, w, n))
    return blocks


def calibrate(blocks, p):
    i = bisect_left(blocks, p, key=lambda b: b[1])
    if i == len(blocks):
        return blocks[-1][2] / blocks[-1][3]
    lo, _, w, n = blocks[i]
    if i == 0 or lo <= p:
        return w / n
    _, hi, pw, pn = blocks[i - 1]
    return pw / pn + (p - hi) / (lo - hi) * (w / n - pw / pn)


def errors(rows, name):
    return [(r[name] - r["y"]) ** 2 for r in rows]


def corp(rows, name):
    blocks = pav(rows, name)
    home = fmean(r["y"] for r in rows)
    uncertainty = home * (1 - home)
    fitted = fsum(w * (n - w) / n for _, _, w, n in blocks) / len(rows)
    brier = fmean(errors(rows, name))
    return dict(brier=brier, blocks=len(blocks), uncertainty=uncertainty,
                miscalibration=brier - fitted, discrimination=uncertainty - fitted,
                hindsight_brier=fitted)


def main():
    source = json.loads(Path("research/runs/history.json").read_text())
    for filename, digest in source["sha256"].items():
        if checksum(Path(filename)) != digest:
            raise ValueError(f"Changed H02 input: {filename}")
    rows, _, _ = history.load()
    test, summary = history.h02(rows)
    names = [*summary["metrics"], "prior_pav", "additive", "power"]
    annual = {}
    for year in sorted(summary["annual"]):
        prior = [r for r in rows if 2018 <= r["year"] < year]
        blocks = pav(prior, "p_60")
        games = [r for r in test if r["year"] == year]
        for r in games:
            r["prior_pav"] = calibrate(blocks, r["p_60"])
            odds = [american_to_decimal(r[f"{team}_60"]) for team in ("home", "away")]
            for method in ("additive", "power"):
                r[method] = devig(odds, method=method)[0]
        annual[year] = dict(train=len(prior), games=len(games), train_blocks=len(blocks),
                            brier={name: fmean(errors(games, name)) for name in names})
    metrics = {name: corp(test, name) for name in names}
    for name, old in source["h02"]["metrics"].items():
        if not isclose(metrics[name]["brier"], old["brier"], rel_tol=1e-12):
            raise ValueError(f"Changed H02 score: {name}")
    baseline = errors(test, "p_60")
    for name in names[1:]:
        delta = [a - b for a, b in zip(errors(test, name), baseline, strict=True)]
        metrics[name]["delta_vs_p_60"] = history.paired(test, delta)
    report = history.counts(test) | dict(metrics=metrics, annual=annual, credit=source["credit"],
                                         source=source["source"], sha256=source["sha256"])
    out = Path("data/diagnostic/report.json")
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(out, "prior PAV minus raw Brier", metrics["prior_pav"]["delta_vs_p_60"])


if __name__ == "__main__":
    main()
