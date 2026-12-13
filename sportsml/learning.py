"""H17 distributional models and rolling, forward-only stacking."""

from inspect import signature

import joblib
import numpy as np
from scipy.optimize import minimize
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from .form import GROUPS, IDX, groups_without
from .studydata import OUT, save


def learner(tree):
    if tree:
        return HistGradientBoostingClassifier(
            max_iter=55,
            learning_rate=0.08,
            max_leaf_nodes=9,
            min_samples_leaf=180,
            l2_regularization=15,
            early_stopping=False,
            random_state=1701,
        )
    penalty = (
        {"alpha": 40}
        if "alpha" in signature(LogisticRegression).parameters
        else {"C": 0.025}
    )
    return make_pipeline(
        StandardScaler(), LogisticRegression(**penalty, max_iter=180, tol=0.00001)
    )


def targets(seq):
    return np.minimum(np.maximum(seq, 0).sum(axis=1), 2)


def transitions(seq):
    # Sixth is the aggregate of all remaining opportunities. First success absorbs.
    before = np.maximum(seq, 0).cumsum(axis=1) - np.maximum(seq, 0)
    i, j = np.nonzero((seq >= 0) & (before < 2))
    return i, j, before[i, j], seq[i, j]


def design(x, j, state, increment=None):
    n = len(x)
    cols = [
        x,
        np.eye(6, dtype=np.float32)[np.broadcast_to(j, n)],
        np.broadcast_to(state, n),
    ]
    if increment is not None:
        cols.extend(
            [
                np.broadcast_to(increment, n),
                (np.broadcast_to(j, n) == 3) * x[:, IDX["recent_slot"]],
            ]
        )
    return np.column_stack(cols).astype(np.float32, copy=False)


class Sequence:
    """Learn the two transitions conditional on still being below 2 total bases."""

    def __init__(self, tree):
        self.hit = learner(tree)
        self.more = learner(tree)

    def fit(self, x, seq):
        i, j, s, h = transitions(seq)
        self.hit.fit(design(x[i], j, s), h)
        keep = (s + h < 2) & (j < 5)
        i, j, s, h = (a[keep] for a in (i, j, s, h))
        self.more.fit(design(x[i], j, s, h), seq[i, j + 1] >= 0)
        return self

    def components(self, x, seq):
        i, j, s, h = transitions(seq)
        p = self.hit.predict_proba(design(x[i], j, s))
        loss = -np.log(p[np.arange(len(p)), h].clip(1e-12))
        keep = (s + h < 2) & (j < 5)
        i, j, s, h = (a[keep] for a in (i, j, s, h))
        y = seq[i, j + 1] >= 0
        q = self.more.predict_proba(design(x[i], j, s, h))[:, 1]
        return dict(
            increments=len(loss),
            increment_log_loss=float(loss.mean()),
            decisions=len(q),
            continue_log_loss=float(
                (-np.log(np.where(y, q, 1 - q).clip(1e-12))).mean()
            ),
        )

    def predict(self, x):
        out = np.zeros((len(x), 3))
        alive = np.zeros((len(x), 2))
        alive[:, 0] = 1
        for j in range(6):
            nxt = np.zeros_like(alive)
            for s in range(1 if j == 0 else 2):
                mass = self.hit.predict_proba(design(x, j, s)) * alive[:, s, None]
                out[:, 2] += mass[:, 2 - s :].sum(axis=1)
                for h in range(2 - s):
                    p = (
                        self.more.predict_proba(design(x, j, s, h))[:, 1]
                        if j < 5
                        else 0.0
                    )
                    nxt[:, s + h] += mass[:, h] * p
                    out[:, s + h] += mass[:, h] * (1 - p)
            alive = nxt
        if not np.allclose(out.sum(axis=1), 1, atol=1e-8) or np.any(out < 0):
            raise ValueError("Lost probability mass")
        return out


CANDIDATES = ("ridge", "boost", "linear_pa", "boost_pa", "independent", "pooled")


