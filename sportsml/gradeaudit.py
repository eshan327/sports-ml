"""H17 exploratory attribution. Diagnose frozen grades, isolate the optional refit.

.venv/bin/python -m sportsml.gradeaudit
"""

import json
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from math import fsum, isclose
from statistics import fmean

import duckdb
import numpy as np

from . import tbquotes
from .contracts import devig
from .fetch import checksum
from .scoring import loss
from .studydata import OUT, save
from .tbmarket import economics, fill

PAIRS = (("baseball", "raw"), ("full", "raw"), ("full", "market"))
LEDGER = OUT / "ledger.jsonl"


def checked(rows):
    assert len({r["id"] for r in rows}) == len(rows)
    assert len({(r["gid"], r["player"]) for r in rows}) == len(rows)
    for r in rows:
        assert r["baseball"] == r["forecasts"]["baseball"]
        assert r["forecasts"]["raw"] == devig(r["odds"])[0]
        assert (r["status"] == "graded") == (r["bases"] is not None)
        assert (r["intent"] is None) == (r["edge"] < 0.01)
        if r["source"] == "september":
            assert r["delay"] is None
        if r["intent"] is not None:
            i = r["intent"]
            p = r["forecasts"]["full"]
            assert isclose(r["edge"], (p, 1 - p)[i] * r["odds"][i] - 1)
    return rows


def gaps(rows, y=None):
    if y is None:
        y = [r["bases"] >= 2 for r in rows]
    err = {
        k: loss(np.asarray(y), np.array([r["forecasts"][k] for r in rows]))
        for k in ("baseball", "raw", "market", "full")
    }
    return np.column_stack([err[a] - err[b] for a, b in PAIRS])


def is_graded(r):
    return r["status"] == "graded"


def regrade_bounds(rows):
    """Sharp min/max mean under over, under or exclusion for every unresolved grade."""
    known = [r for r in rows if is_graded(r)]
    missing = [r for r in rows if r["status"] not in ("graded", "void")]
    if not known:
        return None
    fixed = gaps(known).sum(axis=0)
    choices = np.stack([gaps(missing, False), gaps(missing, True)])

    def extreme(j, direction):
        # At a fixed number k of added outcomes the extremal mean takes the
        # k smallest signed deltas. Include k=0 and optimize over k as well.
        deltas = np.sort((choices[:, :, j] * direction).min(axis=0))
        sums = fixed[j] * direction + np.r_[0.0, np.cumsum(deltas)]
        return direction * float((sums / (len(known) + np.arange(len(sums)))).min())

    return [[extreme(j, 1), extreme(j, -1)] for j in range(len(PAIRS))]


def score(rows):
    ok = [r for r in rows if is_graded(r)]
    assert len(rows) > 0
    out = {
        "n": len(rows),
        "graded": len(ok),
        "q": fmean(r["forecasts"]["raw"] for r in rows),
        "baseball": fmean(r["baseball"] for r in rows),
    }
    if ok:
        out.update(
            gap=gaps(ok).mean(axis=0).tolist(),
            actual=fmean(r["bases"] >= 2 for r in ok),
            q_graded=fmean(r["forecasts"]["raw"] for r in ok),
            baseball_graded=fmean(r["baseball"] for r in ok),
        )
    return out


def weighted(ok):
    by_player = defaultdict(list)
    for r, d in zip(ok, gaps(ok), strict=True):
        by_player[r["player"]].append(d)
    counts = np.array([len(v) for v in by_player.values()])
    sums = np.array([np.sum(v, axis=0) for v in by_player.values()])
    dropped = (sums.sum(axis=0) - sums) / (len(ok) - counts[:, None])
    return {
        "unique": len(counts),
        "max_rows": int(counts.max()),
        "at_least_two": int(sum(counts >= 2)),
        "equal_player_gap": (sums / counts[:, None]).mean(axis=0).tolist(),
        "leave_one_player_out_gap": np.array(
            [dropped.min(axis=0), dropped.max(axis=0)]
        ).T.tolist(),
    }


