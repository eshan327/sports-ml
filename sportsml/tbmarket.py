"""H17/P02. Shared price residuals, hypothetical intentions and settlement accounting."""

import json
from collections import Counter, defaultdict
from datetime import date, datetime
from statistics import median, pstdev

import joblib
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, logit
from threadpoolctl import threadpool_limits

from . import fetch, learning, tbquotes
from .contracts import devig
from .form import asof
from .scoring import loss, paired, scores
from .studydata import OUT, save

NAMES = (
    "intercept",
    "logit",
    "peer_gap",
    "peer_sd",
    "peer_count",
    "has_peer",
    "drift",
    "has_drift",
    "minutes",
    "baseball_gap",
)
SCALE = np.array([0.10, 0.25, 1.0, 1.0, 0.02, 0.05, 1.0, 0.05, 0.025, 0.35])


def design(row):
    q = devig(row["odds"])[0]
    peers = [devig(pair)[0] for pair in row["peers"].values()]
    consensus = median(peers) if peers else q
    minutes = (
        datetime.fromisoformat(row["start"]) - datetime.fromisoformat(row["at"])
    ).total_seconds() / 60
    return [
        1.0,
        logit(q),
        logit(consensus) - logit(q),
        pstdev(peers) if peers else 0.0,
        len(peers),
        int(bool(peers)),
        row["drift"] or 0.0,
        int(row["drift"] is not None),
        min(1.0, max(-1.0, (minutes - 90) / 30)),
        logit(row["baseball"]) - logit(q),
    ]


def residual(x, y, offset):
    """MAP with independent normal priors shrinking toward the raw market."""
    z = x * SCALE[: x.shape[1]]

    def objective(w):
        a = offset + z @ w
        return (np.logaddexp(0, a) - a * y).sum() + 0.5 * (w @ w), z.T @ (
            expit(a) - y
        ) + w

    fit = minimize(objective, np.zeros(z.shape[1]), jac=True, method="BFGS")
    if not np.isfinite(fit.fun) or np.max(abs(fit.jac)) > 1e-4:
        raise ValueError(fit.message)
    return (fit.x * SCALE[: x.shape[1]]).tolist()


def fit(rows):
    x = np.array([design(r) for r in rows])
    valid = np.array([r["status"] == "graded" for r in rows])
    if valid.sum() < 50:
        raise ValueError("Insufficient price training data")
    y = np.array([r["bases"] >= 2 for r in rows if r["status"] == "graded"])
    fresh = np.array([r["delay"] is not None for r in rows])
    moved = np.array(
        [devig(r["delay"])[0] - devig(r["odds"])[0] for r in rows if r["delay"]]
    )
    market = {"trained": len(y), "refreshed": len(moved), "columns": NAMES}
    for key, xx in [("recal", x[:, :2]), ("market", x[:, :-1]), ("full", x)]:
        market[key] = residual(xx[valid], y, xx[valid, 1])
        if key == "recal":
            continue
        # Auxiliary forecasts describe the archive's observable updates.
        z = xx[:, 1:]
        mu = z.mean(axis=0)
        sd = z.std(axis=0).clip(0.001)
        z = np.column_stack([np.ones(len(z)), (z - mu) / sd])

        def obj(w):
            a = z @ w
            return (np.logaddexp(0, a) - a * fresh).sum() + 5 * (w @ w), z.T @ (
                expit(a) - fresh
            ) + 10 * w

        avail = minimize(obj, np.zeros(z.shape[1]), jac=True, method="BFGS")
        if np.max(abs(avail.jac)) > 1e-4:
            raise ValueError("Refresh model convergence")
        dz = z[fresh]
        shift = np.linalg.solve(dz.T @ dz + 50 * np.eye(z.shape[1]), dz.T @ moved)
        market["dynamic_" + key] = dict(
            mean=mu.tolist(),
            sd=sd.tolist(),
            refresh=avail.x.tolist(),
            move=shift.tolist(),
        )
    return market


