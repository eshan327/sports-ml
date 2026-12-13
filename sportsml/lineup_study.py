"""H18 research CLI. Run separately from the historical suite and prospective P02."""

import argparse
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
from scipy.special import expit, logit
from threadpoolctl import threadpool_limits

from . import fetch, gradeaudit, lineupclock, opportunity, scoring, study, tbmarket
from .opportunity import H17, OUT, SLOTS, checksum
from .scoring import loss, paired, scores
from .studydata import save

RUN = Path("research/runs/h18.json")


def contrast(days, y, forecast, base):
    return paired(days, loss(y, forecast) - loss(y, base))


def slot_score(y, p):
    # The linear learner returns float32 probabilities. Check before normalizing roundoff.
    p = p.astype(float)
    if (p < 0).any() or not np.isfinite(p).all():
        raise ValueError("Invalid slot distribution")
    np.testing.assert_allclose(p.sum(axis=1), 1, atol=1e-6, rtol=0)
    p /= p.sum(axis=1, keepdims=True)
    return {
        "n": len(y),
        "accuracy": float((p.argmax(axis=1) == y - 1).mean()),
        "mae": float(np.abs(p @ SLOTS - y).mean()),
        "log_loss": float(-np.log(p[np.arange(len(y)), y - 1].clip(1e-12)).mean()),
    }


def continuation(day, steps):
    idx, j, y, control, mixture, oracle = steps.T
    days = day[idx.astype(int)]

    def score(keep):
        a, b, c = (p[keep] for p in (control, mixture, oracle))
        d, actual = days[keep], y[keep].astype(bool)
        return {
            "control": scores(actual, a),
            "mixture": scores(actual, b),
            "oracle": scores(actual, c),
            "mixture_vs_control": contrast(d, actual, b, a),
            "oracle_vs_mixture": contrast(d, actual, c, b),
        }

    return {"all": score(j >= 0), **{f"after_{k + 1}": score(j == k) for k in range(5)}}


def surprises(days, y, surprise, prior, oracle):
    result = {}
    for name, keep in [
        ("earlier", surprise <= -2),
        ("near", abs(surprise) < 2),
        ("later", surprise >= 2),
    ]:
        if not keep.any():
            result[name] = {"n": 0}
            continue
        result[name] = {
            "n": int(keep.sum()),
            "actual": float(y[keep].mean()),
            "forecast": float(prior[keep].mean()),
            "diagnostic": float(oracle[keep].mean()),
            "oracle_vs_mixture": contrast(
                days[keep], y[keep], oracle[keep], prior[keep]
            ),
        }
    return result


def baseball_report(d):
    slots, day, y = d["actual_slot"], d["day"], d["y"]
    oracle = d["paths"][np.arange(len(day)), slots - 1]
    models = {k: d[k] for k in ("ridge", "direct", "stack", "control", "mixture")}
    models["oracle"] = oracle
    p = {k: v[:, 2] for k, v in models.items()}
    comparisons = {
        f"{a}_vs_{b}": contrast(day, y == 2, p[a], p[b])
        for a, b in [
            ("mixture", "control"),
            ("oracle", "mixture"),
            ("mixture", "direct"),
            ("mixture", "stack"),
            ("oracle", "stack"),
        ]
    }
    return {
        "games": len(np.unique(d["gid"])),
        "slot": {
            "uniform": slot_score(slots, np.full_like(d["slot"], 1 / 9)),
            "linear": slot_score(slots, d["linear"]),
            "boost": slot_score(slots, d["slot"]),
        },
        "distribution": {k: scoring.distribution(y, v) for k, v in models.items()},
        "comparisons": comparisons,
        "surprises": surprises(
            day, y == 2, slots - d["slot"] @ SLOTS, p["mixture"], p["oracle"]
        ),
        "continuation": continuation(day, d["steps"]),
    }


