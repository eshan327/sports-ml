"""H20 training data and pregame integration. Run via sportsml.turn_study."""

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import duckdb
import joblib
import numpy as np
from scipy.special import expit, logit

from . import fetch, learning, opportunity, slot_audit
from .form import IDX
from .opportunity import H17, checksum
from .opportunity import OUT as H18
from .studydata import RAW, save

OUT = Path("data/turn_study")
RUN = Path("research/runs/h20.json")
PROTOCOL = Path("research/protocol-v22.md")


def sources():
    manifest = json.loads((H18 / "manifest.json").read_bytes())
    pins = {**manifest["inputs"], **manifest["outputs"]}
    pins.update(json.loads(slot_audit.RUN.read_bytes())["sha256"])
    extras = json.loads(Path("research/h17-inputs.json").read_bytes())
    for year in range(2022, 2026):
        path = RAW / f"{year}csvs.zip"
        pins[str(path)] = extras[path.name]["sha256"]
    for name, value in pins.items():
        checksum(Path(name), value)
    return pins


def anchors():
    """Reproduce H18's learners. Its saved slot priors are unchanged."""
    OUT.mkdir(parents=True, exist_ok=True)
    pins = sources()
    d, slots = opportunity.inputs()
    files = {}
    for year in range(2023, 2027):
        print(f"Rebuilding H18 {year}", flush=True)
        train = d["year"] < year
        x, seq, pos = d["x"][train], d["seq"][train], slots[train]
        i, j, s, h = learning.transitions(seq)
        hit = None
        if year != 2023:
            hit = learning.learner(True).fit(learning.design(x[i], j, s), h)
        keep = (s + h < 2) & (j < 5)
        i, j, s, h = (v[keep] for v in (i, j, s, h))
        z = opportunity.more_design(x[i], j, s, h, pos[i])
        hazard = learning.learner(True).fit(z, seq[i, j + 1] >= 0)
        path = OUT / f"anchor-{year}.joblib"
        joblib.dump((hit, hazard), path)
        files[str(path)] = fetch.checksum(path)
    save(OUT / "anchors.json", {"pins": pins, "files": files})


def labels(db, year):
    """Observed states enter *only* as training labels or hindsight diagnostics."""
    d = slot_audit.starts(db, year)
    with TemporaryDirectory(dir=OUT) as tmp:
        path = Path(tmp) / "plays.csv"
        with (
            ZipFile(RAW / f"{year}csvs.zip") as z,
            z.open(f"{year}plays.csv") as f,
            path.open("wb") as g,
        ):
            shutil.copyfileobj(f, g)
        states = db.execute(
            """
            WITH raw AS (
                SELECT gid, pn::INT AS pn, batter, batteam, inning::INT AS inn,
                       (score_h::INT - score_v::INT) AS diff
                FROM read_csv(?, header=true, all_varchar=true)
                WHERE pa='1' AND gametype='regular'
            ), ordered AS (
                SELECT *, row_number() OVER(PARTITION BY gid,batteam,batter ORDER BY pn) AS k
                FROM raw
            )
            SELECT game_id, player_id, coalesce(
                2 * ((inn >= 7)::INT + (inn >= 8)::INT) +
                (if(is_home, diff, -diff)>0)::INT, -1) AS state_id
            FROM history h LEFT JOIN ordered p
            ON h.game_id=p.gid AND h.player_id=p.batter AND h.team=p.batteam AND p.k=4
            WHERE year(game_date)=? AND lineup_starter AND plate_appearances>0
            ORDER BY game_date,game_id,team,player_id
        """,
            [str(path), year],
        ).fetchnumpy()
    for key in ("game_id", "player_id"):
        np.testing.assert_array_equal(d[key], states[key])
    d["state"] = states["state_id"]
    if (d["state"][d["at_risk"]] < 0).any():
        raise ValueError("Missing PA-four state")
    return d


def cells(x, slot):
    return x[:, IDX["home"]].astype(int) * 9 + slot - 1


