"""P02 is a paper-only, append-only observation of H17. Only the live hook may forecast."""

import json
import shutil
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, timedelta
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from . import capture as c
from . import fetch

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "data/paper/P02"
FILES = (
    "model-2027.joblib",
    "2026form.joblib",
    "market.json",
    "directory.json",
    "report.json",
)
CODE = (
    "sportsml/learning.py",
    "sportsml/form.py",
    "sportsml/tbmarket.py",
    "sportsml/props.py",
    "sportsml/contracts.py",
    "sportsml/paper.py",
    "sportsml/teams.py",
    "sportsml/scoring.py",
    "sportsml/playerfeed.py",
    "sportsml/propwatch.py",
    "sportsml/extra.py",
    "sportsml/capture.py",
    "sportsml/reconcile.py",
    "research/protocol-v18.md",
    "uv.lock",
)
MIN = timedelta(minutes=1)
BOOK = "draftkings"
MARKET = "batter_total_bases"
PEERS = {
    "pinnacle",
    "fanduel",
    "betrivers",
    "betmgm",
    "ballybet",
    "hardrockbet",
    "espnbet",
}


def encode(x):
    return json.dumps(x, sort_keys=True, allow_nan=False, separators=(",", ":"))


def digest(x):
    return sha256(encode(x).encode()).hexdigest()


def signature(folder):
    return dict(
        version="P02",
        files={k: fetch.checksum(folder / k) for k in FILES},
        code={k: fetch.checksum(ROOT / k) for k in CODE},
        packages={
            k: version(k)
            for k in (
                "duckdb",
                "numpy",
                "scipy",
                "scikit-learn",
                "joblib",
                "threadpoolctl",
            )
        },
    )


def checked():
    manifest = json.loads((BUNDLE / "manifest.json").read_text())
    if signature(BUNDLE) != manifest["signature"]:
        raise ValueError("P02 freeze mismatch")
    return digest(manifest)


def freeze():
    """Use locally fitted artifacts only. Never replace a version in place."""
    import duckdb

    from .props import normalize
    from .studydata import OUT, save

    if BUNDLE.exists():
        return dict(state="already_frozen", version=checked())
    BUNDLE.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with TemporaryDirectory(dir=BUNDLE.parent) as tmp:
        folder = Path(tmp) / "version"
        folder.mkdir(mode=0o700)
        with duckdb.connect() as db:
            names = defaultdict(set)
            for (
                pid,
                first,
                last,
            ) in db.sql("""SELECT DISTINCT player_id,first_name,last_name
                 FROM 'data/batters/players.parquet' JOIN
                 (SELECT DISTINCT player_id,team,year(game_date) AS season
                  FROM 'data/study/history.parquet' WHERE plate_appearances>0)
                 USING (player_id,team,season)""").fetchall():
                if first and last:
                    names[normalize(f"{first} {last}")].add(pid)
        save(folder / "directory.json", {k: sorted(v) for k, v in names.items() if k})
        for name in FILES:
            if name != "directory.json":
                shutil.copyfile(OUT / name, folder / name)
        save(
            folder / "manifest.json",
            dict(created=c.now().isoformat(), signature=signature(folder)),
        )
        folder.rename(BUNDLE)
    return dict(state="frozen", version=checked())


def bases(b):
    return b["h"] + b["doubles"] + 2 * b["triples"] + 3 * b["hr"]


def history(received, cutoff):
    """Rebuild from the latest validated revisions actually on disk by the quote time."""
    import joblib

    from . import playerfeed
    from .props import normalize

    state = joblib.load(BUNDLE / "2026form.joblib")
    names = json.loads((BUNDLE / "directory.json").read_text())
    games = sorted(
        (
            g
            for g in playerfeed.games(as_of=received)
            if "2027-01-01" <= g["day"] <= cutoff.isoformat()
            and c.parse(g["received"]) <= received
        ),
        key=lambda g: (g["day"], g["id"]),
    )
    for game in games:
        day = date.fromisoformat(game["day"]).toordinal()
        for team, bf in game["relief"].items():
            state.relief(day, team, bf)
        for b in game["batters"]:
            team = b["team"]
            home = team == game["home"]
            ids = names.get(normalize(b["name"]), [])
            # Unknown players contribute to team/population history only.
            pid = ids[0] if len(ids) == 1 else (game["source"], b["player_id"])
            state.add(
                day,
                team,
                game["away" if home else "home"],
                pid,
                None,
                b["starter"],
                b["slot"],
                b["pa"],
                b["h"],
                b["doubles"] + b["triples"] + b["hr"],
                b["k"],
                b["bb"],
                bases(b),
                home,
                False,
            )
    return (
        state,
        names,
        dict(
            games=len(games),
            through=games[-1]["day"] if games else None,
            latest_receipt=max((g["received"] for g in games), default=None),
            digest=digest([g["digest"] for g in games]),
            missing_relief=sum(not g["relief"] for g in games),
        ),
    )


