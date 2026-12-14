"""Optional H20 historical replay. No data collection or live orders."""

import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from . import fetch, lineup_study, scoring, study, tbmarket, turns
from .turns import H17, H18, OUT, PROTOCOL, RUN, checksum, save


def score(y, p):
    report = scoring.scores(y, p)
    report.pop("reliability", None)
    return report


def compare(day, y, p):
    return {
        "scores": {k: score(y, v) for k, v in p.items()},
        "vs": {
            k: lineup_study.contrast(day, y, p["state"], v)
            for k, v in p.items()
            if k != "state"
        },
    }


def baseball(d):
    methods = ("h18", "corrected", "split", "state")
    pregame = compare(d["day"], d["y"], {k: d[k][:, 2] for k in methods})

    def mechanism(use):
        y = d["pa_y"][use]
        reached = d["pa_reached"][use]
        return {
            "continuation": {
                k: score(y, d["pa_" + k][use]) for k in (*methods, "hindsight")
            },
            "return_of_slot": score(reached, d["pa_reach"][use]),
            "retention": score(y[reached], d["pa_keep"][use][reached]),
        }

    home = d["pa_home"]
    return {
        "pregame": pregame,
        "actual_slot_after_four": {
            "overall": mechanism(slice(None)),
            "home": mechanism(home),
            "away": mechanism(~home),
        },
    }


def historical():
    parts = []
    result = {}
    for year in (2024, 2025):
        with (
            np.load(OUT / f"pred-{year}.npz") as f,
            np.load(H17 / f"pred-{year}.npz") as ref,
        ):
            d = dict(f, day=ref["day"], y=ref["y"] == 2)
        with np.load(H18 / f"forecast-{year}.npz") as old:
            np.testing.assert_allclose(d["h18"], old["mixture"], atol=1e-10, rtol=0)
        result[str(year)] = baseball(d)
        parts.append(d)
    result["pooled"] = baseball(
        {k: np.concatenate([v[k] for v in parts]) for k in parts[0]}
    )
    return result


def market(write):
    """Reprice H20 baseball on exactly H18's decision panel, then unblind evaluation grades."""
    ref = json.loads(study.RUN.read_bytes())
    h18 = json.loads(lineup_study.RUN.read_bytes())
    path = H17 / "frozen.jsonl"
    checksum(path, ref["pricing"]["frozen_sha256"])
    frozen = [json.loads(line) for line in path.read_text().splitlines()]
    prior = H18 / "revised.jsonl"
    checksum(prior, h18["market"]["artifacts"]["revised"])
    old = [json.loads(line) for line in prior.read_text().splitlines()]
    with np.load(OUT / "pred-2026.npz") as p, np.load(H18 / "forecast-2026.npz") as f:
        np.testing.assert_array_equal(f["ids"], [r["id"] for r in frozen])
        np.testing.assert_allclose(p["h18"], f["mixture"], atol=1e-10, rtol=0)
        shift = ref["weights"]["stack"]["boost_pa"] * (p["state"] - f["control"])
    rows = []
    for r, change in zip(frozen, shift, strict=True):
        if r["source"] != "smart" or r["day"] == "2026-04-30":
            continue
        dist = np.array(r["distribution"]) + change
        if (dist < 0).any() or not np.isclose(dist.sum(), 1):
            raise ValueError("Invalid distribution")
        rows.append(dict(r, distribution=dist.tolist(), baseball=float(dist[2])))
    train = [r for r in rows if r["day"] < "2026-04-30"]
    labels, _ = lineup_study.grades({r["id"] for r in train}, ref)
    model = tbmarket.fit([dict(r, **labels[r["id"]]) for r in train])
    board = [
        dict(r, **tbmarket.decide(r, model)) for r in rows if r["day"] >= "2026-05-01"
    ]
    if [r["id"] for r in board] != [r["id"] for r in old]:
        raise ValueError("Unexpected evaluation panel")
    for r, b in zip(board, old, strict=True):
        if r["forecasts"]["market"] != b["forecasts"]["market"]:
            raise ValueError("Different market control")
    path = OUT / "decisions.jsonl"
    if write:
        tbmarket.write_rows(path, board)
    elif board != [json.loads(line) for line in path.read_text().splitlines()]:
        raise ValueError("H20 decisions changed")
    labels, _ = lineup_study.grades({r["id"] for r in board}, ref)
    graded = [dict(r, **labels[r["id"]]) for r in board]
    keep = np.array([r["status"] == "graded" for r in graded])
    y = np.array([r["bases"] >= 2 for r in graded if r["status"] == "graded"])
    days = [
        date.fromisoformat(r["day"]).toordinal()
        for r in graded
        if r["status"] == "graded"
    ]
    p = {
        k: np.array([r["forecasts"][key] for r in group])[keep]
        for k, group, key in [
            ("state", board, "full"),
            ("h18", old, "full"),
            ("market", board, "market"),
            ("raw", board, "raw"),
        ]
    }
    return dict(
        candidates=len(board),
        decisions=fetch.checksum(path),
        economics=tbmarket.economics(graded),
        **compare(days, y, p),
    )


def evaluate(write=False):
    manifest = json.loads((OUT / "manifest.json").read_bytes())
    checksum(PROTOCOL, manifest["protocol"])
    if turns.sources() != manifest["pins"]:
        raise ValueError("Inputs changed")
    for path, sha in manifest["files"].items():
        checksum(Path(path), sha)
    data = historical()
    prices = market(write)
    tests = {"price_" + k: prices["vs"][k] for k in ("h18", "market")}
    for key in ("h18", "corrected"):
        tests["pregame_" + key] = data["pooled"]["pregame"]["vs"][key]
    return study.rounded(
        {
            "study": "H20",
            "protocol": manifest["protocol"],
            "inputs": fetch.checksum(OUT / "manifest.json"),
            "cohorts": manifest["cohorts"],
            "baseball": data,
            "prices": prices,
            "holm": scoring.holm(tests),
        }
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "evaluate", "verify"))
    cmd = parser.parse_args().command
    with threadpool_limits(limits=1):
        if cmd == "run":
            turns.anchors()
            turns.fit()
        report = evaluate(cmd != "verify")
        if cmd == "verify":
            if report != json.loads(RUN.read_bytes()):
                raise ValueError("Changed H20 report")
        else:
            save(OUT / "report.json", report)
    print(
        json.dumps(
            {
                "holm": report["holm"],
                "pregame": report["baseball"]["pooled"]["pregame"],
                "prices": report["prices"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