def design(x, slot, before, delta):
    c = cells(x, slot)
    z = np.column_stack(
        (
            x,
            np.eye(18)[c],
            np.broadcast_to(before, len(x)),
            np.broadcast_to(delta, len(x)),
        )
    )
    return z, c


def risk(d, slots, year):
    with duckdb.connect(config={"threads": 1}) as db:
        db.read_parquet(str(H17 / "history.parquet")).create_view("history")
        db.read_parquet(str(H17 / "plays.parquet")).create_view("plays")
        obs = labels(db, year)
    test = d["year"] == year
    for name, key in (("game_id", "gid"), ("player_id", "player"), ("ordinal", "day")):
        np.testing.assert_array_equal(obs[name], d[key][test])
    np.testing.assert_array_equal(obs["lineup_slot"], slots[test])
    x, seq = d["x"][test], d["seq"][test]
    np.testing.assert_array_equal(x[:, IDX["home"]], obs["is_home"])
    eligible = (seq[:, 3] >= 0) & (seq[:, :4].sum(axis=1) < 2)
    np.testing.assert_array_equal(eligible, obs["at_risk"])
    idx = np.flatnonzero(eligible & ~obs["mismatch"])
    np.testing.assert_array_equal(seq[idx, 4] >= 0, obs["retained"][idx])
    slot = slots[test][idx]
    before, delta = seq[idx, :3].sum(axis=1), seq[idx, 3]
    z, c = design(x[idx], slot, before, delta)
    return {
        "z": z,
        "cell": c,
        "idx": idx,
        "before": before,
        "delta": delta,
        "slot": slot,
        "excluded": int(eligible.sum() - len(idx)),
        "state": obs["state"][idx],
        "reach": obs["reached"][idx],
        "y": obs["retained"][idx],
    }


def correction(logodds, cell, y):
    # MAP log-odds adjustment per cell. Prior precision 20 towards H18.
    bias = np.zeros(18)
    for _ in range(12):
        p = expit(logodds + bias[cell])
        bias -= (np.bincount(cell, p - y, minlength=18) + 20 * bias) / (
            np.bincount(cell, p * (1 - p), minlength=18) + 20
        )
    return bias


class Turns:
    def __init__(self, past):
        def cat(k, start=0):
            return np.concatenate([a[k] for a in past[start:]])

        z, c, state, r, y = map(cat, ["z", "cell", "state", "reach", "y"])

        def fit(X, Y):
            return learning.learner(False).fit(X, Y)

        self.simple = fit(z, r)
        self.keep = fit(z[r], y[r])
        self.state = fit(z, state)
        np.testing.assert_array_equal(self.state.classes_, np.arange(6))
        conditional = fit(np.column_stack((z, np.eye(108)[c * 6 + state])), r)
        # Separate cell intercepts from the shared part to integrate six states cheaply.
        scale, model = conditional.steps[0][1], conditional.steps[1][1]
        beta = model.coef_.ravel() / scale.scale_
        self.const = model.intercept_[0] - scale.mean_ @ beta
        self.beta, self.shift = beta[:-108], beta[-108:].reshape(18, 6)
        check = expit(self.const + z @ self.beta + self.shift[c, state])
        np.testing.assert_allclose(
            check,
            conditional.predict_proba(np.column_stack((z, np.eye(108)[c * 6 + state])))[
                :, 1
            ],
            atol=1e-9,
        )
        self.bias = correction(cat("logodds", 1), cat("cell", 1), cat("y", 1))

    def predict(self, z, c, base, actual=None):
        w = self.state.predict_proba(z)
        cond = expit((self.const + z @ self.beta)[:, None] + self.shift[c])
        keep = self.keep.predict_proba(z)[:, 1]
        reach = np.sum(w * cond, axis=1)
        predictions = {
            "corrected": expit(logit(base) + self.bias[c]),
            "split": self.simple.predict_proba(z)[:, 1] * keep,
            "state": reach * keep,
        }
        if actual is not None:
            predictions.update(
                reach=reach, keep=keep, hindsight=cond[np.arange(len(z)), actual] * keep
            )
        return predictions