def transactions(rows):
    """Counterfactual at requested prices. No later payout is substituted."""
    ok = [r for r in rows if is_graded(r)]
    missing = [r for r in rows if r["status"] not in ("graded", "void")]
    net = fsum(
        r["odds"][r["intent"]] * int((r["bases"] >= 2) == (r["intent"] == 0)) - 1
        for r in ok
    )
    return {
        "n": len(rows),
        "graded": len(ok),
        "void": sum(r["status"] == "void" for r in rows),
        "unresolved": len(missing),
        "expected": fsum(r["edge"] for r in ok),
        "net": net,
        "bounds": [
            net - len(missing),
            net + fsum(r["odds"][r["intent"]] - 1 for r in missing),
        ],
    }


def cash(rows):
    intents = [r for r in rows if r["intent"] is not None]
    results = {}
    for s, side in [(None, "both"), (0, "over"), (1, "under")]:
        a = [r for r in intents if s is None or r["intent"] == s]
        b = [r for r in a if fill(r)]
        out = results[side] = {"instant": transactions(a), "delayed": transactions(b)}
        if s is None:
            out["unobserved"] = transactions([r for r in a if r["delay"] is None])
            out["worse"] = transactions([r for r in a if r["delay"] and not fill(r)])
            assert isclose(
                out["instant"]["net"],
                sum(out[k]["net"] for k in ("delayed", "unobserved", "worse")),
                abs_tol=1e-10,
            )
            primary = economics(rows)
            assert isclose(primary["net"], out["delayed"]["net"], abs_tol=1e-10)
            assert primary["graded"] == out["delayed"]["graded"]
    return results


def movement(rows):
    observed = [r for r in rows if r["delay"]]
    dq = np.array([devig(r["delay"])[0] - r["forecasts"]["raw"] for r in observed])
    signs = np.where(abs(dq) <= 1e-12, 0, np.sign(dq))
    out = {
        "up": int(sum(signs > 0)),
        "flat": int(sum(signs == 0)),
        "down": int(sum(signs < 0)),
    }
    for m in ("baseball", "full", "market"):
        distance = np.array(
            [r["forecasts"][m] - r["forecasts"]["raw"] for r in observed]
        )
        side = np.sign(distance)
        ix = side * signs != 0
        toward = side * signs > 0
        out[m] = {
            "toward": int(sum(toward)),
            "away": int(sum(side * signs < 0)),
            "mean_signed_change": float(np.mean(dq * side)),
            "closer_after_move": int(sum(ix & (abs(distance - dq) < abs(distance)))),
        }
    return out


def sample(rows, low, high, trained):
    ok = [r for r in rows if is_graded(r)]
    out = {
        "score": score(rows),
        "status": dict(Counter(r["status"] for r in rows)),
        "grade_bounds": regrade_bounds(rows),
        "players": weighted(ok),
    }

    def q(r):
        return r["forecasts"]["raw"]

    buckets = {
        "low": lambda r: q(r) <= low,
        "middle": lambda r: low < q(r) < high,
        "high": lambda r: q(r) >= high,
        "seen": lambda r: r["player"] in trained,
        "unseen": lambda r: r["player"] not in trained,
        "favors_over": lambda r: r["baseball"] > q(r),
        "favors_under": lambda r: r["baseball"] <= q(r),
    }
    if rows[0]["source"] == "smart":
        buckets.update(
            repeat=lambda r: bool(r["delay"]), no_repeat=lambda r: not r["delay"]
        )
        out.update(execution=cash(rows), direction=movement(rows))
    for k, fn in buckets.items():
        group = [r for r in rows if fn(r)]
        if group:
            out[k] = score(group)
            if k in ("low", "middle", "high"):
                out[k]["gap_contribution"] = (
                    gaps([r for r in group if is_graded(r)]).sum(axis=0) / len(ok)
                ).tolist()
        else:
            out[k] = {"n": 0}
    np.testing.assert_allclose(
        sum(np.array(out[k]["gap_contribution"]) for k in ("low", "middle", "high")),
        out["score"]["gap"],
    )
    return out


def round_values(x):
    if isinstance(x, float):
        return round(x, 8)
    if isinstance(x, list):
        return [round_values(v) for v in x]
    if isinstance(x, dict):
        return {k: round_values(v) for k, v in x.items()}
    return x