def pairs_by_name(pairs, received):
    from .props import normalize

    index = defaultdict(list)
    for p in pairs:
        if p[5] == MARKET and p[7] == 1.5:
            index[normalize(p[6]), p[4]].append(p)
    result = {}
    reasons = Counter()
    for k, group in index.items():
        p = group[0]
        age = received - c.parse(p[10])
        if len(group) != 1 or not k[0]:
            reasons["ambiguous"] += 1
        elif not timedelta() <= age <= 5 * MIN or p[11] != "market":
            reasons["clock"] += 1
        elif min(p[8:10]) <= 1.02 or not 1 <= 1 / p[8] + 1 / p[9] <= 1.2:
            reasons["price"] += 1
        else:
            result[k] = p
    return result, reasons


def initial(pairs, received):
    import joblib
    import numpy as np

    from . import tbmarket
    from .teams import TEAMS

    day = received.astimezone(c.EAST).date()
    cutoff = day - timedelta(days=2)
    index, skips = pairs_by_name(pairs, received)
    state, names, inputs = history(received, cutoff)
    rows = []
    for (key, book), p in sorted(index.items()):
        if book != BOOK:
            continue
        start = c.parse(p[1])
        if not 60 * MIN < start - received <= 120 * MIN:
            skips["outside_window"] += 1
            continue
        home, away = TEAMS.get(p[2]), TEAMS.get(p[3])
        ids = names.get(key, [])
        if len(ids) != 1 or ids[0] not in state.last:
            skips["unknown_or_ambiguous"] += 1
            continue
        pid = ids[0]
        team = state.last[pid][1]
        if not home or not away or home == away or team not in (home, away):
            skips["club_conflict"] += 1
            continue
        opp = away if team == home else home
        peers = {
            k: v
            for (n, k), v in index.items()
            if n == key and k in PEERS and p[:4] == v[:4]
        }
        features = state.features(cutoff, pid, team, opp, team == home)
        row = dict(
            id=f"P02:{p[0]}:{pid}",
            gid=p[0],
            event=p[0],
            at=received.isoformat(),
            start=p[1],
            source="p02",
            name=p[6],
            key=key,
            player=pid,
            team=team,
            home=team == home,
            opponent=opp,
            day=day.isoformat(),
            cutoff=cutoff.isoformat(),
            odds=list(p[8:10]),
            updated=p[10],
            peers={k: list(v[8:10]) for k, v in peers.items()},
            peer_at={k: v[10] for k, v in peers.items()},
            drift=None,
            features=features,
        )
        rows.append(row)
    if rows:
        x = np.asarray([r["features"] for r in rows], dtype=np.float32)
        model = joblib.load(BUNDLE / "model-2027.joblib")
        price = json.loads((BUNDLE / "market.json").read_text())
        for r, pred in zip(rows, tbmarket.predict(model, x), strict=True):
            r.update(pred)
            r.update(tbmarket.decide(r, price))
    return dict(rows=rows, skips=dict(skips), history=inputs)