def decide(row, model):
    """Uses only decision-time fields. No live execution interface."""
    x = np.array(design(row))
    preds = dict(
        raw=devig(row["odds"])[0],
        peer=float(expit(x[1] + x[2])),
        baseball=row["baseball"],
    )
    for key in ("recal", "market", "full"):
        w = model[key]
        preds[key] = float(expit(x[1] + x[: len(w)] @ w))
        if key != "recal":
            d = model["dynamic_" + key]
            z = np.r_[1.0, (x[1 : len(w)] - d["mean"]) / d["sd"]]
            preds["refresh_" + key] = float(expit(z @ d["refresh"]))
            preds["move_" + key] = float(z @ d["move"])
    p = preds["full"]
    ev = [p * row["odds"][0] - 1, (1 - p) * row["odds"][1] - 1]
    side = int(ev[1] > ev[0])
    return dict(
        forecasts=preds, edge=ev[side], intent=side if ev[side] >= 0.01 else None
    )


def fill(row):
    side = row["intent"]
    return (
        side is not None
        and row["delay"] is not None
        and row["delay"][side] >= row["odds"][side]
    )


def economics(rows):
    attempts = [r for r in rows if r["intent"] is not None]
    kept = [r for r in attempts if fill(r)]
    suspense = [r for r in kept if r["status"] not in ("graded", "void")]
    resolved = [r for r in kept if r["status"] == "graded"]
    daynet = defaultdict(float)
    outcome, clv = [], []
    for r in kept:
        side = r["intent"]
        price = r["odds"][side]
        if r["late"]:
            clv.append(price * devig(r["late"])[side] - 1)
        if r["status"] == "graded":
            net = price * int((r["bases"] >= 2) == (side == 0)) - 1
            outcome.append(net)
            daynet[r["day"]] += net
    net = sum(outcome)
    n = len(resolved)
    total = peak = dd = 0.0
    for day in sorted(daynet):
        total += daynet[day]
        peak = max(peak, total)
        dd = max(dd, peak - total)
    return dict(
        intentions=len(attempts),
        sides=dict(Counter("under" if r["intent"] else "over" for r in attempts)),
        mean_intended_ev=float(np.mean([r["edge"] for r in attempts]))
        if attempts
        else None,
        refreshed=sum(r["delay"] is not None for r in attempts),
        survived=len(kept),
        void=sum(r["status"] == "void" for r in kept),
        unresolved=len(suspense),
        bounds=[
            net - len(suspense),
            net + sum(r["odds"][r["intent"]] - 1 for r in suspense),
        ],
        graded=n,
        graded_dates=len(daynet),
        graded_games=len(set(r["gid"] for r in resolved)),
        peak_game=max(Counter(r["gid"] for r in resolved).values(), default=0),
        peak_date=max(Counter(r["day"] for r in resolved).values(), default=0),
        expected_net=sum(r["edge"] for r in resolved),
        net=net,
        net_per_candidate=net / len(rows) if rows else None,
        net_cost=net - 0.01 * n,
        stress=net - 0.01 * n - 0.02 * sum(max(0.0, v) for v in outcome),
        drawdown=dd,
        late_marks=len(clv),
        mean_clv=float(np.mean(clv)) if clv else None,
        roi=paired(
            [date.fromisoformat(r["day"]).toordinal() for r in resolved], outcome
        ),
    )


