"""H18. Integrate uncertainty in batting order through PA stopping probabilities."""

import json
from pathlib import Path

import duckdb
import joblib
import numpy as np
from threadpoolctl import threadpool_limits

from . import fetch, learning, study
from .studydata import OUT as H17, save

OUT = Path("data/lineup_study")
SLOTS = np.arange(1, 10)
PROTOCOL = Path("research/protocol-v19.md")


def checksum(path, expected):
    if fetch.checksum(path) != expected:
        raise ValueError(f"Changed source {path}")


def inputs():
    """Use H17's feature matrix only after the independent PA and key audit."""
    ref = json.loads(study.RUN.read_bytes())
    checksum(H17 / "history.parquet", ref["audit"]["panels"]["history.parquet"])
    checksum(
        H17 / "quotes.jsonl",
        json.loads(study.RUN.with_name("tbquotes.json").read_bytes())["quotes_sha256"],
    )
    with np.load(H17 / "baseball.npz") as f:
        data = dict(f)
    with duckdb.connect() as db:
        d = db.sql("""
            SELECT game_id, player_id, lineup_slot, plate_appearances, total_bases,
                   game_date - DATE '0001-01-01' + 1 AS ordinal
            FROM 'data/study/history.parquet'
            WHERE year(game_date)>=2019 AND lineup_starter AND plate_appearances>0
            ORDER BY game_date,game_id,team,player_id
        """).fetchnumpy()
    for key, field in (
        ("gid", "game_id"),
        ("player", "player_id"),
        ("pa", "plate_appearances"),
        ("day", "ordinal"),
    ):
        np.testing.assert_array_equal(data[key], d[field])
    np.testing.assert_array_equal(
        learning.targets(data["seq"]), np.minimum(2, d["total_bases"])
    )
    if not np.isin(d["lineup_slot"], SLOTS).all():
        raise ValueError("Unusable batting order")
    return data, d["lineup_slot"].astype(int)


def more_design(x, j, state, hit, slot):
    return np.column_stack(
        (learning.design(x, j, state, hit), np.broadcast_to(slot, len(x)))
    ).astype(np.float32)


def fit(x, seq, slots):
    prior = learning.learner(True).fit(x, slots)
    linear = learning.learner(False).fit(x, slots)
    for model in (prior, linear):
        np.testing.assert_array_equal(model.classes_, SLOTS)
    i, j, s, h = learning.transitions(seq)
    keep = (s + h < 2) & (j < 5)
    i, j, s, h = (a[keep] for a in (i, j, s, h))
    z = more_design(x[i], j, s, h, slots[i])
    hazard = learning.learner(True).fit(z, seq[i, j + 1] >= 0)
    return prior, linear, hazard


def hazards(hazard, x, j, s, h):
    z = more_design(x, j, s, h, 0)
    values = np.empty((len(x), len(SLOTS)))
    for k, slot in enumerate(SLOTS):
        z[:, -1] = slot
        values[:, k] = hazard.predict_proba(z)[:, 1]
    return values


def scenarios(hit, hazard, x):
    """Hold the same slot for the whole game. Share the increment kernel across all nine paths."""
    out = np.zeros((len(x), len(SLOTS), 3))
    alive = np.zeros((len(x), len(SLOTS), 2))
    alive[:, :, 0] = 1
    for j in range(6):
        nxt = np.zeros_like(alive)
        for s in range(1 if j == 0 else 2):
            p = hit.predict_proba(learning.design(x, j, s))
            mass = alive[:, :, s]
            out[:, :, 2] += mass * p[:, 2 - s :].sum(axis=1, keepdims=True)
            for h in range(2 - s):
                step = mass * p[:, h, None]
                q = hazards(hazard, x, j, s, h) if j < 5 else 0.0
                nxt[:, :, s + h] += step * q
                out[:, :, s + h] += step * (1 - q)
        alive = nxt
    np.testing.assert_allclose(out.sum(axis=2), 1, atol=1e-8)
    if (out < 0).any():
        raise ValueError("Negative terminal mass")
    return out


