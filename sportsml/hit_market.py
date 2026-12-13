"""H19. Historical, leave-DraftKings-out hit prices against a fixed bases panel."""

import argparse
import json
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from statistics import median

import duckdb
import numpy as np
from scipy.special import expit, logit
from threadpoolctl import threadpool_limits

from . import fetch, hit_model, lineup_study, props, scoring, study, tbmarket, tbquotes
from .contracts import devig
from .hit_model import H17, OUT
from .opportunity import checksum
from .studydata import save

RUN = Path("research/runs/h19.json")
PEERS = tuple(b for b in tbquotes.SMART if b != "draftkings")
VARIANTS = ("primary", "strict", "two")


def ticks(db, rows):
    """Input relation prices. Outcomes and grades are never projected here."""

    def stamp(value):
        t = datetime.fromisoformat(value)
        if t.tzinfo is None:
            raise ValueError("Ambiguous clock")
        return t.astimezone(UTC).replace(tzinfo=None)

    keys = [
        (r["id"], r["event"], r["name"], stamp(r["start"]), stamp(r["at"]))
        for r in rows
    ]
    if len(set(k[0] for k in keys)) != len(keys):
        raise ValueError("Duplicate decisions")
    db.execute(
        """CREATE TEMP TABLE decisions AS
        SELECT unnest(?) AS id, unnest(?) AS event, unnest(?) AS pname,
               unnest(?) AS listed, unnest(?) AS decision""",
        list(zip(*keys, strict=True)),
    )
    updates = db.sql(f"""
        WITH ticks AS (
            SELECT id, book, ts, decision, listed, min(start_time) AS first_start,
                   max(start_time) AS last_start, count(start_time) AS starts, count(*) AS n,
                   min(odds) FILTER (side='over') AS op, min(odds) FILTER (side='under') AS up
            FROM prices p JOIN decisions d ON p.game_id=d.event AND p.player=d.pname
            WHERE p.market='player hits' AND p.line=0.5 AND p.book IN {PEERS}
              AND ts+INTERVAL 1 MINUTE BETWEEN decision-INTERVAL 5 MINUTE AND decision
            GROUP BY ALL
        )
        SELECT id, book, date_diff('minute', ts, decision)-1 AS age, op, up,
               CASE WHEN date_trunc('minute',ts)<>ts THEN 'clock'
                    WHEN starts<>n OR first_start<>listed OR last_start<>listed THEN 'schedule'
                    WHEN n<2 THEN 'single'
                    WHEN n>2 THEN 'duplicate'
                    WHEN op IS NULL OR up IS NULL THEN 'incomplete'
                    WHEN NOT (isfinite(op) AND isfinite(up) AND op>1.02 AND up>1.02) THEN 'odds'
                    WHEN 1/op+1/up NOT BETWEEN 1 AND 1.20 THEN 'margin'
                    ELSE 'valid' END AS reason,
               CASE WHEN starts=n AND first_start=last_start
                    THEN abs(epoch(first_start-listed)) END AS schedule_gap
        FROM ticks ORDER BY id, book, ts
    """).fetchall()
    quotes = {
        key: {"primary": {}, "strict": {}, "latest": {}, "gap_seconds": {}}
        for key, *_ in keys
    }
    for key, book, age, op, up, reason, gap in updates:
        # Even a one-sided or inconsistent update supersedes the prior pair.
        quotes[key]["latest"][book] = reason
        quotes[key]["gap_seconds"][book] = gap
        pair = (
            dict(age=age, odds=[op, up], q=devig([op, up])[0])
            if reason == "valid"
            else None
        )
        quotes[key]["primary"][book] = pair
        if age > 0:
            quotes[key]["strict"][book] = pair
    return quotes


