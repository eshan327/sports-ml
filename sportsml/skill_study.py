"""H21. Fit, score and verify the offline player skill audit on H17 caches."""

import argparse
import json
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
from scipy.special import expit, logit
from threadpoolctl import threadpool_limits

from . import fetch, form, latent, learning, scoring, studydata, tbmarket
from .study import rounded

OUT = Path("data/skill_study")
H17 = studydata.OUT
SNAPSHOT = Path("research/runs/h21.json")
PROTOCOL = Path("research/protocol-v23.md")
GRID = (180, 540, 1460)
COMPONENTS = ("dynamic", "static", "diagonal", "plugin")


def inputs():
    pinned = json.loads(Path("research/runs/h17.json").read_text())
    files = [
        "history.parquet",
        "baseball.npz",
        "decisions.jsonl",
        "ledger.jsonl",
        "quote_features.npz",
        "weights.json",
        "market.json",
    ] + [f"pred-{yr}.npz" for yr in range(2021, 2026)]
    digests = {k: fetch.checksum(H17 / k) for k in files}
    if (
        digests["history.parquet"] != pinned["audit"]["panels"]["history.parquet"]
        or digests["decisions.jsonl"] != pinned["pricing"]["decisions_sha256"]
        or digests["ledger.jsonl"] != pinned["pricing"]["ledger_sha256"]
    ):
        raise ValueError("H17 history or quote ledger changed")
    for path, expected in [
        ("weights", pinned["weights"]),
        ("market", pinned["pricing"]["model"]),
    ]:
        if rounded(json.loads((H17 / f"{path}.json").read_text())) != expected:
            raise ValueError(f"H17 {path} changed")
    return digests


def history():
    with duckdb.connect(config={"threads": 1}) as db:
        db.sql(
            "CREATE VIEW h AS SELECT * FROM 'data/study/history.parquet' WHERE plate_appearances>0"
        )
        counts = np.array(
            db.sql("""SELECT sum(plate_appearances),sum(hits),sum(xbh) FROM h
             WHERE year(completed_date)<=2020 GROUP BY player_id,year(game_date)
             HAVING sum(plate_appearances)>=60 ORDER BY player_id,year(game_date)""").fetchall(),
            dtype=float,
        )
        obs = db.sql("""SELECT date_diff('day',DATE '0001-01-01',completed_date)+1 AS d,
             player_id,sum(plate_appearances)::INT AS pa,sum(hits)::INT AS hits,sum(xbh)::INT AS xbh
             FROM h GROUP BY completed_date,player_id ORDER BY 1,2""").fetchnumpy()
    hist = (
        obs["d"],
        obs["player_id"].astype(str),
        np.column_stack([obs[k] for k in ("pa", "hits", "xbh")]),
    )
    if (
        np.any(np.diff(hist[2], axis=1) > 0)
        or hist[0][0] < date(2018, 1, 1).toordinal()
    ):
        raise ValueError("Invalid hitter counts or dates")
    return counts, hist


def data():
    with np.load(H17 / "baseball.npz") as f:
        years, seq, pa = f["year"], f["seq"], f["pa"]
        freq = {
            yr: np.bincount(pa[years < yr]) / sum(years < yr)
            for yr in range(2021, 2027)
        }
        index = (years >= 2021) & (years <= 2025)
        d = {k: f[k][index] for k in ("year", "day", "player", "gid")}
        d.update(
            first=seq[index, 0],
            y=learning.targets(seq[index]) == 2,
            volume=np.expm1(f["x"][index, form.IDX["pa_log"]]),
        )
    weights = json.loads((H17 / "weights.json").read_text())["stack"]
    d.update(stack=np.zeros(len(d["y"])), independent=np.zeros(len(d["y"])))
    for yr in range(2021, 2026):
        ix = d["year"] == yr
        with np.load(H17 / f"pred-{yr}.npz") as f:
            if not all(
                np.array_equal(f[k], d[k][ix]) for k in ("gid", "player", "day")
            ) or not np.array_equal(f["y"] == 2, d["y"][ix]):
                raise ValueError("H17 starts out of alignment")
            d["stack"][ix] = sum(f[k][:, 2] * w for k, w in weights.items())
            if yr >= 2024:
                np.testing.assert_allclose(d["stack"][ix], f["stack"][:, 2], atol=1e-8)
            d["independent"][ix] = f["independent"][:, 2]
    d["cut"] = d["day"] - 2
    return d, freq


def select(d, ix):
    return {k: v[ix] for k, v in d.items()}