def forecast(base, models, x):
    prior, linear, hazard = models
    weights = prior.predict_proba(x)
    paths = scenarios(base.hit, hazard, x)
    return dict(
        slot=weights,
        linear=linear.predict_proba(x),
        paths=paths,
        mixture=np.einsum("ns,nsk->nk", weights, paths),
        control=base.predict(x),
    )


def mechanism(base, hazard, x, weights, seq, slots):
    """Conditional log scores along observed prefixes. Survival updates the slot posterior."""
    posterior = weights.copy()
    i, j, s, h = learning.transitions(seq)
    records = []
    for step in range(5):
        use = (j == step) & (s + h < 2)
        ids, state, hit = i[use], s[use], h[use]
        actual = seq[ids, step + 1] >= 0
        baseline = base.more.predict_proba(learning.design(x[ids], step, state, hit))[
            :, 1
        ]
        q = hazards(hazard, x[ids], step, state, hit)
        conditional = posterior[ids] * q
        mix = conditional.sum(axis=1)
        oracle = q[np.arange(len(ids)), slots[ids] - 1]
        records.append(np.column_stack((ids, j[use], actual, baseline, mix, oracle)))
        # The conditional increment model is slot invariant. Only the probability
        # of reaching the next opportunity changes the weights of surviving paths.
        posterior[ids] = conditional / mix[:, None]
    return np.vstack(records)


def train():
    OUT.mkdir(parents=True, exist_ok=True)
    data, slots = inputs()
    rows = [
        json.loads(line) for line in (H17 / "quotes.jsonl").read_text().splitlines()
    ]
    with np.load(H17 / "quote_features.npz") as q:
        np.testing.assert_array_equal(q["ids"], [r["id"] for r in rows])
        quotes = q["x"]
    files = [
        H17 / name
        for name in (
            "baseball.npz",
            "quote_features.npz",
            "quotes.jsonl",
            "history.parquet",
            "pred-2024.npz",
            "pred-2025.npz",
            "model-2026.joblib",
        )
    ]
    pins = {
        str(p): fetch.checksum(p)
        for p in [
            *files,
            PROTOCOL,
            Path("uv.lock"),
            Path(__file__).relative_to(Path.cwd()),
        ]
    }
    outputs = {}
    with threadpool_limits(limits=1):
        for year in (2024, 2025, 2026):
            past, test = data["year"] < year, data["year"] == year
            x, seq = data["x"][past], data["seq"][past]
            print(f"Training {year} from {len(x)} prior starts", flush=True)
            models = fit(x, seq, slots[past])
            if year == 2026:
                fitted, _ = joblib.load(H17 / "model-2026.joblib")
                pred = forecast(fitted["boost_pa"], models, quotes)
                pred["ids"] = np.array([r["id"] for r in rows])
            else:
                base = learning.Sequence(True).fit(x, seq)
                features = data["x"][test]
                pred = forecast(base, models, features)
                with np.load(H17 / f"pred-{year}.npz") as prior:
                    for name in ("day", "gid", "player", "x"):
                        np.testing.assert_array_equal(prior[name], data[name][test])
                    np.testing.assert_allclose(
                        pred["control"], prior["boost_pa"], rtol=0, atol=1e-10
                    )
                pred["steps"] = mechanism(
                    base,
                    models[2],
                    features,
                    pred["slot"],
                    data["seq"][test],
                    slots[test],
                )
                pred["actual_slot"] = slots[test]
            path = OUT / f"forecast-{year}.npz"
            np.savez(path, **pred)
            outputs[str(path)] = fetch.checksum(path)
            print(f"Froze {year} forecasts", flush=True)
    save(OUT / "manifest.json", dict(inputs=pins, outputs=outputs))