def panel(ref):
    path = H17 / "frozen.jsonl"
    checksum(path, ref["pricing"]["frozen_sha256"])
    frozen = list(map(json.loads, path.read_text().splitlines()))
    with np.load(OUT / "forecast-2026.npz") as pred:
        np.testing.assert_array_equal(pred["ids"], [r["id"] for r in frozen])
        rows = [
            dict(r, h=h, d=d)
            for r, (h, d) in zip(frozen, pred["calibrated"], strict=True)
            if r["source"] == "smart"
            and "2026-03-01" <= r["day"] <= "2026-06-30"
            and r["day"] != "2026-04-30"
        ]
    files = []
    for name, sha in props.SHA.items():
        path = props.OUT / name.replace("/", "-")
        checksum(path, sha)
        files.append(str(path))
    with duckdb.connect(config={"threads": 3}) as db:
        db.execute("SET TimeZone='UTC'")
        db.execute("SET enable_progress_bar=false")
        db.read_parquet(files).create_view("prices")
        quotes = ticks(db, rows)
    for r in rows:
        r["hits"] = quotes[r["id"]]
    return rows


def consensus(r, variant):
    peers = r["hits"]["primary" if variant == "two" else variant]
    valid = [v["q"] for v in peers.values() if v]
    if len(valid) >= (2 if variant == "two" else 1):
        return median(valid)
    return None


def signal(r, q):
    return logit(q * r["d"]) - logit(r["h"] * r["d"])


def fit(train, variant):
    covered = [(r, consensus(r, variant)) for r in train if r["status"] == "graded"]
    pairs = [(r, q) for r, q in covered if q is not None]
    y = np.array([r["bases"] >= 2 for r, _ in pairs])
    if not pairs:
        raise ValueError("No covered development grades")
    offset = logit([r["baseline"] for r, _ in pairs])
    # residual() scales its second column by 0.25. Return coefficients in raw logit units.
    scale = 0.35 / tbmarket.SCALE[1]
    x = np.column_stack((np.ones(len(y)), [signal(r, q) * scale for r, q in pairs]))
    (control,) = tbmarket.residual(x[:, :1], y, offset)
    a, b = tbmarket.residual(x, y, offset)
    return dict(graded=len(y), control=control, intercept=a, slope=b * scale)


def decision(p, odds):
    ev = [p * odds[0] - 1, (1 - p) * odds[1] - 1]
    side = int(ev[1] > ev[0])
    return dict(edge=ev[side], intent=side if ev[side] >= 0.01 else None)


def adjust(r, variant, model):
    q = consensus(r, variant)
    p = control = r["baseline"]
    if q is not None:
        control = expit(logit(p) + model["control"])
        p = expit(logit(p) + model["intercept"] + model["slope"] * signal(r, q))
    return dict(q=q, control=control, adjusted=p, **decision(p, r["odds"]))


def replay():
    ref = json.loads(study.RUN.read_bytes())
    previous = json.loads(lineup_study.RUN.read_bytes())["market"]
    rows = panel(ref)
    early = {r["id"] for r in rows if r["day"] < "2026-04-30"}
    grades, restored = lineup_study.grades(early, ref)
    train = [dict(r, **grades[r["id"]]) for r in rows if r["id"] in early]
    baseline = tbmarket.fit(train)
    if study.rounded(baseline) != previous["training"]["baseline"]:
        raise ValueError("H18 price model mismatch")
    for r in train:
        r["baseline"] = tbmarket.decide(r, baseline)["forecasts"]["full"]
    models = {k: fit(train, k) for k in VARIANTS}
    test = [r for r in rows if r["id"] not in early]
    for r in test:
        r.update(tbmarket.decide(r, baseline))
        r["baseline"] = r["forecasts"]["full"]
        for k in VARIANTS:
            r[k] = adjust(r, k, models[k])
    digest = tbmarket.write_rows(OUT / "decisions.jsonl", test)
    labels, added = lineup_study.grades({r["id"] for r in test}, ref)
    checksum(OUT / "decisions.jsonl", digest)
    for r in test:
        r.update(labels[r["id"]])
    if study.rounded(tbmarket.economics(test)) != previous["economics"]["baseline"]:
        raise ValueError("H18 execution mismatch")
    return dict(
        decisions_sha256=digest,
        restored_training=len(restored),
        coverage_audit={"development": coverage(train), "test": coverage(test)},
        restored_test=len(added),
        training=dict(candidates=len(train), graded=baseline["trained"], fits=models),
        test={k: evaluate(test, k) for k in VARIANTS},
        months={
            m: evaluate([r for r in test if r["day"][5:7] == m], "primary")
            for m in ("05", "06")
        },
    )