def baseball():
    reports, data, offset = {}, [], 0
    for year in (2024, 2025):
        with (
            np.load(H17 / f"pred-{year}.npz") as prev,
            np.load(OUT / f"forecast-{year}.npz") as f,
        ):
            d = {
                **dict(f),
                **{k: prev[k] for k in ("ridge", "direct", "stack", "day", "gid", "y")},
            }
        reports[str(year)] = baseball_report(d)
        d["steps"][:, 0] += offset
        offset += len(d["day"])
        data.append(d)
    reports["pooled"] = baseball_report(
        {k: np.concatenate([d[k] for d in data]) for k in data[0]}
    )
    return reports


def replay(rows, weight, pred, ref):
    """Run the same price model twice. Restrict label access to training IDs until decisions freeze."""
    original = H17 / "frozen.jsonl"
    checksum(original, ref["pricing"]["frozen_sha256"])
    frozen = [json.loads(line) for line in original.read_text().splitlines()]
    np.testing.assert_array_equal(pred["ids"], [r["id"] for r in frozen])
    np.testing.assert_allclose(
        pred["control"][:, 2],
        [r["estimates"]["boost_pa"] for r in frozen],
        atol=1e-10,
        rtol=0,
    )
    selected = [
        (i, r)
        for i, r in enumerate(frozen)
        if r["source"] == "smart" and r["day"] != "2026-04-30"
    ]
    develop = {r["id"] for _, r in selected if r["day"] < "2026-04-30"}
    labels, added = grades(develop, ref)
    price, artifacts = {}, {}
    for name, w in [("baseline", 0.0), ("revised", weight)]:
        board = []
        for i, r in selected:
            distribution = np.array(r["distribution"]) + w * (
                pred["mixture"][i] - pred["control"][i]
            )
            if not np.isclose(distribution.sum(), 1) or (distribution < 0).any():
                raise ValueError("Invalid revised distribution")
            row = {k: r[k] for k in rows[r["id"]]}
            row.update(
                distribution=distribution.tolist(), baseball=float(distribution[2])
            )
            board.append(row)
        train = [dict(r, **labels[r["id"]]) for r in board if r["id"] in develop]
        model = tbmarket.fit(train)
        board = [
            dict(r, **tbmarket.decide(r, model))
            for r in board
            if r["id"] not in develop
        ]
        artifacts[name] = tbmarket.write_rows(OUT / f"{name}.jsonl", board)
        price[name] = (model, board)
    return price, artifacts, len(added)


def grades(ids, ref):
    path = H17 / "ledger.jsonl"
    checksum(path, ref["pricing"]["ledger_sha256"])
    rows = [r for r in map(json.loads, path.read_text().splitlines()) if r["id"] in ids]
    if len(rows) != len(ids) or {r["id"] for r in rows} != ids:
        raise ValueError("Incomplete grade panel")
    bases = defaultdict(list)
    path = Path("data/batters/batters.parquet")
    checksum(
        path,
        json.loads(study.RUN.with_name("tbquotes.json").read_bytes())["inputs"][
            str(path)
        ],
    )
    with duckdb.connect() as db:
        for pid, gid, day, tb in db.sql("""
            SELECT player_id, game_id, game_date::DATE, total_bases
            FROM 'data/batters/batters.parquet' WHERE season=2026
        """).fetchall():
            bases[pid, day].append((gid, tb))
    settled, added = gradeaudit.regrade(rows, bases)
    return {
        r["id"]: {k: r[k] for k in ("status", "bases", "delay", "late")}
        for r in settled
    }, added


def movement(rows):
    paired_rows = [
        r for r in rows if r["pre"] is not None and r["post_price"] is not None
    ]
    if not paired_rows:
        return {"n": 0}
    day = [date.fromisoformat(r["day"]).toordinal() for r in paired_rows]
    dp = np.array([r["post_price"] - r["pre"] for r in paired_rows])
    signal = np.array([r["oracle"] - r["mixture"] for r in paired_rows])
    changed = dp != 0
    den = signal @ signal
    return {
        "n": len(dp),
        "games": len({r["gid"] for r in paired_rows}),
        "moved": int(changed.sum()),
        "mean_abs_move": float(abs(dp).mean()),
        "mean_abs_signal": float(abs(signal).mean()),
        "signed_agreement_when_moved": float((signal[changed] * dp[changed] > 0).mean())
        if changed.any()
        else None,
        "slope_through_origin": float(dp @ signal / den) if den else None,
        "unit_vs_zero_squared_error": paired(day, (dp - signal) ** 2 - dp**2),
        "signed_move": paired(day, np.sign(signal) * dp),
    }


