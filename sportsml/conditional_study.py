"""H22. Historical test of one publication-dependent total-bases price slope."""

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, logit
from threadpoolctl import threadpool_limits

from . import fetch, hit_market, lineup_study, lineupclock, scoring, study, tbmarket
from .contracts import devig
from .opportunity import checksum
from .studydata import save

OUT = Path("data/conditional_study")
PROTOCOL = Path("research/protocol-v24.md")
RUN = Path("research/runs/h22.json")
BOOK = "hard_rock"
EXTRA = ("H", "U", "R", "UR", "UH", "A", "UT", "UQ", "G", "GQ", "GT", "GA", "UG")
NAMES = (*tbmarket.NAMES, *EXTRA)
SD = np.r_[tbmarket.SCALE, .10, [.05] * 7, .50, [.25] * 3, .50]
WIDTH = {"availability": NAMES.index("G"), "pooled": NAMES.index("UG"),
         "conditional": len(NAMES)}
CONTROLS = ("raw", "market", "baseline", "presence")
MODELS = (*CONTROLS, *WIDTH)
FAMILY = ("pooled", "availability", "presence", "baseline", "raw")


def minutes(start, end):
    a, b = map(datetime.fromisoformat, (start, end))
    if a.tzinfo is None or b.tzinfo is None:
        raise ValueError("Missing clock timezone")
    return (b - a).total_seconds() / 60


def design(r):
    """All information is as of the completed target minute. No label arguments."""
    if not isinstance(r["posted"], bool):
        raise ValueError("Missing as-of publication flag")
    if (set(r["peers"]) != set(r["peer_at"]) or "draftkings" in r["peers"]
            or "draftkings" in r["hits"]["primary"]):
        raise ValueError("Invalid peer identities")
    x = tbmarket.design(r)
    ages = {k: minutes(t, r["at"]) for k, t in r["peer_at"].items()}
    if any(not 0 <= a <= 5 for a in ages.values()):
        raise ValueError("Peer outside the decision window")
    h = int(any(pair is not None for pair in r["hits"]["primary"].values()))
    u = int(not r["posted"])
    has = int(BOOK in ages)
    a = ages.get(BOOK, 0.) / 5
    t = x[tbmarket.NAMES.index("minutes")]
    q = x[1] - logit(.4)
    g = logit(devig(r["peers"][BOOK])[0]) - x[1] if has else 0.
    return np.array([*x, h, u, has, u * has, u * h, a, u * t, u * q,
                     g, g * q, g * t, g * a, u * g], dtype=float)


def fit(x, y, n):
    """Joint logistic MAP in prior-standardized coordinates, raw market offset."""
    z = x[:, :n] * SD[:n]

    def objective(w):
        eta = x[:, 1] + z @ w
        value = np.sum(np.logaddexp(0., eta) - eta * y) + .5 * (w @ w)
        return value, z.T @ (expit(eta) - y) + w

    result = minimize(objective, np.zeros(n), jac=True, method="BFGS")
    if not np.isfinite(result.fun) or not np.max(abs(result.jac)) <= 1e-4:
        raise ValueError(f"H22 convergence error: {result.message}")
    return result.x * SD[:n]


def train(rows, earlier):
    base = tbmarket.fit(rows)
    if study.rounded(base) != earlier["training"]["baseline"]:
        raise ValueError("H18 control changed")
    graded = [r for r in rows if r["status"] == "graded"]
    x = np.stack([r["x"] for r in graded])
    y = np.array([r["bases"] >= 2 for r in graded])
    present = x[:, NAMES.index("H")] == 1
    offsets = [tbmarket.decide(r, base)["forecasts"]["full"] for r in graded]
    (adjustment,) = tbmarket.residual(
        np.ones((int(present.sum()), 1)), y[present], logit(np.array(offsets)[present])
    )
    return base, adjustment, {k: fit(x, y, width) for k, width in WIDTH.items()}