def forecast(hist, d, freq, prior, half, controls=False):
    query = d["cut"], d["player"], d["day"]
    output = {}
    for name in ("dynamic", "static", "diagonal") if controls else ("dynamic",):
        local = prior.copy()
        if name == "diagonal":
            local[3] = 0
        states = latent.filter_states(
            hist, query, local, None if name == "static" else half
        )
        output[name] = np.empty((len(d["day"]), 5))
        if controls and name == "dynamic":
            output["plugin"] = np.zeros_like(output[name])
        for yr in np.unique(d["year"]):
            ix = d["year"] == yr
            output[name][ix] = latent.predictive(states[ix], freq[yr])
            if controls and name == "dynamic":
                output["plugin"][ix] = latent.predictive(states[ix], freq[yr], 1)
    return output


def design(d, p):
    return np.column_stack(
        (
            np.ones(len(d["stack"])),
            logit(d["stack"]),
            logit(p) - logit(d["independent"]),
        )
    )


def develop(hist, d, freq, counts):
    prior = latent.population(counts)
    print(f"Prior on {len(counts)} hitter-seasons: {prior}", flush=True)
    pred = {}
    losses = {}
    for h in GRID:
        pred[h] = forecast(hist, d, freq, prior, h)["dynamic"][:, 0]
        losses[h] = float(scoring.loss(d["y"], pred[h]).mean())
        print(f"{h} days, development loss {losses[h]:.8f}", flush=True)
    h = min(losses, key=losses.get)
    x = design(d, pred[h])
    cal = {}
    for k, n in (("calibrated", 2), ("augmented", 3)):
        coef = learning.learner(False).steps[-1][1]
        # Raw logits on natural scale. Explicit intercept. Negligible numerical ridge.
        coef.set_params(
            fit_intercept=False,
            **({"alpha": 1e-6} if "alpha" in coef.get_params() else {"C": 1e6}),
        )
        cal[k] = coef.fit(x[:, :n], d["y"]).coef_[0].tolist()
    return {
        "prior": prior.tolist(),
        "player_seasons": len(counts),
        "calibration": cal,
        "prior_correlation": float(prior[3] / np.sqrt(prior[2] * prior[4])),
        "development_n": len(d["day"]),
        "development_loss": {str(k): v for k, v in losses.items()},
        "half_life": h,
    }


def adjusted(d, raw, model):
    x = design(d, raw)
    return {k: expit(x[:, : len(v)] @ v) for k, v in model["calibration"].items()}


def compare(day, y, p, pairs):
    metrics = {}
    for name, pred in p.items():
        scores = scoring.scores(y, pred)
        scores.pop("reliability", None)
        metrics[name] = scores
    losses = {k: scoring.loss(y, v) for k, v in p.items()}
    diffs = {
        f"{a}_minus_{b}": scoring.paired(day, losses[a] - losses[b]) for a, b in pairs
    }
    return {"scores": metrics, "paired": diffs}


def baseball(d, pred, model):
    prob = {name: pred[name][:, 0] for name in COMPONENTS}
    prob.update(
        stack=d["stack"],
        independent=d["independent"],
        **adjusted(d, prob["dynamic"], model),
    )
    primary = [
        ("augmented", "calibrated"),
        ("dynamic", "static"),
        ("dynamic", "diagonal"),
    ]
    all_pairs = primary + [
        ("augmented", "stack"),
        ("dynamic", "independent"),
        ("dynamic", "plugin"),
    ]
    report = {}
    for key, ix in [
        ("pooled", d["year"] > 0),
        ("2024", d["year"] == 2024),
        ("2025", d["year"] == 2025),
        ("history_below_100", d["volume"] < 100),
        ("history_100_plus", d["volume"] >= 100),
    ]:
        r = compare(d["day"][ix], d["y"][ix], select(prob, ix), all_pairs)
        r["games"] = len(np.unique(d["gid"][ix]))
        r["players"] = len(np.unique(d["player"][ix]))
        r["mean_latent_sd"] = float(pred["dynamic"][ix, 1].mean())
        r["first_pa_log_loss"] = {
            k: float(-np.log(v[np.where(ix)[0], 2 + d["first"][ix]]).mean())
            for k, v in pred.items()
        }
        report[key] = r
    report["holm"] = scoring.holm(
        {
            f"{a}_minus_{b}": report["pooled"]["paired"][f"{a}_minus_{b}"]
            for a, b in primary
        }
    )
    return report