def follow(first, pairs, received, role):
    from .teams import TEAMS

    index, skips = pairs_by_name(pairs, received)
    marks = {}
    for r in first["rows"]:
        p = index.get((r["key"], BOOK))
        if not p:
            skips["no_pair"] += 1
            continue
        clubs = (r["team"], r["opponent"]) if r["home"] else (r["opponent"], r["team"])
        elapsed = received - c.parse(first["created"])
        if (
            p[0] != r["event"]
            or p[1] != r["start"]
            or (TEAMS.get(p[2]), TEAMS.get(p[3])) != clubs
            or p[6] != r["name"]
        ):
            skips["contract_changed"] += 1
        elif c.parse(p[10]) <= max(c.parse(first["created"]), c.parse(r["updated"])):
            skips["stale"] += 1
        elif role == "delay" and not 4 * MIN <= elapsed <= 6 * MIN:
            skips["outside_delay"] += 1
        elif (
            role == "late" and not 4 * MIN < c.parse(r["start"]) - received <= 10 * MIN
        ):
            skips["outside_late"] += 1
        else:
            marks[r["id"]] = dict(
                odds=list(p[8:10]), updated=p[10], elapsed=elapsed.total_seconds()
            )
    return dict(marks=marks, skips=dict(skips))


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS paper_batches(
        day TEXT,role TEXT,slot TEXT UNIQUE,payload TEXT NOT NULL,sha TEXT NOT NULL,
        PRIMARY KEY(day,role))""")
    db.execute("""CREATE TABLE IF NOT EXISTS paper_grades(
        revision INTEGER PRIMARY KEY, decision TEXT, channel TEXT, recorded TEXT,
        payload TEXT NOT NULL,sha TEXT NOT NULL)""")
    for table in ("paper_batches", "paper_grades"):
        for action in ("UPDATE", "DELETE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_{action} BEFORE {action}
                     ON {table} BEGIN SELECT RAISE(ABORT,'frozen paper record'); END""")


def unpack(encoded, sha):
    if sha256(encoded.encode()).hexdigest() != sha:
        raise ValueError("Bad paper record")
    return json.loads(encoded)


def observe(db, slot, received, role, pairs, digest):
    """Commit at most one batch per tick. Never rerun a missed forecast."""
    local = slot.astimezone(c.EAST)
    if local.year != 2027 or not 3 <= local.month <= 11:
        return
    if (
        role not in ("initial", "delay", "late")
        or not slot <= received <= c.now() < slot + MIN
    ):
        raise ValueError("not a live observation")
    if role != "late" and local.strftime("%H:%M") != (
        "18:00" if role == "initial" else "18:05"
    ):
        raise ValueError("bad forecast window")
    day = local.date().isoformat()
    setup(db)
    first = db.execute(
        "SELECT payload,sha FROM paper_batches WHERE day=? AND role='initial'", (day,)
    ).fetchone()
    if first and unpack(*first)["version"] != checked():
        raise ValueError("Version mismatch")
    if role == "initial" and first:
        raise ValueError("duplicate initial")
    version = checked()
    if (
        c.parse(json.loads((BUNDLE / "manifest.json").read_text())["created"])
        >= received
    ):
        raise ValueError("version not available")
    if role == "initial":
        result = initial(pairs, received)
    elif first:
        result = follow(unpack(*first), pairs, received, role)
    else:
        result = dict(marks={}, skips={"no_initial": 1})
    created = c.now()
    if not received <= created < slot + MIN:
        raise ValueError("missed issuance window")
    stamp = slot.isoformat(timespec="minutes")
    result.update(
        day=day,
        role=role,
        slot=stamp,
        created=created.isoformat(),
        received=received.isoformat(),
        receipt=digest,
        version=version,
    )
    data = encode(result)
    db.execute(
        "INSERT INTO paper_batches VALUES(?,?,?,?,?)",
        (day, role, stamp, data, sha256(data.encode()).hexdigest()),
    )


def batches(db):
    for day, role, slot, data, sha in db.execute(
        "SELECT * FROM paper_batches ORDER BY slot"
    ):
        result = unpack(data, sha)
        if (day, role, slot) != (result["day"], result["role"], result["slot"]):
            raise ValueError("Paper primary key mismatch")
        yield result


def forecast_rows(db):
    return [r for b in batches(db) for r in b.get("rows", [])]


def fixture(r):
    return (
        (r["day"], r["team"], r["opponent"])
        if r["home"]
        else (r["day"], r["opponent"], r["team"])
    )