def freeze(r, base, adjustment, models):
    x = r["x"]
    original = tbmarket.decide(r, base)["forecasts"]
    baseline = original["full"]
    has_hit = bool(x[NAMES.index("H")])
    p = dict(raw=original["raw"], market=original["market"], baseline=baseline,
             presence=float(expit(logit(baseline) + adjustment)) if has_hit else baseline)
    for name, weights in models.items():
        eta = x[1] + x[:len(weights)] @ weights
        p[name] = float(expit(eta))
        if name == "conditional":
            p["without_UG"] = float(expit(eta - x[-1] * weights[-1]))
    return dict(
        id=r["id"], at=r["at"], posted=r["posted"], x=x.tolist(), odds=r["odds"],
        predictions=p, decisions={k: hit_market.decision(p[k], r["odds"]) for k in MODELS},
    )


def cell(r):
    return ("posted" if r["posted"] else "unobserved") + (
        "_peer" if BOOK in r["peers"] else "_absent"
    )


def coverage(rows):
    def summarize(sample):
        graded = [r for r in sample if r["status"] == "graded"]
        ages = [minutes(r["peer_at"][BOOK], r["at"]) for r in sample if BOOK in r["peers"]]
        return dict(
            candidates=len(sample), games=len({r["gid"] for r in sample}),
            dates=len({r["day"] for r in sample}), graded=len(graded),
            graded_games=len({r["gid"] for r in graded}),
            graded_dates=len({r["day"] for r in graded}),
            status=dict(Counter(r["status"] for r in sample)),
            peer_counts=dict(Counter(k for r in sample for k in r["peers"])),
            hit_present=sum(int(r["x"][NAMES.index("H")]) for r in sample),
            mean_minutes=float(np.mean([minutes(r["at"], r["start"]) for r in sample])),
            mean_raw=float(np.mean([devig(r["odds"])[0] for r in sample])),
            peer_mean_age=float(np.mean(ages)) if ages else None,
            same_minute=ages.count(0.),
            mean_abs_gap=float(np.mean([
                abs(r["x"][NAMES.index("G")]) for r in sample if BOOK in r["peers"]
            ])) if ages else None,
        )

    groups = defaultdict(list)
    for r in rows:
        groups[cell(r)].append(r)
    return {"all": summarize(rows), **{k: summarize(v) for k, v in groups.items()}}


def evaluate(rows):
    graded = [r for r in rows if r["status"] == "graded"]
    days = [date.fromisoformat(r["day"]).toordinal() for r in graded]
    y = np.array([r["bases"] >= 2 for r in graded])
    p = {k: np.array([r["predictions"][k] for r in graded]) for k in MODELS}
    losses = {k: scoring.loss(y, v) for k, v in p.items()}
    delta = losses["conditional"] - losses["pooled"]

    def contrast(ix):
        games = defaultdict(list)
        for i in ix:
            games[graded[i]["gid"]].append(delta[i])
        return dict(
            graded=len(ix), games=len(games),
            eligible_dates=len({days[i] for i in ix}),
            loss={k: float(np.mean(v[ix])) for k, v in losses.items()},
            delta=float(np.mean(delta[ix])),
            equal_game_delta=float(np.mean([np.mean(values) for values in games.values()])),
            mean_abs_change=float(np.mean(abs(p["conditional"][ix] - p["pooled"][ix]))),
        )

    groups = defaultdict(list)
    for i, r in enumerate(graded):
        groups[cell(r)].append(i)
        groups[r["day"][:7]].append(i)
    active = groups.get("unobserved_peer", [])
    off = [graded[i]["predictions"]["without_UG"] for i in active]
    ablation = dict(graded=len(active))
    if active:
        ablation.update(
            direct_loss_delta=float(np.mean(losses["conditional"][active] - scoring.loss(y[active], off))),
            mean_abs_change=float(np.mean(abs(p["conditional"][active] - off))),
        )
    economics = {}
    for name in MODELS:
        panel = [dict(r, **r["decisions"][name]) for r in rows]
        economics[name] = dict(
            **hit_market.economics(panel),
            changed_vs_pooled=sum(r["intent"] != r["decisions"]["pooled"]["intent"] for r in panel),
        )
    return dict(
        scores={k: scoring.scores(y, v) for k, v in p.items()},
        differences={k: scoring.paired(days, losses["conditional"] - losses[k]) for k in FAMILY},
        descriptive={"all": contrast(list(range(len(y)))), **{k: contrast(v) for k, v in groups.items()}},
        active_ablation=ablation, economics=economics,
    )