def coverage(rows):
    """Descriptive follow-up only. A tick at one side is evidence of an update, not a pair."""
    books = {
        b: dict(Counter(r["hits"]["latest"].get(b, "absent") for r in rows))
        for b in PEERS
    }
    covered_days = {r["day"] for r in rows if consensus(r, "primary") is not None}
    by_day = {}
    for r in rows:
        group = (
            "covered"
            if consensus(r, "primary") is not None
            else ("uncovered_same_dates" if r["day"] in covered_days else "other_dates")
        )
        if r["status"] == "graded":
            by_day.setdefault(group, []).append(r)
    groups = {}
    for k, sample in by_day.items():
        groups[k] = dict(
            graded=len(sample),
            dates=len({r["day"] for r in sample}),
            games=len({r["gid"] for r in sample}),
            observed=float(np.mean([r["bases"] >= 2 for r in sample])),
            raw=float(np.mean([devig(r["odds"])[0] for r in sample])),
            baseline=float(np.mean([r["baseline"] for r in sample])),
        )
    gaps = Counter()
    for r in rows:
        for b, reason in r["hits"]["latest"].items():
            if reason == "schedule":
                sec = r["hits"]["gap_seconds"][b]
                key = (
                    "inconsistent_or_missing"
                    if sec is None
                    else (
                        "up_to_minute"
                        if sec <= 60
                        else "up_to_five"
                        if sec <= 300
                        else "over_five"
                    )
                )
                gaps[key] += 1
    # Descriptive sensitivity to game selection. Give each mixed game equal weight.
    by_game = {}
    for k in ("covered", "uncovered_same_dates"):
        for r in by_day.get(k, []):
            err = int(r["bases"] >= 2) - devig(r["odds"])[0]
            by_game.setdefault(r["gid"], {}).setdefault(k, []).append(err)
    contrast = [
        np.mean(g["covered"]) - np.mean(g["uncovered_same_dates"])
        for g in by_game.values()
        if len(g) == 2
    ]
    return dict(
        books=books,
        groups=groups,
        schedule_gaps=dict(gaps),
        mixed_games=len(contrast),
        matched_raw_error_gap=float(np.mean(contrast)) if contrast else None,
    )


def economics(rows):
    out = tbmarket.economics(rows)
    revisions = []
    for r in rows:
        side = r["intent"]
        if side is not None and r["delay"] is not None:
            p = (r["edge"] + 1) / r["odds"][side]
            revisions.append(p * (r["delay"][side] - r["odds"][side]))
    out.update(
        missing_repeat=out["intentions"] - len(revisions),
        worsened=len(revisions) - out["survived"],
        mean_ev_revision=float(np.mean(revisions)) if revisions else None,
    )
    return out


def movement(rows):
    changes = [
        np.sign(signal(r, r["q"])) * (devig(r["delay"])[0] - r["forecasts"]["raw"])
        for r in rows
        if r["delay"]
    ]
    return dict(
        repeated=len(changes),
        missing=len(rows) - len(changes),
        aligned=sum(int(d > 0) for d in changes),
        opposite=sum(int(d < 0) for d in changes),
        mean_signed_move=float(np.mean(changes)) if changes else None,
    )