def grade(r, game, archive):
    from .props import normalize

    if game is None:
        return dict(status="pending", bases=None)
    result = dict(
        status="unverified_participation",
        bases=None,
        receipt=game["digest"],
        source=game["source"],
    )
    if not archive and abs(c.parse(game["start"]) - c.parse(r["start"])) > 15 * MIN:
        return dict(result, status="clock_conflict")
    players = [
        b
        for b in game["batters"]
        if (
            b["player_id"] == r["player"]
            if archive
            else normalize(b["name"]) == r["key"]
        )
    ]
    if len(players) != 1:
        return result
    b = players[0]
    if b["team"] != r["team"]:
        return dict(result, status="club_conflict")
    if not b["starter"] or b["pa"] == 0:
        return dict(result, status="void")
    return dict(result, status="graded", bases=bases(b))


def grades(db):
    latest = {}
    for key, source, data, sha in db.execute(
        "SELECT decision,channel,payload,sha FROM paper_grades ORDER BY revision"
    ):
        body = unpack(data, sha)
        if (key, source) != (body["id"], body["channel"]):
            raise ValueError("grade identity mismatch")
        latest[key, source] = body
    return latest


def exists(db):
    return bool(
        db.execute("SELECT 1 FROM sqlite_master WHERE name='paper_batches'").fetchone()
    )


def settle(games, archive=False):
    """Insert revisions only. A quarantined provider revision invalidates an earlier grade."""
    channel = "archive" if archive else "feed"
    now = c.now()
    index = defaultdict(list)
    for g in games:
        if (g["source"] == "retrosheet") != archive or c.parse(g["received"]) > now:
            raise ValueError("invalid settlement source or time")
        index[g["day"], g["home"], g["away"]].append(g)
    summary = Counter()
    if not c.DB.exists():
        return {}
    with closing(sqlite3.connect(c.DB)) as db, db:
        if not exists(db):
            return {}
        db.execute("BEGIN IMMEDIATE")
        latest = grades(db)
        for r in forecast_rows(db):
            match = index[fixture(r)]
            old = latest.get((r["id"], channel))
            if not match and (archive or not old):
                continue
            result = grade(r, match[0] if len(match) == 1 else None, archive)
            result.update(id=r["id"], channel=channel)
            if result == old:
                continue
            db.execute(
                "INSERT INTO paper_grades(decision,channel,recorded,payload,sha) VALUES(?,?,?,?,?)",
                (r["id"], channel, now.isoformat(), encode(result), digest(result)),
            )
            summary[result["status"]] += 1
    return dict(summary)


def resolved(latest, key):
    feed = latest.get((key, "feed"), dict(status="pending", bases=None))
    archive = latest.get((key, "archive"))
    if not archive:
        return feed
    if feed["status"] in ("graded", "void") and any(
        feed[k] != archive[k] for k in ("status", "bases")
    ):
        return dict(status="grade_conflict", bases=None)
    return archive