def refit_check(develop, test, september, bases):
    """What if grade agreement also selected the training set? Never update P02."""
    from .tbmarket import decide, fit

    past, _ = regrade(develop, bases)
    if max(r["day"] for r in past) >= "2026-04-30" or any(
        r["day"] < "2026-05-01" for r in test + september
    ):
        raise ValueError("training embargo")
    model = fit(past)

    def block(r):
        return (date.fromisoformat(r["day"]) - date(2026, 1, 1)).days // 7

    # Sensitivity of the *fitted* probability to a single development week.
    # These are deletions, not a source of new trades or an inferential interval.
    leave_one = [
        fit([r for r in past if block(r) != week])
        for week in sorted(set(map(block, past)))
    ]
    answer = dict(
        n=model["trained"],
        baseball_weight=model["full"][-1],
        deletion_weights=[m["full"][-1] for m in leave_one],
    )
    for label, rows in (("test", test), ("september", september)):
        selected, _ = regrade(rows, bases)
        predicted = [dict(r, **decide(r, model)) for r in selected]
        ok = [r for r in predicted if is_graded(r)]
        weekly = np.array(
            [[decide(r, m)["forecasts"]["full"] for r in rows] for m in leave_one]
        )
        changes = np.ptp(weekly, axis=0)
        result = dict(
            graded=len(ok),
            weekly_range_median=float(np.median(changes)),
            weekly_range_p90=float(np.quantile(changes, 0.9)),
            log_loss={
                k: float(
                    loss(
                        [r["bases"] >= 2 for r in ok], [r["forecasts"][k] for r in ok]
                    ).mean()
                )
                for k in ("raw", "market", "recal", "full")
            },
        )
        if label == "test":
            result["economics"] = economics(predicted)
            result["original_intent_stability"] = [
                sum(decide(r, m)["intent"] == r["intent"] for m in leave_one)
                for r in rows
                if r["intent"] is not None
            ]
        answer[label] = result
    return answer


def regrade(rows, bases):
    """On copies only, waive provider agreement after all other checks.

    settle() reports conflicting_result and missing_result only after it checks
    the scheduled game, club, opponent, starter, PA count and both price legs.
    """
    selected = []
    added = []
    for r in rows:
        if r["status"] in ("graded", "conflicting_result", "missing_result"):
            same_day = bases[r["player"], date.fromisoformat(r["day"])]
            [today] = [tb for gid, tb in same_day if gid == r["gid"]]
            if r["status"] == "graded":
                if r["bases"] != today:
                    raise ValueError(
                        "Retrosheet vintage no longer reproduces frozen grades"
                    )
            else:
                r = dict(r, status="graded", bases=today)
                added.append(r)
        selected.append(r)
    return selected, added


def panel_sensitivity(rows, bases):
    selected, added = regrade(rows, bases)
    graded = [r for r in selected if is_graded(r)]
    y = np.asarray([r["bases"] >= 2 for r in graded])
    methods = ("raw", "peer", "recal", "market", "baseball", "full")
    scores = {
        k: float(loss(y, [r["forecasts"][k] for r in graded]).mean()) for k in methods
    }
    result = {
        "summary": score(selected),
        "log_loss": scores,
        "added": score(added) if added else {"n": 0},
        "games": len({r["gid"] for r in graded}),
        "players": len({r["player"] for r in graded}),
    }
    if rows[0]["source"] == "smart":
        result.update(
            delayed=economics(selected),
            instant=transactions([r for r in selected if r["intent"] is not None]),
        )
        for roll, name in [(True, "next_utc"), (False, "same_utc")]:
            result[name] = score([r for r in selected if rollover(r) == roll])
    return result


def utc(s):
    return datetime.fromisoformat(s).astimezone(UTC).replace(tzinfo=None)


def rollover(row):
    return utc(row["start"]).date().isoformat() != row["day"]