def price_panel(hist, freq, prior, model):
    rows = [
        json.loads(line) for line in (H17 / "decisions.jsonl").read_text().splitlines()
    ]
    with np.load(H17 / "quote_features.npz") as f:
        if f["ids"].tolist() != [r["id"] for r in rows]:
            raise ValueError("Misaligned quotes")
        independent = learning.independent(f["x"], freq[2026])[:, 2]
    d = {
        "day": np.array([date.fromisoformat(r["day"]).toordinal() for r in rows]),
        "cut": np.array([form.asof(r).toordinal() for r in rows]),
        "player": np.array([r["player"] for r in rows]),
        "year": np.full(len(rows), 2026),
        "stack": np.array([r["baseball"] for r in rows]),
        "independent": independent,
    }
    dynamic = forecast(hist, d, freq, prior, model["half_life"])["dynamic"][:, 0]
    p = {
        key: np.array([r["forecasts"][key] for r in rows])
        for key in ("raw", "recal", "market", "full")
    }
    beta = json.loads((H17 / "market.json").read_text())["full"][-1]
    for key, value in adjusted(d, dynamic, model).items():
        p[key] = expit(logit(p["full"]) + beta * (logit(value) - logit(d["stack"])))
    # Commit all price forecasts to local storage before the settlement join.
    ids = [r["id"] for r in rows]
    np.savez(OUT / "quotes.npz", ids=np.array(ids), **p)
    rows = [
        json.loads(line) for line in (H17 / "ledger.jsonl").read_text().splitlines()
    ]
    if [r["id"] for r in rows] != ids:
        raise ValueError("Settlement IDs changed")
    with duckdb.connect(config={"threads": 1}) as db:
        grades = {
            (g, b): tb
            for g, b, tb in db.sql("""SELECT game_id,player_id,total_bases FROM 'data/study/history.parquet'
            WHERE year(game_date)=2026 AND lineup_starter AND plate_appearances>0""").fetchall()
        }
    out = {"baseball_coefficient": beta}
    for label, verified in [
        ("may_june", False),
        ("may_june_verified", True),
        ("september", False),
    ]:
        ix = [
            i
            for i, r in enumerate(rows)
            if (label == "september" and r["source"] == "september")
            or (
                label != "september"
                and r["source"] == "smart"
                and "2026-05-01" <= r["day"] < "2026-07-01"
            )
        ]
        settled = []
        for i in ix:
            r = rows[i]
            if r["status"] == "graded":
                if grades[r["gid"], r["player"]] != r["bases"]:
                    raise ValueError("Grade conflict")
            elif not verified and r["status"] in (
                "conflicting_result",
                "missing_result",
            ):
                r = dict(r, status="graded", bases=grades[r["gid"], r["player"]])
            settled.append(r)
        use = [i for i, r in zip(ix, settled, strict=True) if r["status"] == "graded"]
        y = np.array([r["bases"] >= 2 for r in settled if r["status"] == "graded"])
        report = compare(
            d["day"][use],
            y,
            select(p, use),
            [
                ("augmented", k)
                for k in ("calibrated", "full", "market", "raw", "recal")
            ],
        )
        report["decisions"] = len(ix)
        if label != "september":
            modified = []
            for r, v in zip(settled, p["augmented"][ix], strict=True):
                ev = [v * r["odds"][0] - 1, (1 - v) * r["odds"][1] - 1]
                best = int(ev[1] > ev[0])
                modified.append(
                    dict(
                        r,
                        edge=float(ev[best]),
                        intent=best if ev[best] >= 0.01 else None,
                    )
                )
            report["changed_intentions"] = sum(
                a["intent"] != b["intent"]
                for a, b in zip(settled, modified, strict=True)
            )
            report["paper"] = {
                "full": tbmarket.economics(settled),
                "augmented": tbmarket.economics(modified),
            }
        out[label] = report
    return out


def run():
    with threadpool_limits(limits=1):
        digests = inputs()
        counts, hist = history()
        sample, freq = data()
        model = develop(hist, select(sample, sample["year"] < 2024), freq, counts)
        studydata.save(OUT / "development.json", model)
        prior = np.array(model["prior"])
        d = select(sample, sample["year"] >= 2024)
        pred = forecast(hist, d, freq, prior, model["half_life"], controls=True)
        np.savez(
            OUT / "predictions.npz",
            day=d["day"],
            gid=d["gid"],
            player=d["player"],
            **pred,
            **adjusted(d, pred["dynamic"][:, 0], model),
        )
        report = rounded(
            {
                "protocol": fetch.checksum(PROTOCOL),
                "lock": fetch.checksum(Path("uv.lock")),
                "inputs": digests,
                "model": model,
                "baseball": baseball(d, pred, model),
                "prices": price_panel(hist, freq, prior, model),
            }
        )
        studydata.save(OUT / "report.json", report)
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = run()
    if args.verify and result != json.loads(SNAPSHOT.read_text()):
        raise ValueError("H21 report differs from snapshot")
    print(OUT / "report.json", result["baseball"]["holm"])