def panel(rows):
    y = np.array([r["bases"] >= 2 for r in rows], dtype=bool)
    day = np.array([date.fromisoformat(r["day"]).toordinal() for r in rows])
    p = {
        k: np.array([r[k] for r in rows])
        for k in (
            "raw",
            "market",
            "baseline",
            "revised",
            "control",
            "mixture",
            "oracle",
        )
    }
    return {
        "games": len({r["gid"] for r in rows}),
        "models": {k: scores(y, v) for k, v in p.items()},
        "differences": {
            k: contrast(day, y, p["revised"], p[k])
            for k in ("baseline", "market", "raw")
        },
        "oracle_vs_mixture": contrast(day, y, p["oracle"], p["mixture"]),
        "change_vs_baseline": float(abs(p["revised"] - p["baseline"]).mean()),
        "movement": movement(rows),
    }


def market(ref, clock):
    quotes = {
        r["id"]: r
        for r in map(json.loads, (H17 / "quotes.jsonl").read_text().splitlines())
    }
    with np.load(OUT / "forecast-2026.npz") as f:
        pred = dict(f)
    index = {key: i for i, key in enumerate(pred["ids"])}
    price, artifacts, restored = replay(
        quotes, ref["weights"]["stack"]["boost_pa"], pred, ref
    )
    baseline, revised = (price[k][1] for k in ("baseline", "revised"))
    ids = {r["id"] for r in revised}
    if len(ids) != len(revised) or not all(
        "2026-05-01" <= r["day"] < "2026-07-01" for r in revised
    ):
        raise ValueError("Unexpected evaluation cohort")
    # All intents and prices exist before retrieving the corresponding labels.
    labels, added = grades(ids, ref)
    with duckdb.connect() as db:
        slots = {
            (gid, pid): int(slot)
            for gid, pid, slot in db.sql("""
            SELECT game_id, player_id, lineup_slot FROM 'data/batters/batters.parquet'
            WHERE season=2026 AND lineup_starter AND plate_appearances>0
        """).fetchall()
        }
    test = []
    for old, new in zip(baseline, revised, strict=True):
        key = new["id"]
        if key != old["id"] or old["forecasts"]["market"] != new["forecasts"]["market"]:
            raise ValueError("Different market control")
        if labels[key]["status"] != "graded":
            continue
        i = index[key]
        slot = slots[new["gid"], new["player"]]
        if not 1 <= slot <= 9:
            raise ValueError("Invalid realized slot")
        test.append(
            dict(
                day=new["day"],
                gid=new["gid"],
                bases=labels[key]["bases"],
                raw=new["forecasts"]["raw"],
                market=new["forecasts"]["market"],
                baseline=old["forecasts"]["full"],
                revised=new["forecasts"]["full"],
                control=pred["control"][i, 2],
                mixture=pred["mixture"][i, 2],
                oracle=pred["paths"][i, slot - 1, 2],
                **clock[key],
            )
        )
    report = {
        "artifacts": artifacts,
        "restored_training": restored,
        "restored_test": len(added),
        "training": {k: m for k, (m, _) in price.items()},
        "candidates": len(ids),
        "grades": dict(Counter(r["status"] for r in labels.values())),
        "posted": sum(clock[k]["posted"] for k in ids),
        "test": panel(test),
        "months": {
            m: panel([r for r in test if r["day"][5:7] == m]) for m in ("05", "06")
        },
        "publication": {
            key: panel([r for r in test if r["posted"] == flag])
            for key, flag in [("posted", True), ("unobserved", False)]
        },
        "economics": {
            name: tbmarket.economics([dict(r, **labels[r["id"]]) for r in board])
            for name, (_, board) in price.items()
        },
    }

    return report, test