def date_audit(rows, sept):
    """Check adjacent dates for diagnosis only. Grade the sensitivity on matched IDs."""
    with duckdb.connect(config={"threads": 3}) as db:
        db.execute("SET enable_progress_bar=false")
        tbquotes.sources(db)
        db.sql(
            "CREATE TEMP TABLE frozen(decision VARCHAR, src VARCHAR, event_id VARCHAR, native_id VARCHAR, pname VARCHAR, listed TIMESTAMP, observed TIMESTAMP)"
        )
        db.executemany(
            "INSERT INTO frozen VALUES (?,?,?,?,?,?,?)",
            [
                (
                    r["id"],
                    r["source"],
                    r["event"],
                    r["native"],
                    r["name"],
                    utc(r["start"]),
                    utc(r["at"]),
                )
                for r in rows
            ],
        )
        labels = tbquotes.provider_grades(db)
        bases = defaultdict(list)
        for pid, gid, day, tb in db.sql("""SELECT player_id,game_id,game_date::DATE,
                     hits+doubles+2*triples+3*home_runs FROM panel WHERE season=2026""").fetchall():
            bases[pid, day].append((gid, tb))
    out = {}
    for period, subset in [
        ("development", [r for r in rows if r["day"] < "2026-04-30"]),
        ("test", [r for r in rows if r["day"] >= "2026-05-01"]),
    ]:
        part = out[period] = {}
        for roll in [False, True]:
            group = [r for r in subset if rollover(r) == roll]
            part["next_utc" if roll else "same_utc"] = dict(
                status=dict(Counter(r["status"] for r in group)),
                intentions=sum(r["intent"] is not None for r in group),
                **(score(group) if period == "test" else {"n": len(group)}),
            )
        for key in ("conflicting_result", "missing_result"):
            group = [r for r in subset if r["status"] == key]
            stats = Counter(n=len(group), games=len({r["gid"] for r in group}))
            for r in group:
                p, day = r["player"], date.fromisoformat(r["day"])
                [today] = [tb for gid, tb in bases[p, day] if gid == r["gid"]]
                [value] = {v for _, v, _ in labels[r["id"]]}
                if len(labels[r["id"]]) != 2:
                    raise ValueError("Expected both legs of the original quote")
                if key == "conflicting_result":
                    assert value is not None and today != value
                    stats["opposite_side"] += int((value >= 2) != (today >= 2))
                    stats["provider_over"] += int(value >= 2)
                else:
                    assert value is None
                stats["panel_over"] += int(today >= 2)
                for sign, field in [(-1, "prior"), (1, "next")]:
                    candidate = bases[p, day + timedelta(days=sign)]
                    if len(candidate) == 1:
                        stats[field + "_unique"] += 1
                        if value is not None:
                            stats[field + "_match"] += int(candidate[0][1] == value)
            part[key] = dict(stats)
    test = [r for r in rows if r["day"] >= "2026-05-01"]
    return out, {
        "training_sensitivity": refit_check(
            [r for r in rows if r["day"] < "2026-04-30"], test, sept, bases
        ),
        "test": panel_sensitivity(test, bases),
        "september": panel_sensitivity(sept, bases),
    }


def run():
    """Return exploratory aggregates without changing any H17 inputs or primary grades."""
    digest = checksum(LEDGER)
    if digest != json.loads((OUT / "pricing.json").read_text())["ledger_sha256"]:
        raise ValueError("H17 price ledger changed after evaluation")
    rows = checked([json.loads(line) for line in LEDGER.read_text().splitlines()])
    develop = [r for r in rows if r["source"] == "smart" and r["day"] < "2026-04-30"]
    limits = np.quantile(
        [r["forecasts"]["raw"] for r in develop], [0.10, 0.90]
    ).tolist()
    trained = {r["player"] for r in develop if is_graded(r)}
    test = [
        r
        for r in rows
        if r["source"] == "smart" and "2026-05-01" <= r["day"] < "2026-07-01"
    ]
    sept = [r for r in rows if r["source"] == "september"]
    audit, panel = date_audit(develop + test, sept)
    out = {
        "date_audit": audit,
        "retrosheet_only": panel,
        "ledger_sha256": digest,
        "tail_cutoffs": limits,
        "training_rows": len(develop),
        "gap_order": [f"{a} minus {b}" for a, b in PAIRS],
        "test": sample(test, *limits, trained),
        "september": sample(sept, *limits, trained),
    }
    if digest != checksum(LEDGER):
        raise ValueError("H17 price ledger changed during diagnosis")
    return round_values(out)


if __name__ == "__main__":
    save(OUT / "diagnosis.json", run())