def paths(x, anchor, models, reference):
    """One forward pass shares every transition except the fourth-PA hazard."""
    hit, hazard = anchor
    keys = ("h18", "corrected", "split", "state")
    shape = (len(keys), len(x), 9)
    out, alive = np.zeros((*shape, 3)), np.zeros((*shape, 2))
    alive[:, :, :, 0] = 1
    for j in range(6):
        nxt = np.zeros_like(alive)
        for s in range(1 if j == 0 else 2):
            p = hit.predict_proba(learning.design(x, j, s))
            mass = alive[:, :, :, s]
            out[:, :, :, 2] += mass * p[:, 2 - s :].sum(axis=1)[:, None]
            for h in range(2 - s):
                step = mass * p[:, h, None]
                q = opportunity.hazards(hazard, x, j, s, h) if j < 5 else 0
                if j == 3:
                    variants = np.broadcast_to(q, shape).copy()
                    for k in range(9):
                        z, c = design(x, k + 1, s, h)
                        pred = models.predict(z, c, q[:, k])
                        for i, name in enumerate(keys[1:], 1):
                            variants[i, :, k] = pred[name]
                    q = variants
                nxt[:, :, :, s + h] += step * q
                out[:, :, :, s + h] += step * (1 - q)
        alive = nxt
    np.testing.assert_allclose(out.sum(axis=-1), 1, atol=1e-8)
    np.testing.assert_allclose(out[0], reference["paths"], rtol=0, atol=1e-10)
    return dict(zip(keys, np.einsum("ns,ansc->anc", reference["slot"], out)))


def fit():
    pins = sources()
    saved = json.loads((OUT / "anchors.json").read_bytes())
    if pins != saved["pins"]:
        raise ValueError("Rebuild changed anchors")
    for name, digest in saved["files"].items():
        checksum(Path(name), digest)
    d, slots = opportunity.inputs()
    past = [risk(d, slots, 2022)]
    files = {}
    for year in range(2023, 2027):
        print(f"H20 {year}", flush=True)
        anchor = joblib.load(OUT / f"anchor-{year}.joblib")
        if year >= 2024:
            model = Turns(past)
        if year < 2026:
            current = risk(d, slots, year)
            x = d["x"][d["year"] == year]
            z = opportunity.more_design(
                x[current["idx"]],
                3,
                current["before"],
                current["delta"],
                current["slot"],
            )
            base = anchor[1].predict_proba(z)[:, 1]
            current["logodds"] = logit(base)
            past.append(current)
        if year == 2023:
            continue
        with np.load(H18 / f"forecast-{year}.npz") as f:
            ref = dict(f)
        if year == 2026:
            with np.load(H17 / "quote_features.npz") as q:
                np.testing.assert_array_equal(q["ids"], ref["ids"])
                x = q["x"]
        results = paths(x, anchor, model, ref)
        if year < 2026:
            fourth = ref["steps"][ref["steps"][:, 1] == 3]
            np.testing.assert_array_equal(current["idx"], fourth[:, 0])
            np.testing.assert_array_equal(current["y"], fourth[:, 2])
            np.testing.assert_allclose(base, fourth[:, 5], atol=1e-10, rtol=0)
            diagnostics = model.predict(
                current["z"], current["cell"], base, current["state"]
            )
            diagnostics.update(
                h18=base,
                y=current["y"],
                reached=current["reach"],
                home=current["cell"] >= 9,
                idx=current["idx"],
            )
            results.update({"pa_" + k: v for k, v in diagnostics.items()})
        path = OUT / f"pred-{year}.npz"
        np.savez(path, **results)
        files[str(path)] = fetch.checksum(path)
    save(
        OUT / "manifest.json",
        {
            "pins": pins,
            "files": files,
            "protocol": fetch.checksum(PROTOCOL),
            "cohorts": {
                str(y): {"training_rows": len(a["idx"]), "excluded": a["excluded"]}
                for y, a in enumerate(past, 2022)
            },
        },
    )