def evaluate(test, variant):
    rows = [dict(r, **r[variant]) for r in test]
    covered = [r for r in rows if r["q"] is not None]
    book = "primary" if variant == "two" else variant
    observed = [r["hits"][book] for r in rows]
    grades = [r for r in rows if r["status"] == "graded"]
    days = np.array([date.fromisoformat(r["day"]).toordinal() for r in grades])
    bases = np.array([min(2, r["bases"]) for r in grades])
    y = bases == 2
    ix = np.array([r["q"] is not None for r in grades])
    h, d, q = (
        np.array([r[k] for r in grades if r["q"] is not None]) for k in ("h", "d", "q")
    )
    hd, qd = hit_model.mass(h, d), hit_model.mass(q, d)
    p = {
        k: np.array([r[k] for r in grades]) for k in ("baseline", "control", "adjusted")
    }
    for k in ("raw", "market"):
        p[k] = np.array([r["forecasts"][k] for r in grades])
    differences = {
        f"adjusted_vs_{k}": scoring.paired(
            days, scoring.loss(y, p["adjusted"]) - scoring.loss(y, p[k])
        )
        for k in ("baseline", "control", "market", "raw")
    }
    for key, a, b in (
        ("qd_vs_hd", qd[:, 2], hd[:, 2]),
        ("qd_vs_raw", qd[:, 2], p["raw"][ix]),
        ("q_vs_h", q, h),
    ):
        target = (bases[ix] > 0) if key == "q_vs_h" else y[ix]
        differences[key] = scoring.paired(
            days[ix], scoring.loss(target, a) - scoring.loss(target, b)
        )
    return dict(
        candidates=len(rows),
        grades=dict(Counter(r["status"] for r in rows)),
        covered=len(covered),
        covered_grades=dict(Counter(r["status"] for r in covered)),
        peer_counts=dict(
            Counter(
                str(sum(v is not None for v in peers.values())) for peers in observed
            )
        ),
        invalid_latest=sum(v is None for peers in observed for v in peers.values()),
        contributing_books=dict(
            Counter(b for r in covered for b, v in r["hits"][book].items() if v)
        ),
        ages=dict(
            Counter(
                str(v["age"]) for r in covered for v in r["hits"][book].values() if v
            )
        ),
        differences=differences,
        scores={k: scoring.scores(y, v) for k, v in p.items()},
        matched={
            **{k: scoring.scores(y[ix], v[ix]) for k, v in p.items()},
            "hd": scoring.distribution(bases[ix], hd),
            "qd": scoring.distribution(bases[ix], qd),
            "h": scoring.scores(bases[ix] > 0, h),
            "q": scoring.scores(bases[ix] > 0, q),
            "d": scoring.scores(y[ix][bases[ix] > 0], d[bases[ix] > 0]),
        },
        mean_abs_edit=float(np.mean(abs(p["adjusted"] - p["baseline"]))),
        changed_predictions=sum(int(r["adjusted"] != r["baseline"]) for r in rows),
        changed_intents=sum(
            a["intent"] != b["intent"] for a, b in zip(test, rows, strict=True)
        ),
        movement=movement(covered),
        economics=dict(baseline=economics(test), adjusted=economics(rows)),
    )


def report():
    with threadpool_limits(limits=1):
        baseball = hit_model.validation()
        market = replay()
    diffs = market["test"]["primary"]["differences"]
    family = {
        k: diffs[k] for k in ("qd_vs_hd", "adjusted_vs_control", "adjusted_vs_baseline")
    }
    family["calibrated_vs_stack"] = baseball["pooled"]["versus"]["stack"]
    return study.rounded(
        dict(
            protocol=fetch.checksum(hit_model.PROTOCOL),
            h18=fetch.checksum(lineup_study.RUN),
            h17=fetch.checksum(study.RUN),
            props=props.REV,
            baseball=baseball,
            market=market,
            holm=scoring.holm(family),
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["run", "verify"])
    args = parser.parse_args()
    if args.action == "run":
        hit_model.train()
    result = report()
    if args.action == "verify":
        if json.loads(RUN.read_bytes()) != result:
            raise ValueError("H19 differs from saved research snapshot")
        print("H19 verified")
    else:
        save(OUT / "report.json", result)
        print(OUT / "report.json")


if __name__ == "__main__":
    main()
