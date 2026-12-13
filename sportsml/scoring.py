"""Shared proper scores, calibration and paired calendar-block comparisons."""

from datetime import date

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, logit
from sklearn.metrics import roc_auc_score

from .form import IDX
from .studydata import OUT

EPS = 1e-9


def loss(y, p):
    q = np.asarray(p).clip(EPS, 1 - EPS)
    return -np.where(y, np.log(q), np.log1p(-q))


def scores(y, p):
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    if not len(y):
        return {"n": 0}
    if not np.isfinite(p).all() or (p < 0).any() or (p > 1).any():
        raise ValueError("invalid probability")
    answer = dict(
        n=len(y),
        actual=float(y.mean()),
        predicted=float(p.mean()),
        log_loss=float(loss(y, p).mean()),
        brier=float(((p - y) ** 2).mean()),
    )
    if 0 < y.mean() < 1:
        answer["auc"] = float(roc_auc_score(y, p))
    if len(y) >= 50 and np.std(p) > 1e-7 and 0 < y.mean() < 1:
        # Diagnostics only. This map is never applied to predictions.
        x = np.column_stack((np.ones(len(p)), logit(p.clip(EPS, 1 - EPS))))

        def obj(w):
            z = x @ w
            return (np.logaddexp(0, z) - y * z).mean(), x.T @ (expit(z) - y) / len(y)

        fit = minimize(obj, [0.0, 1.0], jac=True, tol=1e-9)
        if np.isfinite(fit.fun) and np.linalg.norm(fit.jac) < 1e-6:
            answer["calibration"] = dict(
                intercept=float(fit.x[0]), slope=float(fit.x[1])
            )
    groups = np.clip((p * 10).astype(int), 0, 9)
    answer["reliability"] = [
        dict(
            bin=int(k),
            n=int((groups == k).sum()),
            forecast=float(p[groups == k].mean()),
            observed=float(y[groups == k].mean()),
        )
        for k in np.unique(groups)
    ]
    return answer


def paired(days, delta):
    """Ratio-of-sums bootstrap, preserving all rows from a game/date."""
    if not len(delta):
        return {"n": 0}
    delta = np.asarray(delta, dtype=float)
    days = np.asarray(days, dtype=int)
    years = np.array([date.fromordinal(int(d)).year for d in days])
    mean = float(delta.mean())
    result = dict(n=len(days), mean=mean, dates=len(np.unique(days)))
    for width in (7, 14):
        rng = np.random.default_rng(1700 + width)
        numer = np.zeros(4000)
        denom = np.zeros(4000)
        blocks = 0
        for yr in np.unique(years):
            mask = years == yr
            ix = (days[mask] - date(int(yr), 1, 1).toordinal()) // width
            sums = np.bincount(ix, weights=delta[mask])
            counts = np.bincount(ix)
            use = np.flatnonzero(counts)
            draws = rng.choice(use, size=(4000, len(use)))
            numer += sums[draws].sum(axis=1)
            denom += counts[draws].sum(axis=1)
            blocks += len(use)
        entry = {"blocks": blocks}
        if blocks >= 10:
            boot = numer / denom
            entry["ci95"] = np.quantile(boot, [0.025, 0.975]).tolist()
            entry["p"] = float(
                (1 + np.count_nonzero(abs(boot - mean) >= abs(mean))) / 4001
            )
        result[str(width)] = entry
    return result


def holm(diffs):
    p = sorted((v.get("7", {}).get("p", 1.0), name) for name, v in diffs.items())
    out = {}
    best = 0.0
    for i, (value, name) in enumerate(p):
        best = max(best, min(1.0, value * (len(p) - i)))
        out[name] = best
    return out


def distribution(y, p):
    result = scores(y == 2, p[:, 2])
    result["rps"] = float(
        (((p[:, 0] - (y == 0)) ** 2) + ((p[:, 2] - (y == 2)) ** 2)).mean()
    )
    result["categorical_log_loss"] = float(
        -np.log(p[np.arange(len(y)), y].clip(EPS)).mean()
    )
    return result


def evaluation(d, details=False):
    y, day, x = d["y"], d["day"], d["x"]
    skip = {"day", "x", "y", "player", "gid"}
    forecasts = {k: d[k] for k in d if k not in skip}
    report = dict(
        games=len(np.unique(d["gid"])),
        dates=len(np.unique(day)),
        players=len(np.unique(d["player"])),
        models={k: distribution(y, p) for k, p in forecasts.items()},
    )
    if not details:
        return report
    losses = {k: loss(y == 2, p[:, 2]) for k, p in forecasts.items()}
    report["vs_ridge"] = {
        k: paired(day, l - losses["ridge"]) for k, l in losses.items() if k != "ridge"
    }
    report["vs_direct"] = paired(day, losses["stack"] - losses["direct"])
    disagree = abs(forecasts["boost_pa"][:, 2] - forecasts["ridge"][:, 2])
    recent = np.expm1(x[:, IDX["pa_log"]])
    groups = {
        "pa_below_100": recent < 100,
        "pa_100_to_400": (recent >= 100) & (recent < 400),
        "pa_400_plus": recent >= 400,
        "no_tracking": x[:, IDX["coverage"]] == 0,
        "disagree_ge_3pp": disagree >= 0.03,
        "disagree_lt_3pp": disagree < 0.03,
    }
    report["groups"] = {
        k: dict(
            stack=scores(y[ix] == 2, forecasts["stack"][ix, 2]),
            vs_ridge=paired(day[ix], (losses["stack"] - losses["ridge"])[ix]),
        )
        for k, ix in groups.items()
    }
    return report


def evaluate():
    report = {}
    test = []
    for yr in range(2021, 2026):
        with np.load(OUT / f"pred-{yr}.npz") as f:
            data = dict(f)
        report[str(yr)] = evaluation(data, yr >= 2024)
        if yr >= 2024:
            test.append(data)
    report["pooled"] = evaluation(
        {k: np.concatenate([d[k] for d in test]) for k in test[0]}, True
    )
    return report