def evaluate(rows):
    graded = [r for r in rows if r["status"] == "graded"]
    days = [date.fromisoformat(r["day"]).toordinal() for r in graded]
    y = np.array([r["bases"] >= 2 for r in graded])
    methods = ("raw", "peer", "recal", "market", "baseball", "full")
    p = {k: np.array([r["forecasts"][k] for r in graded]) for k in methods}
    report = dict(
        candidates=len(rows),
        graded=len(graded),
        dates=len(set(days)),
        games=len(set(r["gid"] for r in graded)),
        players=len(set(r["player"] for r in graded)),
        status=dict(Counter(r["status"] for r in rows)),
        scores={k: scores(y, v) for k, v in p.items()},
        economics=economics(rows),
    )
    report["differences"] = {
        k: paired(days, loss(y, p["full"]) - loss(y, p[k])) for k in ("raw", "market")
    }
    report["diagnostics"] = {}
    for label, flag in [
        ("has_peer", lambda r: bool(r["peers"])),
        ("no_peer", lambda r: not r["peers"]),
        (
            "high_disagreement",
            lambda r: abs(r["baseball"] - r["forecasts"]["raw"]) >= 0.05,
        ),
        (
            "low_disagreement",
            lambda r: abs(r["baseball"] - r["forecasts"]["raw"]) < 0.05,
        ),
    ]:
        ix = np.array([flag(r) for r in graded], dtype=bool)
        report["diagnostics"][label] = {
            k: scores(y[ix], p[k][ix]) for k in ("raw", "peer", "market", "full")
        }
    if rows and rows[0]["source"] != "september":
        avail = np.array([bool(r["delay"]) for r in rows])
        moved = np.array(
            [devig(r["delay"])[0] - r["forecasts"]["raw"] for r in rows if r["delay"]]
        )
        report["dynamics"] = dyn = {
            "pairs": len(moved),
            "no_move_mse": float(np.mean(moved**2)) if len(moved) else None,
        }
        for k in ("full", "market"):
            predicted = np.array(
                [r["forecasts"]["move_" + k] for r in rows if r["delay"]]
            )
            dyn[k] = dict(
                refresh=scores(avail, [r["forecasts"]["refresh_" + k] for r in rows]),
                move_mse=float(np.mean((predicted - moved) ** 2))
                if len(moved)
                else None,
            )
    else:
        report["economics"] = {"state": "no_delayed_observations"}
    return report


def predict(model, x):
    with threadpool_limits(limits=1):
        m, w = model
        p = learning.blend(learning.forecast(m, x), w)
    return [
        dict(
            baseball=float(row[2]),
            distribution=row.tolist(),
            estimates={k: float(v[i, 2]) for k, v in p.items()},
        )
        for i, row in enumerate(p["stack"])
    ]


def write_rows(path, rows):
    with path.open("w") as f:
        for row in rows:
            f.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
    return fetch.checksum(path)


def replay():
    prices = OUT / "quotes.jsonl"
    rows = [json.loads(line) for line in prices.read_text().splitlines()]
    with np.load(OUT / "quote_features.npz") as features:
        if features["ids"].tolist() != [r["id"] for r in rows]:
            raise ValueError("H17 quote design mismatch")
        predictions = predict(joblib.load(OUT / "model-2026.joblib"), features["x"])
    for r, p in zip(rows, predictions, strict=True):
        r.update(p, cutoff=asof(r).isoformat())
    path = OUT / "frozen.jsonl"
    digest = write_rows(path, rows)
    grades = tbquotes.grade()
    if digest != fetch.checksum(path):
        raise ValueError("forecast drift before grade join")
    early = [
        dict(r, **grades[r["id"]])
        for r in rows
        if r["source"] == "smart" and r["day"] < "2026-04-30"
    ]
    model = fit(early)
    save(OUT / "market.json", model)
    for r in rows:
        r.update(decide(r, model))
    decisions = write_rows(OUT / "decisions.jsonl", rows)
    for r in rows:
        r.update(grades[r["id"]])
    report = dict(
        frozen_sha256=digest,
        decisions_sha256=decisions,
        model=model,
        ledger_sha256=write_rows(OUT / "ledger.jsonl", rows),
    )
    for key, start, end in (
        ("training", 3, 4),
        ("test", 5, 6),
        ("may", 5, 5),
        ("june", 6, 6),
        ("september", 9, 9),
    ):
        report[key] = evaluate(
            [
                r
                for r in rows
                if r["day"] != "2026-04-30" and start <= int(r["day"][5:7]) <= end
            ]
        )
    return report
