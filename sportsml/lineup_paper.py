"""P03. Matched lineup forecasts only, with no order or execution path."""

import argparse
import json
import sqlite3
import zlib
from collections import Counter
from contextlib import closing
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from . import capture, fetch, paper
from . import lineupfeed as feed
from .props import normalize

MODEL = paper.BUNDLE.with_name("P03")
CODE = (
    "sportsml/lineup_paper.py",
    "sportsml/lineupfeed.py",
    "sportsml/opportunity.py",
    "research/protocol-v19.md",
    "research/protocol-v20.md",
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS forecasts(day TEXT PRIMARY KEY, payload TEXT NOT NULL, sha TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS frozen_update BEFORE UPDATE ON forecasts BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER IF NOT EXISTS frozen_delete BEFORE DELETE ON forecasts BEGIN SELECT RAISE(ABORT,'immutable'); END;
"""


def signature(folder):
    return {
        "base": paper.checked(),
        "model": fetch.checksum(folder / "order.joblib"),
        "code": {k: fetch.checksum(paper.ROOT / k) for k in CODE},
    }


def checked():
    record = json.loads((MODEL / "manifest.json").read_bytes())
    if signature(MODEL) != record["signature"]:
        raise ValueError("Lineup model version mismatch")
    return record


def freeze():
    if MODEL.exists():
        return checked()
    import joblib
    from threadpoolctl import threadpool_limits

    from . import opportunity
    from .studydata import save

    data, slots = opportunity.inputs()
    opportunity.checksum(
        opportunity.H17 / "baseball.npz",
        json.loads((opportunity.OUT / "manifest.json").read_bytes())["inputs"][
            "data/study/baseball.npz"
        ],
    )
    if data["year"].max() != 2026:
        raise ValueError("Unexpected fit years")
    with TemporaryDirectory(dir=MODEL.parent) as tmp, threadpool_limits(limits=1):
        folder = Path(tmp) / "P03"
        folder.mkdir()
        fitted = opportunity.fit(data["x"], data["seq"], slots)
        joblib.dump(fitted, folder / "order.joblib", compress=2)
        record = {
            "created": capture.now().isoformat(),
            "starts": len(slots),
            "signature": signature(folder),
        }
        save(folder / "manifest.json", record)
        folder.rename(MODEL)
    return checked()


def read(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def card(db, day, minute, row):
    """Use only the last pre-minute request, including failures, and verify its raw response."""
    origin, slate = feed._today(db, day, feed._iso(minute))
    _, home, away = paper.fixture(row)
    games = [
        g
        for g in slate
        if (g["home"], g["away"]) == (home, away)
        and abs(capture.parse(g["start"]) - capture.parse(row["start"]))
        <= 15 * feed.MIN
    ]
    if len(games) != 1:
        return None
    game = games[0]
    record = db.execute(
        """
        SELECT r.origin, r.start, t.received, t.state, t.raw, t.sha256, t.observation, s.received
        FROM requests r LEFT JOIN receipts t ON t.id=r.id JOIN receipts s ON s.id=r.origin
        WHERE r.day=? AND r.game=? AND r.sent<? ORDER BY r.id DESC LIMIT 1
    """,
        (day, game["id"], feed._iso(minute)),
    ).fetchone()
    if not record:
        return None
    source, start, received, state, payload, sha, order, schedule_time = record
    if (
        source != origin
        or start != game["start"]
        or state != "confirmed"
        or not capture.parse(schedule_time) <= capture.parse(received) < minute
    ):
        return None
    raw = zlib.decompress(payload)
    parsed, orders = feed._card(json.loads(raw), game)
    if sha256(raw).hexdigest() != sha or parsed != state or orders != json.loads(order):
        raise ValueError("Invalid lineup evidence")
    return {"game": game["id"], "received": received, "sha": sha, "orders": orders}


def predict(batch, cards):
    """Run the common H18 recursion once, using the stored P02 feature rows."""
    import joblib
    import numpy as np
    from threadpoolctl import threadpool_limits

    from . import opportunity

    selected, skips = [], Counter()
    for row in batch["rows"]:
        source = cards[paper.fixture(row)]
        if source is None:
            skips["no_card"] += 1
            continue
        side = "home" if row["home"] else "away"
        matches = [
            p for p in source["orders"][side] if normalize(p["name"]) == row["key"]
        ]
        if len(matches) != 1:
            skips["missing_or_ambiguous_batter"] += 1
            continue
        selected.append((row, source, matches[0]))
    output = []
    if selected:
        with threadpool_limits(limits=1):
            models, _ = joblib.load(paper.BUNDLE / "model-2027.joblib")
            x = np.array([r["features"] for r, _, _ in selected], dtype=np.float32)
            p = opportunity.forecast(
                models["boost_pa"], joblib.load(MODEL / "order.joblib"), x
            )
        for i, (r, source, batter) in enumerate(selected):
            if abs(p["control"][i, 2] - r["estimates"]["boost_pa"]) > 1e-9:
                raise ValueError("P02 comparison failed")
            output.append(
                {
                    "id": r["id"],
                    "slot": batter["slot"],
                    "player": batter["id"],
                    "game": source["game"],
                    "receipt": source["sha"],
                    "received": source["received"],
                    "raw": r["forecasts"]["raw"],
                    "weights": p["slot"][i].tolist(),
                    "mixture": p["mixture"][i].tolist(),
                    "confirmed": p["paths"][i, batter["slot"] - 1].tolist(),
                }
            )
    return {"rows": output, "skips": dict(skips)}


def observe(now):
    """Called once after scheduled initial collection. Missed decisions stay missing."""
    minute = now.replace(second=0, microsecond=0)
    local = minute.astimezone(capture.EAST)
    if (
        local.year != 2027
        or local.strftime("%H:%M") != "18:00"
        or not MODEL.exists()
        or not feed.DB.exists()
        or not capture.DB.exists()
    ):
        return "inactive"
    day = local.date().isoformat()
    with read(capture.DB) as db:
        if not paper.exists(db):
            return "no_batch"
        result = db.execute(
            "SELECT payload,sha FROM paper_batches WHERE day=? AND role='initial'",
            (day,),
        ).fetchone()
    if not result:
        return "no_batch"
    batch = paper.unpack(*result)
    record = checked()
    if not (
        batch["version"] == record["signature"]["base"]
        and batch["day"] == day
        and batch["role"] == "initial"
        and capture.parse(batch["slot"]) == minute
        and capture.parse(record["created"])
        < minute
        <= capture.parse(batch["received"])
        <= capture.parse(batch["created"])
        <= capture.now()
        < minute + feed.MIN
    ):
        return "invalid_clock_or_version"
    with closing(sqlite3.connect(feed.DB, timeout=1)) as db, db:
        db.executescript(SCHEMA)
        if db.execute("SELECT 1 FROM forecasts WHERE day=?", (day,)).fetchone():
            return "duplicate"
        cards = {}
        for row in batch["rows"]:
            if paper.fixture(row) not in cards:
                cards[paper.fixture(row)] = card(db, day, minute, row)
        result_data = predict(batch, cards)
        created = capture.now()
        if not capture.parse(batch["created"]) <= created < minute + feed.MIN:
            return "late"
        result_data.update(
            day=day,
            version=paper.digest(record),
            batch=result[1],
            created=created.isoformat(),
        )
        db.execute(
            "INSERT INTO forecasts VALUES(?,?,?)",
            (day, paper.encode(result_data), paper.digest(result_data)),
        )
    return "recorded"


def status():
    if not MODEL.exists():
        return {"state": "not_frozen"}
    version = paper.digest(checked())
    report = {"state": "awaiting_observations", "version": version, "predictions": 0}
    if not feed.DB.exists():
        return report
    with read(feed.DB) as db:
        if not db.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='forecasts'"
        ).fetchone():
            return report
        batches = [
            paper.unpack(*r)
            for r in db.execute("SELECT payload,sha FROM forecasts ORDER BY day")
        ]
    with read(capture.DB) as db:
        latest = paper.grades(db)
        origins = dict(
            db.execute("SELECT day,sha FROM paper_batches WHERE role='initial'")
        )
    skips, states, graded = Counter(), Counter(), []
    for batch in batches:
        if batch["version"] != version or origins.get(batch["day"]) != batch["batch"]:
            raise ValueError("Detached P03 record")
        skips.update(batch["skips"])
        for r in batch["rows"]:
            g = paper.resolved(latest, r["id"])
            states[g["status"]] += 1
            if g["status"] == "graded":
                graded.append(
                    (date.fromisoformat(batch["day"]).toordinal(), g["bases"] >= 2, r)
                )
    report.update(
        state="monitoring",
        batches=len(batches),
        predictions=states.total(),
        grades=dict(states),
        skips=dict(skips),
    )
    if graded:
        import numpy as np

        from . import scoring

        days, y, rows = zip(*graded, strict=True)
        y = np.array(y)
        p = {k: np.array([r[k][2] for r in rows]) for k in ("mixture", "confirmed")}
        p["raw"] = np.array([r["raw"] for r in rows])
        report["scores"] = {k: scoring.scores(y, v) for k, v in p.items()}
        report["differences"] = {
            k: scoring.paired(
                days, scoring.loss(y, p["confirmed"]) - scoring.loss(y, p[k])
            )
            for k in ("mixture", "raw")
        }
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["freeze", "status"])
    if cli.parse_args().action == "freeze":
        freeze()
    print(json.dumps(status(), indent=2))
