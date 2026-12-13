"""H19. Factor total bases into getting a hit and converting a hit into 2+ bases."""

import json
from pathlib import Path

import numpy as np
from scipy.special import expit, logit
from threadpoolctl import threadpool_limits

from . import fetch, learning, opportunity, scoring, tbmarket
from .studydata import OUT as H17
from .studydata import save

OUT = Path("data/hit_study")
PROTOCOL = Path("research/protocol-v21.md")


def mass(h, d):
    """Normalize by construction. The second stage only splits positive outcomes."""
    p = np.column_stack((1 - h, h * (1 - d), h * d))
    if not np.isfinite(p).all() or (p < 0).any() or not np.allclose(p.sum(axis=1), 1):
        raise ValueError("Bad hurdle distribution")
    return p


def stages(x, y, test, tree):
    hit = y > 0
    reach = learning.learner(tree).fit(x, hit)
    convert = learning.learner(tree).fit(x[hit], y[hit] == 2)
    return np.column_stack(
        [m.predict_proba(test)[:, 1] for m in (reach, convert)]
    ).astype(float)


def calibrate(pred, y):
    """MAP on earlier out-of-season forecasts. Shrink toward zero intercept, unit slope."""
    maps = []
    for k, mask in enumerate((y >= 0, y > 0)):
        z = logit(pred[mask, k])
        a, b = tbmarket.residual(np.column_stack((np.ones(len(z)), z)), y[mask] > k, z)
        maps.append([a, 1 + b])
    return np.asarray(maps)


def apply_maps(pred, maps):
    return expit(maps[:, 0] + logit(pred) * maps[:, 1])


def train():
    OUT.mkdir(exist_ok=True, parents=True)
    data, _ = opportunity.inputs()
    y = learning.targets(data["seq"])
    # A prior H18 run binds both design matrices to the same H17 vintage.
    pins = json.loads((opportunity.OUT / "manifest.json").read_bytes())["inputs"]
    sources = [
        H17 / name
        for name in (
            "baseball.npz",
            "quote_features.npz",
            "quotes.jsonl",
            "history.parquet",
            "pred-2024.npz",
            "pred-2025.npz",
        )
    ]
    for path in sources:
        opportunity.checksum(path, pins[str(path)])
    rows = [
        json.loads(line) for line in (H17 / "quotes.jsonl").read_text().splitlines()
    ]
    with np.load(H17 / "quote_features.npz") as q:
        np.testing.assert_array_equal(q["ids"], [r["id"] for r in rows])
        quotes = q["x"]
    manifest = {
        "inputs": {
            str(p): fetch.checksum(p)
            for p in [
                *sources,
                PROTOCOL,
                Path("uv.lock"),
                Path("sportsml/hit_model.py"),
                Path("sportsml/learning.py"),
                Path("sportsml/tbmarket.py"),
            ]
        },
        "outputs": {},
        "starts": {},
    }
    dev, targets = [], []
    with threadpool_limits(limits=1):
        for year in range(2021, 2027):
            past, valid = data["year"] < year, data["year"] == year
            train_x, train_y = data["x"][past], y[past]
            test_x = quotes if year == 2026 else data["x"][valid]
            manifest["starts"][str(year)] = [len(train_y), int((train_y > 0).sum())]
            print(f"Forecasting {year} from {len(train_y)} prior starts", flush=True)
            linear, tree = (
                stages(train_x, train_y, test_x, kind) for kind in (False, True)
            )
            blend = (linear + tree) / 2
            if year <= 2023:
                dev.append(blend)
                targets.append(y[valid])
                if year == 2023:
                    maps = calibrate(np.concatenate(dev), np.concatenate(targets))
                    manifest["maps"] = maps.tolist()
                continue
            calibrated = apply_maps(blend, maps)
            path = OUT / f"forecast-{year}.npz"
            if year == 2026:
                np.savez(
                    path, ids=np.array([r["id"] for r in rows]), calibrated=calibrated
                )
            else:
                with np.load(H17 / f"pred-{year}.npz") as prev:
                    for key in ("day", "gid", "player", "x"):
                        np.testing.assert_array_equal(data[key][valid], prev[key])
                    np.testing.assert_array_equal(y[valid], prev["y"])
                np.savez(
                    path, linear=linear, tree=tree, blend=blend, calibrated=calibrated
                )
            manifest["outputs"][str(path)] = fetch.checksum(path)
    save(OUT / "manifest.json", manifest)


def evaluate(data):
    y, days = data["y"], data["day"]
    positive = y > 0
    joint, components = {}, {}
    for key in ("linear", "tree", "blend", "calibrated"):
        h, d = data[key].T
        joint[key] = mass(h, d)
        components[key] = {
            "hit": scoring.scores(positive, h),
            "conversion": scoring.scores(y[positive] == 2, d[positive]),
        }
    for key in ("ridge", "direct", "boost_pa", "stack"):
        joint[key] = data[key]
    losses = {k: scoring.loss(y == 2, p[:, 2]) for k, p in joint.items()}
    return {
        "games": len(np.unique(data["gid"])),
        "components": components,
        "joint": {k: scoring.distribution(y, p) for k, p in joint.items()},
        "versus": {
            k: scoring.paired(days, losses["calibrated"] - loss)
            for k, loss in losses.items()
            if k != "calibrated"
        },
    }


def validation():
    manifest = json.loads((OUT / "manifest.json").read_bytes())
    for group in ("inputs", "outputs"):
        for name, sha in manifest[group].items():
            opportunity.checksum(Path(name), sha)
    combined = []
    report = {"starts": manifest["starts"], "maps": manifest["maps"]}
    for year in (2024, 2025):
        with (
            np.load(OUT / f"forecast-{year}.npz") as f,
            np.load(H17 / f"pred-{year}.npz") as ref,
        ):
            d = dict(f)
            d.update(
                {
                    k: ref[k]
                    for k in ("day", "gid", "y", "ridge", "direct", "boost_pa", "stack")
                }
            )
        combined.append(d)
        report[str(year)] = evaluate(d)
    report["pooled"] = evaluate(
        {k: np.concatenate([d[k] for d in combined]) for k in combined[0]}
    )
    return report