def price_response(test):
    """After H18, ask if the same hindsight slot adjustment helps prices less after publication."""

    def score(rows, paired_marks):
        days = [date.fromisoformat(r["day"]).toordinal() for r in rows]
        y = np.array([r["bases"] >= 2 for r in rows], dtype=bool)
        adjustment = np.array([logit(r["oracle"]) - logit(r["mixture"]) for r in rows])
        result = {"games": len({r["gid"] for r in rows})}
        differences = {}
        for key in ("pre", "post_price") if paired_marks else ("raw",):
            p = np.array([r[key] for r in rows])
            shifted = expit(logit(p) + adjustment)
            differences[key] = loss(y, shifted) - loss(y, p)
            result[key] = paired(days, differences[key])
        if paired_marks:
            result["after_minus_before"] = paired(
                days, differences["post_price"] - differences["pre"]
            )
        return result

    marks = [r for r in test if r["pre"] is not None and r["post_price"] is not None]
    return study.rounded(
        {
            "protocol": fetch.checksum(Path("research/h18-response.md")),
            "h18": fetch.checksum(RUN),
            "paired": score(marks, True),
            "months": {
                m: score([r for r in marks if r["day"][5:7] == m], True)
                for m in ("05", "06")
            },
            "decision": score(test, False),
            "posted": score([r for r in test if r["posted"]], False),
            "unobserved": score([r for r in test if not r["posted"]], False),
        }
    )


def evaluate():
    manifest = json.loads((OUT / "manifest.json").read_bytes())
    for group in ("inputs", "outputs"):
        for path, sha in manifest[group].items():
            checksum(Path(path), sha)
    ref = json.loads(study.RUN.read_bytes())
    checksum(study.RUN.with_name("tbquotes.json"), ref["quote_audit"])
    clock = json.loads(lineupclock.CLOCK.read_bytes())
    with threadpool_limits(limits=1):
        results = baseball()
        prices, paired_rows = market(ref, clock)
    test = results["pooled"]["comparisons"]
    p = prices["test"]["differences"]
    tests = {
        "mixture": test["mixture_vs_control"],
        "oracle": test["oracle_vs_mixture"],
        "baseline": p["baseline"],
        "market": p["market"],
    }
    report = study.rounded(
        {
            "protocol": fetch.checksum(opportunity.PROTOCOL),
            "h17": fetch.checksum(study.RUN),
            "clock": fetch.checksum(lineupclock.CLOCK),
            "baseball": results,
            "market": prices,
            "holm": scoring.holm(tests),
        }
    )
    save(OUT / "report.json", report)
    save(OUT / "response.json", price_response(paired_rows))
    print(
        json.dumps(
            {
                "contrasts": tests,
                "holm": report["holm"],
                "economics": prices["economics"]["revised"],
            },
            indent=2,
        )
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["run", "train", "evaluate", "verify"])
    args = parser.parse_args()
    if args.action in ("run", "train"):
        opportunity.train()
    if args.action == "run":
        rows = map(json.loads, (H17 / "quotes.jsonl").read_text().splitlines())
        save(lineupclock.CLOCK, lineupclock.annotations(rows))
    if args.action != "train":
        report = evaluate()
        if args.action == "verify":
            if report != json.loads(RUN.read_bytes()):
                raise ValueError("H18 differs from saved results")
            if json.loads((OUT / "response.json").read_bytes()) != json.loads(
                RUN.with_name("h18-response.json").read_bytes()
            ):
                raise ValueError(
                    "Exploratory lineup response differs from saved results"
                )
            print(
                "Reproduced H18 forecasts, comparison scores, replay and separate response diagnostic."
            )


if __name__ == "__main__":
    main()