def independent(x, freq):
    # Exchangeable PA benchmark with the training-fold opportunity distribution.
    single, extra = x[:, IDX["single"]].astype(float), x[:, IDX["extra"]].astype(float)
    none = 1 - single - extra
    p0 = sum(w * none**j for j, w in enumerate(freq))
    p1 = sum(w * j * single * none ** (j - 1) for j, w in enumerate(freq) if j)
    return np.column_stack([p0, p1, 1 - p0 - p1])


def binary(p, reference):
    one = reference[:, 1] / reference[:, :2].sum(axis=1).clip(1e-12)
    return np.column_stack([(1 - p) * (1 - one), (1 - p) * one, p])


def fit(x, seq, pa, ablate=False):
    y = targets(seq)
    freq = np.bincount(pa)
    models = {"constant": np.bincount(y) / len(y), "freq": freq / freq.sum()}
    for name in ("ridge", "boost"):
        models[name] = learner(name == "boost").fit(x, y == 2)
    if ablate:
        for group in GROUPS:
            models["omit_" + group] = learner(False).fit(
                x[:, groups_without(group)], y == 2
            )
    for name in ("linear_pa", "boost_pa"):
        models[name] = Sequence(name == "boost_pa").fit(x, seq)
    return models


def forecast(models, x):
    p = independent(x, models["freq"])
    result = {
        "constant": np.tile(models["constant"], (len(x), 1)),
        "pooled": binary(x[:, IDX["rate"]], p),
        "independent": p,
    }
    for k, m in models.items():
        if k in ("freq", "constant"):
            continue
        if k.endswith("_pa"):
            result[k] = m.predict(x)
        else:
            data = x[:, groups_without(k[5:])] if k.startswith("omit_") else x
            result[k] = binary(m.predict_proba(data)[:, 1], p)
    return result


def learn_weights(pred, y, names):
    p = np.column_stack([pred[k][:, 2] for k in names])
    likelihood = np.where((y == 2)[:, None], p, 1 - p)
    start = np.ones(len(names)) / len(names)
    opt = minimize(
        lambda w: -np.log((likelihood @ w).clip(1e-12)).sum(),
        start,
        method="SLSQP",
        bounds=[(0.0, 1.0)] * len(names),
        constraints={"type": "eq", "fun": lambda w: w.sum() - 1},
        tol=1e-8,
    )
    if not opt.success:
        raise ValueError(opt.message)
    return dict(zip(names, (opt.x / opt.x.sum()).tolist()))


def blend(pred, weights):
    for name, parts in weights.items():
        pred[name] = sum(pred[k] * v for k, v in parts.items())
    return pred


def train():
    with np.load(OUT / "baseball.npz") as d, threadpool_limits(limits=1):
        x, seq, year = d["x"], d["seq"], d["year"]
        dev, dev_y = [], []
        details = {}
        weights = None
        for test in range(2021, 2028):
            train, valid = year < test, year == test
            print(f"Fitting {test} on {train.sum()} starts", flush=True)
            m = fit(x[train], seq[train], d["pa"][train], ablate=test in (2024, 2025))
            if test > 2023 and weights is None:
                raise ValueError("Development forecasts required before evaluation")
            if test in (2026, 2027):
                joblib.dump((m, weights), OUT / f"model-{test}.joblib", compress=2)
                continue
            f = forecast(m, x[valid])
            y = targets(seq[valid])
            details[str(test)] = {
                k: m[k].components(x[valid], seq[valid])
                for k in ("linear_pa", "boost_pa")
            }
            if test <= 2023:
                dev.append(f)
                dev_y.append(y)
                if test == 2023:
                    past = {k: np.concatenate([r[k] for r in dev]) for k in CANDIDATES}
                    weights = {
                        k: learn_weights(past, np.concatenate(dev_y), names)
                        for k, names in [
                            ("stack", CANDIDATES),
                            ("direct", ("ridge", "boost")),
                        ]
                    }
                    save(OUT / "weights.json", weights)
                    print(weights, flush=True)
            else:
                blend(f, weights)
            np.savez(
                OUT / f"pred-{test}.npz",
                day=d["day"][valid],
                x=x[valid],
                gid=d["gid"][valid],
                player=d["player"][valid],
                y=y,
                **f,
            )
            save(OUT / "components.json", details)
    print("Training complete", flush=True)