def targets():
    """Request backups for the sampled event even on dates with no prediction."""
    from .teams import TEAMS

    if c.DB.exists():
        with closing(
            sqlite3.connect(c.DB.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            for (
                text,
            ) in db.execute("""SELECT json_extract(metadata,'$.draw') FROM receipts
                   WHERE json_extract(metadata,'$.draw') IS NOT NULL"""):
                r = json.loads(text)
                home, away = TEAMS.get(r["home"]), TEAMS.get(r["away"])
                day = c.parse(r["start"]).astimezone(c.EAST).date()
                if home and away and day.year == 2027:
                    yield dict(
                        day=day.isoformat(), home=home, away=away, start=r["start"]
                    )


def backup_feed(path):
    """Keep the last verified local copy, independent of the odds rotation."""
    import os

    from .backup import copy_database

    target = path.with_name("verified.sqlite3")
    with TemporaryDirectory(dir=path.parent) as tmp:
        image = Path(tmp) / "journal.sqlite3"
        copy_database(path, image)
        with closing(
            sqlite3.connect(image.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError("Failed player journal backup")
            counts = {
                name: db.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                for name in ("requests", "revisions")
            }
            for body, expected in db.execute(
                "SELECT body,digest FROM revisions WHERE body IS NOT NULL"
            ):
                unpack(body, expected)
            import zlib

            for raw, expected in db.execute(
                "SELECT payload,sha256 FROM requests WHERE payload IS NOT NULL"
            ):
                if sha256(zlib.decompress(raw)).hexdigest() != expected:
                    raise ValueError("Player receipt digest mismatch")
        if target.exists():
            with closing(
                sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True)
            ) as old:
                if any(
                    old.execute(f"SELECT count(*) FROM {k}").fetchone()[0] > v
                    for k, v in counts.items()
                ):
                    raise ValueError("Player journal shrank")
        os.replace(image, target)
    return dict(sha256=fetch.checksum(target), **counts)


def maintenance(now):
    from . import playerfeed

    if now.astimezone(c.EAST).year != 2027:
        return {"state": "offseason"}
    result = playerfeed.refresh(now, list(targets()))
    result["changes"] = settle(playerfeed.games())
    if playerfeed.DB.exists():
        result["backup"] = backup_feed(playerfeed.DB)
    return result


def validate(db, batch, first):
    from . import propwatch

    stamp = batch["slot"]
    _, summary = propwatch.replay(db, stamp)
    meta = json.loads(
        db.execute(
            "SELECT metadata FROM prop_receipts WHERE slot=?", (stamp,)
        ).fetchone()[0]
    )
    received = c.parse(batch["received"])
    slot = c.parse(stamp)
    if (
        not summary
        or not summary["eligible"]
        or batch["receipt"] != meta["sha256"]
        or received != c.parse(meta["received"])
        or not slot <= received <= c.parse(batch["created"]) < slot + MIN
    ):
        raise ValueError("Invalid paper clock or receipt")
    pairs = [p for p in summary["pairs"] if p[5] == MARKET]
    expected = (
        initial(pairs, received)
        if batch["role"] == "initial"
        else (
            follow(first, pairs, received, batch["role"])
            if first
            else dict(marks={}, skips={"no_initial": 1})
        )
    )
    if any(encode(batch[k]) != encode(v) for k, v in expected.items()):
        raise ValueError("Prediction replay mismatch")


def status(path, audit=False):
    """Only read databases. Full audit replays raw quotes and as-received feature vintages."""
    from .credentials import present

    report = {
        "keys": {p: present(p) for p in ("odds", "baseball", "fastball")},
        "state": "not_frozen",
        "predictions": 0,
    }
    if not BUNDLE.exists():
        return report
    version = checked()
    report.update(state="awaiting_observations", version=version)
    journal = sorted((path.parent / "paper-maintenance").glob("*.json"))
    if journal:
        report["maintenance"] = json.loads(journal[-1].read_text())
    if not path.exists():
        return report
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='prop_observer'"
        ).fetchone():
            report["observer"] = dict(
                db.execute("SELECT state,count(*) FROM prop_observer GROUP BY state")
            )
        if not exists(db):
            return report
        latest = grades(db)
        days = defaultdict(dict)
        skips = defaultdict(Counter)
        for b in batches(db):
            if b["version"] != version:
                raise ValueError("Mixed forecasting versions")
            by_day = days[b["day"]]
            if audit:
                validate(db, b, by_day.get("initial"))
            by_day[b["role"]] = b
            skips[b["role"]].update(b["skips"])
        report.update(
            batches=len(days),
            skipped={k: dict(v) for k, v in skips.items()},
            grade_revisions=db.execute("SELECT count(*) FROM paper_grades").fetchone()[
                0
            ],
        )
    rows = []
    for day, by_day in days.items():
        first = by_day.get("initial")
        if not first:
            continue
        report["last_day"] = day
        report["history"] = first["history"]
        for r in first["rows"]:
            grade_ = resolved(latest, r["id"])
            r.update(status=grade_["status"], bases=grade_["bases"])
            for role in ("delay", "late"):
                mark = by_day.get(role, {}).get("marks", {}).get(r["id"])
                r[role] = mark["odds"] if mark else None
                r[role + "_at"] = by_day[role]["received"] if mark else None
            rows.append(r)
    if rows:
        from . import tbmarket

        report.update(
            state="monitoring",
            predictions=len(rows),
            delayed=sum(bool(r["delay"]) for r in rows),
            late=sum(bool(r["late"]) for r in rows),
            peer_coverage=sum(bool(r["peers"]) for r in rows) / len(rows),
            evaluation=tbmarket.evaluate(rows),
        )
    if audit:
        report["verified_batches"] = sum(map(len, days.values()))
    return report
