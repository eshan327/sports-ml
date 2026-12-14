"""H23 / P04. Secondary forecasts from frozen P02 rows with a fixed grade clock."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, time, timedelta
import json
import math
from pathlib import Path
import sqlite3

from . import capture, fetch, paper, study

EXPERTS = ("raw", "market", "full", "baseball")
PAIRS = (("full", "raw"), ("adaptive", "raw"), ("adaptive", "equal"))
LAG = 3
OUT = Path("data/online")
RUN = Path("research/runs/h23.json")
DESIGN = Path("research/protocol-v25.md")


def deadline(day):
    return datetime.combine(
        date.fromisoformat(day) + timedelta(days=LAG), time(9), capture.EAST
    )


def interval(stats):
    """Two-sided normal mixture of Hoeffding supermartingales within nonoverlapping streams."""
    n = sum(v["n"] for v in stats)
    if not n:
        return {"dates": 0}
    rho, error = 0.01, 0.05 / (LAG * len(PAIRS))

    def width(s):
        if not s["v"]:
            return 0.0
        return math.sqrt(
            (rho + s["v"]) * (2 * math.log(1 / error) + math.log1p(s["v"] / rho))
        )

    center = sum(s["sum"] for s in stats) / n
    # Clip each conditional mean sum to its known prediction-time support.
    lo = sum(max(s["lo"], s["sum"] - width(s)) for s in stats) / n
    hi = sum(min(s["hi"], s["sum"] + width(s)) for s in stats) / n
    return dict(dates=n, mean_saved=center, cs95=[lo, hi], streams=stats)


class Monitor:
    def __init__(self):
        self.loss = dict.fromkeys(EXPERTS, 0.0)
        self.graded_days = 0
        self.graded = 0
        self.dates = 0
        self.scores = {
            pair: [dict(sum=0.0, lo=0.0, hi=0.0, v=0.0, n=0) for _ in range(LAG)]
            for pair in PAIRS
        }

    def ready(self):
        return self.graded_days >= 30 and self.graded >= 100

    def weights(self):
        best = min(self.loss.values())
        w = {
            k: math.exp(-8 * (l - best)) if self.ready() else 1.0
            for k, l in self.loss.items()
        }
        return {k: v / sum(w.values()) for k, v in w.items()}

    def forecast(self, rows):
        w = self.weights()
        preds = []
        for r in rows:
            p = {k: r["forecasts"][k] for k in EXPERTS}
            if not all(0 <= x <= 1 for x in p.values()):
                raise ValueError("Invalid expert probability")
            p.update(
                equal=sum(p.values()) / len(p), adaptive=sum(w[k] * p[k] for k in w)
            )
            preds.append(dict(id=r["id"], day=r["day"], p=p))
        return dict(weights=w, adaptive=self.ready(), rows=preds)

    def update(self, day, frozen, outcomes):
        rows = frozen["rows"]
        n = len(rows)
        if not n:
            return
        self.dates += 1
        loss = Counter()
        count = 0
        for r in rows:
            label = outcomes.get(r["id"], {})
            if label.get("status") == "graded":
                y = int(label["bases"] >= 2)
                count += 1
                for k, p in r["p"].items():
                    loss[k] += (p - y) ** 2 / n
        self.graded += count
        self.graded_days += int(count > 0)
        for k in EXPERTS:
            self.loss[k] += loss[k]
        for (a, b), streams in self.scores.items():
            s = streams[date.fromisoformat(day).toordinal() % LAG]
            lo = hi = 0.0
            for r in rows:
                p, q = r["p"][a], r["p"][b]
                ends = (q * q - p * p, (1 - q) ** 2 - (1 - p) ** 2)
                lo += min(ends) / n
                hi += max(ends) / n
            s["v"] += ((hi - lo) / 2) ** 2
            s["sum"] += loss[b] - loss[a]
            s["lo"] += lo
            s["hi"] += hi
            s["n"] += 1


def stream(batches, outcomes, asof):
    """Freeze a whole slate before feedback. Expose labels only on their scheduled date."""
    past = Monitor()
    forecasts = {}
    pending = []
    seen = set()
    counts = Counter()

    def mature(cutoff):
        while pending and deadline(pending[0]) <= cutoff:
            day = pending.pop(0)
            pred = forecasts[day]
            past.update(day, pred, outcomes)
            counts.update(
                outcomes.get(r["id"], {}).get("status", "pending") for r in pred["rows"]
            )

    for day in sorted(batches):
        rows = batches[day]
        if not rows:
            continue
        moment = datetime.combine(date.fromisoformat(day), time(18), capture.EAST)
        if moment > asof:
            continue
        mature(moment)
        for r in rows:
            if r["day"] != day or r["id"] in seen:
                raise ValueError("Conflicting forecast ID or slate")
            seen.add(r["id"])
        forecasts[day] = past.forecast(rows)
        pending.append(day)
    mature(asof)
    return forecasts, dict(
        state="awaiting_observations"
        if not forecasts
        else ("learning" if past.ready() else "warmup"),
        issued=len(seen),
        dates=len(forecasts),
        mature_dates=past.dates,
        graded_dates=past.graded_days,
        status=dict(counts),
        pending_dates=len(pending),
        adaptive_dates=sum(row["adaptive"] for row in forecasts.values()),
        next_weights=past.weights(),
        comparisons={a + "_vs_" + b: interval(s) for (a, b), s in past.scores.items()},
    )


def prospective(db, version, now):
    batches = {}
    days = {}
    latest = {}
    later = 0
    if db is not None and paper.exists(db):
        for b in paper.batches(db):
            if b["role"] != "initial" or capture.parse(b["created"]) > now:
                continue
            slot = capture.parse(b["slot"])
            if (
                b["version"] != version
                or slot.astimezone(capture.EAST).strftime("%Y-%m-%d %H:%M")
                != b["day"] + " 18:00"
                or not slot
                <= capture.parse(b["received"])
                <= capture.parse(b["created"])
                < slot + paper.MIN
            ):
                raise ValueError("Unexpected forecast version or clock")
            batches[b["day"]] = b["rows"]
            for r in b["rows"]:
                days[r["id"]] = b["day"]
        last = {}
        for key, channel, recorded, data, sha in db.execute(
            "SELECT decision,channel,recorded,payload,sha FROM paper_grades ORDER BY revision"
        ):
            stamp = capture.parse(recorded)
            if key not in days or stamp > now:
                continue
            grade = paper.unpack(data, sha)
            if (
                key != grade["id"]
                or channel != grade["channel"]
                or channel not in ("feed", "archive")
            ):
                raise ValueError("Grade identity mismatch")
            if stamp > deadline(days[key]):
                later += 1
                continue
            if stamp < last.get((key, channel), stamp):
                raise ValueError("Nonchronological grade revision")
            last[key, channel] = stamp
            latest[key, channel] = grade
    outcomes = {k: paper.resolved(latest, k) for k in days if deadline(days[k]) <= now}
    path, report = stream(batches, outcomes, now)
    return dict(
        report,
        revision_after_deadline=later,
        p02=version,
        derived_sha256=paper.digest(path),
        protocol=fetch.checksum(DESIGN),
        code=fetch.checksum(Path(__file__)),
    )


def status():
    version = paper.checked()
    now = capture.now()
    if not capture.DB.exists():
        return prospective(None, version, now)
    with closing(sqlite3.connect(capture.DB.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        return prospective(db, version, now)


def historical():
    import numpy as np
    from . import hit_market, lineup_study, scoring, tbmarket
    from .opportunity import checksum
    from .studydata import OUT as H17

    ref = json.loads(study.RUN.read_bytes())
    path = H17 / "decisions.jsonl"
    checksum(path, ref["pricing"]["decisions_sha256"])
    batches = defaultdict(list)
    for row in map(json.loads, path.read_text().splitlines()):
        if row["source"] == "smart" and "2026-05-01" <= row["day"] < "2026-07-01":
            batches[row["day"]].append(row)
    rows = [r for day in sorted(batches) for r in batches[day]]
    outcomes, _ = lineup_study.grades({r["id"] for r in rows}, ref)
    forecasts, report = stream(batches, outcomes, deadline(max(batches)))
    predictions = {r["id"]: r["p"] for f in forecasts.values() for r in f["rows"]}
    OUT.mkdir(parents=True, exist_ok=True)
    digest = tbmarket.write_rows(
        OUT / "weights.jsonl", [dict(day=d, **f) for d, f in forecasts.items()]
    )
    panels = {}
    for key in (*EXPERTS, "equal", "adaptive"):
        bets = []
        for r in rows:
            p = predictions[r["id"]][key]
            bets.append(
                dict(r, **outcomes[r["id"]], p=p) | hit_market.decision(p, r["odds"])
            )
        graded = [r for r in bets if r["status"] == "graded"]
        active = [r for r in graded if forecasts[r["day"]]["adaptive"]]

        def metrics(sample):
            return scoring.scores(
                np.array([r["bases"] >= 2 for r in sample]), [r["p"] for r in sample]
            )

        panels[key] = dict(
            scores=metrics(graded),
            after_warmup=metrics(active),
            economics=tbmarket.economics(bets),
        )
    return study.rounded(
        dict(
            protocol=fetch.checksum(DESIGN),
            h17=fetch.checksum(study.RUN),
            mode="retrospective_synthetic_label_clock",
            frozen_sha256=digest,
            online=report,
            panels=panels,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["status", "run", "verify"])
    args = parser.parse_args()
    if args.action == "status":
        print(json.dumps(status(), indent=2))
    else:
        from .studydata import save

        result = historical()
        if args.action == "verify":
            if result != json.loads(RUN.read_bytes()):
                raise ValueError("H23 replay drift")
            print("H23 verified")
        else:
            save(OUT / "report.json", result)
            print(OUT / "report.json")