def replay():
    refs = (study.RUN, lineup_study.RUN, hit_market.RUN)
    h17, h18, h19 = [json.loads(p.read_bytes()) for p in refs]
    checks = {str(p): fetch.checksum(p) for p in (*refs, PROTOCOL)}
    checksum(lineupclock.CLOCK, h18["clock"])
    clock = json.loads(lineupclock.CLOCK.read_bytes())
    prior = hit_market.OUT / "decisions.jsonl"
    checksum(prior, h19["market"]["decisions_sha256"])
    previous = list(map(json.loads, prior.read_text().splitlines()))
    rows = hit_market.panel(h17)
    for r in rows:
        r["posted"] = clock[r["id"]]["posted"]
        r["x"] = design(r)
    early = {r["id"] for r in rows if r["day"] < "2026-04-30"}
    grades, _ = lineup_study.grades(early, h17)
    development = [dict(r, **grades[r["id"]]) for r in rows if r["id"] in early]
    test = [r for r in rows if r["id"] not in early]
    if not all("2026-05-01" <= r["day"] < "2026-07-01" for r in test):
        raise ValueError("Unexpected H22 evaluation window")
    base, adjustment, models = train(development, h18["market"])
    frozen = [freeze(r, base, adjustment, models) for r in test]
    for r, new, old in zip(test, frozen, previous, strict=True):
        if (new["id"] != old["id"] or r["hits"]["primary"] != old["hits"]["primary"]
                or new["predictions"]["baseline"] != old["baseline"]
                or new["predictions"]["presence"] != old["primary"]["control"]):
            raise ValueError("H19 eligibility or control drift")
    OUT.mkdir(exist_ok=True, parents=True)
    path = OUT / "decisions.jsonl"
    digest = tbmarket.write_rows(path, frozen)
    labels, _ = lineup_study.grades({r["id"] for r in test}, h17)
    checksum(path, digest)
    for r, frozen_row in zip(test, frozen, strict=True):
        r.update(predictions=frozen_row["predictions"], decisions=frozen_row["decisions"])
        r.update(labels[r["id"]])
    result = evaluate(test)
    reference = h19["market"]["test"]["primary"]
    original = h18["market"]["economics"]["baseline"]
    economics = result["economics"]["baseline"]
    if (study.rounded(result["scores"]["presence"]) != reference["scores"]["control"]
            or study.rounded({k: economics[k] for k in original}) != original):
        raise ValueError("H18/H19 grades or replay drift")
    return study.rounded(dict(
        inputs=checks, decisions_sha256=digest, book=BOOK,
        coverage=dict(development=coverage(development), test=coverage(test)),
        priors=dict(zip(NAMES, SD.tolist(), strict=True)),
        coefficients={k: dict(zip(NAMES[:len(v)], v.tolist(), strict=True)) for k, v in models.items()},
        presence_intercept=adjustment,
        test=result, holm=scoring.holm(result["differences"]),
    ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["run", "verify"])
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        result = replay()
    if args.action == "verify":
        if result != json.loads(RUN.read_bytes()):
            raise ValueError("H22 differs from saved research snapshot")
        print("H22 verified")
    else:
        save(OUT / "report.json", result)
        print(OUT / "report.json")


if __name__ == "__main__":
    main()
