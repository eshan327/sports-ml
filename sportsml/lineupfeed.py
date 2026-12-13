"""Independent MLB pregame observations from SportsAPI Pro V2. Never used by P02."""

import json
import os
import re
import sqlite3
import zlib
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime, time, timedelta
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from tempfile import TemporaryDirectory

from . import capture, credentials
from .teams import TEAMS

DB = Path(__file__).resolve().parents[1] / "data/lineupfeed/receipts.sqlite3"
HOST = "api.sportsapipro.com"
BASE = "/v2/baseball"
MIN = timedelta(minutes=1)
DAY = timedelta(days=1)
LIMIT = 85
PER_TICK = 6
SCHEMA = """
CREATE TABLE IF NOT EXISTS requests(
 id INTEGER PRIMARY KEY, day TEXT NOT NULL, slot TEXT NOT NULL, sent TEXT NOT NULL,
 path TEXT NOT NULL, origin INTEGER REFERENCES requests, game INTEGER NOT NULL,
 phase INTEGER NOT NULL, start TEXT, home TEXT, away TEXT,
 UNIQUE(day,game,phase)
);
CREATE INDEX IF NOT EXISTS by_sent ON requests(sent);
CREATE TABLE IF NOT EXISTS receipts(
 id INTEGER PRIMARY KEY REFERENCES requests, received TEXT NOT NULL,
 state TEXT NOT NULL, http INTEGER, remaining INTEGER, sha256 TEXT, raw BLOB,
 observation TEXT, changed INTEGER, response_sha256 TEXT
);
"""
for table in ("requests", "receipts"):
    for op in ("UPDATE", "DELETE"):
        SCHEMA += f"""CREATE TRIGGER IF NOT EXISTS fixed_{table}_{op} BEFORE {op} ON {table}
                     BEGIN SELECT RAISE(ABORT, 'append only'); END;"""


def _now():
    return datetime.now(UTC)


def _iso(t):
    return t.astimezone(UTC).isoformat(timespec="microseconds")


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _fetch(path, key):
    with closing(HTTPSConnection(HOST, timeout=4)) as conn:
        conn.request("GET", path, headers={"x-api-key": key})
        response = conn.getresponse()
        headers = []
        for field in ("limit", "remaining"):
            value = response.getheader("x-ratelimit-" + field, "")
            headers.append(
                int(value) if value.isdecimal() and len(value) <= 6 else None
            )
        return response.status, *headers, response.read(12_000_001)


def _check(ok):
    if not ok:
        raise ValueError("invalid response")


def _window(game, now):
    """At most one current wave. A missed earlier window never triggers catch-up."""
    start = capture.parse(game["start"])
    if now > start - 10 * MIN:
        return None
    local = start.astimezone(capture.EAST)
    evening = time(19) <= local.time() <= time(20)
    stagger = (game["id"] % 3) * 5 * MIN
    times = [start - lead * MIN + stagger for lead in (180, 140, 100, 60, 25)]
    if evening:
        # Ensure a chance to observe the selected evening window before 18:00 ET.
        times[2] = local.replace(hour=17, minute=40, second=0, microsecond=0) + stagger
        times[3] = start - 45 * MIN + stagger
    return max((i for i, t in enumerate(times) if t <= now), default=None)


def _reserve(db, slot, day, path, phase, origin, game):
    """A committed row spends the allowance even on a timeout, crash or bad response."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        sent = _now()
        if not slot <= sent < slot + MIN or (
            game and sent >= capture.parse(game["start"]) - 9 * MIN
        ):
            return None, "stale_slot"
        midnight = slot.replace(hour=0, minute=0)
        n, daily, recent, active, last, stop = db.execute(
            """
            SELECT count(*), count(*) FILTER(WHERE sent>=?), count(*) FILTER(WHERE sent>=?),
                   count(*) FILTER(WHERE slot=?), max(sent),
                   max(CASE WHEN sent>=? AND (remaining<=15 OR http IN (401,402,403,429)
                              OR state IN ('credential_echo','quota_error')) THEN 1 ELSE 0 END)
            FROM requests LEFT JOIN receipts USING(id) WHERE sent>=?
        """,
            (
                _iso(midnight),
                _iso(sent - timedelta(seconds=61)),
                _iso(slot),
                _iso(midnight),
                _iso(sent - DAY),
            ),
        ).fetchone()
        if (last and last > _iso(sent)) or stop:
            return None, "paused"
        if max(n, daily) >= LIMIT or recent >= 9 or active >= PER_TICK:
            return None, "budget"
        cur = db.execute(
            """INSERT INTO requests(day,slot,sent,path,phase,origin,game,start,home,away)
            VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(day,game,phase) DO NOTHING""",
            (
                day,
                _iso(slot),
                _iso(sent),
                path,
                phase,
                origin,
                game.get("id", 0),
                game.get("start"),
                game.get("home"),
                game.get("away"),
            ),
        )
        return (cur.lastrowid, _iso(sent)) if cur.rowcount else (None, "duplicate")


def _slate(obj, day, received):
    """Use the event epoch. The calendar endpoint can include the prior Eastern day."""
    _check(
        obj["success"] is True
        and obj["page"] == obj["totalPages"] == 1
        and isinstance(obj["events"], list)
    )
    year = day[:4]
    accepted = []
    for e in obj["events"]:
        tournament = e.get("tournament") or {}
        if (
            tournament.get("slug") != "mlb"
            or tournament.get("name") != "MLB"
            or (tournament.get("uniqueTournament") or {}).get("id") != 11205
            or (e.get("season") or {}).get("name") != "MLB " + year
            or (e.get("roundInfo") or {}).get("round") != 1
        ):
            continue
        if (
            e["status"]["type"] != "notstarted"
            or e["status"]["code"] != 0
            or e.get("winnerCode")
        ):
            continue
        if any(
            (e.get(s + "Score") or {}).get("current") is not None
            for s in ("home", "away")
        ):
            continue
        _check(type(e["startTimestamp"]) is int)
        start = datetime.fromtimestamp(e["startTimestamp"], UTC)
        if (
            start <= received
            or start.astimezone(capture.EAST).date().isoformat() != day
        ):
            continue
        game = {"id": e["id"], "start": _iso(start)}
        for s in ("home", "away"):
            team = e[s + "Team"]
            game[s] = (
                "ATH" if team["name"] == "Oakland Athletics" else TEAMS[team["name"]]
            )
            game[s + "_id"] = team["id"]
        _check(
            all(
                type(game[k]) is int and game[k] > 0
                for k in ("id", "home_id", "away_id")
            )
            and game["home"] != game["away"]
            and game["home_id"] != game["away_id"]
        )
        accepted.append((game, e))
    ids = Counter(g["id"] for g, e in accepted)
    clubs = Counter(g[s] for g, e in accepted for s in ("home", "away"))
    games = [
        g
        for g, e in accepted
        if ids[g["id"]] == clubs[g["home"]] == clubs[g["away"]] == 1
    ]
    return games, [e for g, e in accepted]


def _order(side, team_id):
    slots = {}
    for entry in side["players"]:
        _check(type(entry["substitute"]) is bool)
        if entry["substitute"]:
            continue
        slot = entry["baseballAllPositions"]["battingOrder"]
        _check(type(slot) is int and 0 <= slot <= 9)
        if slot == 0:
            continue
        player = entry["player"]
        _check(
            slot not in slots
            and entry["teamId"] == team_id
            and type(player["id"]) is int
            and player["id"] > 0
            and isinstance(player["name"], str)
            and player["name"].strip()
        )
        slots[slot] = {"slot": slot, "id": player["id"], "name": player["name"]}
    return [slots[i] for i in range(1, 10)]


def _card(obj, game):
    _check(
        obj["success"] is True
        and obj["matchId"] == game["id"]
        and obj["endpoint"] == "lineups"
    )
    data = obj.get("data")
    if not data:
        return "missing", None
    _check(type(data["confirmed"]) is bool)
    if any(
        p.get("played") is True or p.get("minutesPlayed")
        for side in ("home", "away")
        for p in (data.get(side) or {}).get("players", [])
    ):
        return "nonpregame", None
    if not data["confirmed"]:
        return "unconfirmed", {"confirmed": False}
    try:
        orders = {s: _order(data[s], game[s + "_id"]) for s in ("home", "away")}
        _check(len({b["id"] for players in orders.values() for b in players}) == 18)
    except BAD:
        return "confirmed_no_order", {"confirmed": True}
    return "confirmed", dict(confirmed=True, **orders)


BAD = (
    ValueError,
    KeyError,
    TypeError,
    AttributeError,
    OverflowError,
    RecursionError,
    OSError,
)
HALT = {
    "paused",
    "budget",
    "stale_slot",
    "credential_echo",
    "quota_error",
    "transport",
    "denied",
    "throttled",
}


def _record(db, key, slot, day, phase, *, origin=None, game=None):
    path = BASE + (
        f"/match/{game['id']}/lineups"
        if game
        else f"/api/schedule/{day}?timezoneName=America%2FNew_York"
    )
    ident, sent = _reserve(db, slot, day, path, phase, origin, game or {})
    if not ident:
        return sent
    raw = parsed = http = remaining = changed = original = None
    try:
        http, limit, remaining, body = _fetch(path, key)
    except (OSError, HTTPException, ValueError):
        state = "transport"
        at = _now()
    else:
        at = _now()
        if key.encode() in body:
            state = "credential_echo"
        elif http in {401, 402, 403}:
            state = "denied"
        elif http == 429:
            state = "throttled"
        elif http != 200:
            state = "missing" if http in {204, 404} else "http_error"
        elif len(body) > 12_000_000:
            state = "oversize"
        else:
            original = sha256(body).hexdigest()
            if game:
                raw = body
            try:
                obj = json.loads(body)
                if key in _encode(obj):
                    raw, original, state = None, None, "credential_echo"
                elif limit != 100 or remaining is None or not 0 <= remaining <= 100:
                    state = "quota_error"
                elif not sent <= _iso(at) < _iso(slot + MIN) or (
                    game and _iso(at) >= game["start"]
                ):
                    state = "late"
                elif game:
                    state, parsed = _card(obj, game)
                else:
                    parsed, events = _slate(obj, day, at)
                    # Retain only MLB event objects from the cross-league response.
                    raw = _encode(events).encode()
                    state = "schedule"
            except BAD:
                state = "schema_error"
    text = _encode(parsed) if parsed is not None else None
    with db:
        if game and text:
            old = db.execute(
                """SELECT observation FROM requests JOIN receipts USING(id)
                WHERE day=? AND game=? AND observation IS NOT NULL ORDER BY id DESC LIMIT 1""",
                (day, game["id"]),
            ).fetchone()
            changed = (
                int(old[0] != text) if old and json.loads(old[0])["confirmed"] else None
            )
        db.execute(
            "INSERT INTO receipts VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                ident,
                _iso(at),
                state,
                http,
                remaining,
                sha256(raw).hexdigest() if raw else None,
                zlib.compress(raw) if raw else None,
                text,
                changed,
                original,
            ),
        )
    return state


def _today(db, day, before=None):
    row = db.execute(
        """SELECT id, received, raw, sha256, state FROM requests LEFT JOIN receipts USING(id)
        WHERE day=? AND game=0 AND (? IS NULL OR sent<?) ORDER BY id DESC LIMIT 1""",
        (day, before, before),
    ).fetchone()
    if not row or row[-1] != "schedule":
        return None, []
    ident, at, payload, digest, _ = row
    raw = zlib.decompress(payload)
    _check(sha256(raw).hexdigest() == digest)
    obj = {"success": True, "page": 1, "totalPages": 1, "events": json.loads(raw)}
    return ident, _slate(obj, day, capture.parse(at))[0]


def _poll(db, key, slot):
    local = slot.astimezone(capture.EAST)
    day = local.date().isoformat()
    phase = max(t for t in (8, 12, 16, 19) if t <= local.hour)
    asked = {
        (gid, wave): state
        for gid, wave, state in db.execute(
            """
        SELECT game,phase,state FROM requests LEFT JOIN receipts USING(id) WHERE day=?
    """,
            (day,),
        )
    }
    calls = Counter()
    if (0, phase) not in asked:
        state = _record(db, key, slot, day, phase)
        calls[state] += 1
        if state in HALT:
            return dict(calls)
    origin, slate = _today(db, day)
    plans = []
    for game in slate:
        gid = game["id"]
        wave = _window(game, slot)
        if wave is None or (gid, wave) in asked:
            continue
        predecision = wave == 2 and time(19) <= capture.parse(game["start"]).astimezone(
            capture.EAST
        ).time() <= time(20)
        if (
            wave != 4
            and not predecision
            and any(asked.get((gid, w)) == "confirmed" for w in range(wave))
        ):
            continue
        plans.append((wave, game))
    for wave, game in sorted(plans, key=lambda p: (-p[0], p[1]["start"], p[1]["id"])):
        state = _record(db, key, slot, day, wave, origin=origin, game=game)
        calls[state] += 1
        if state in HALT or calls.total() >= PER_TICK:
            break
    return dict(calls)


def backup(day):
    """One verified local snapshot after the day's lineup polls."""
    from .backup import copy_database

    target = DB.with_name("verified.sqlite3")
    if (
        target.exists()
        and datetime.fromtimestamp(target.stat().st_mtime, capture.EAST).date() >= day
    ):
        return
    with TemporaryDirectory(dir=DB.parent) as tmp:
        path = Path(tmp) / "journal.sqlite3"
        copy_database(DB, path)
        with closing(sqlite3.connect(path)) as db:
            _check(db.execute("PRAGMA quick_check").fetchall() == [("ok",)])
            tables = {
                n
                for (n,) in db.execute(
                    "SELECT name FROM sqlite_schema WHERE type='table'"
                )
            }
            for raw, digest in db.execute(
                "SELECT raw,sha256 FROM receipts WHERE raw IS NOT NULL"
            ):
                _check(sha256(zlib.decompress(raw)).hexdigest() == digest)
            if "forecasts" in tables:
                for data, digest in db.execute("SELECT payload,sha FROM forecasts"):
                    _check(sha256(data.encode()).hexdigest() == digest)
            if target.exists():
                with closing(
                    sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True)
                ) as old:
                    for table in ("requests", "receipts", "forecasts"):
                        if old.execute(
                            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?",
                            (table,),
                        ).fetchone():
                            sql = f"SELECT count(*) FROM {table}"
                            _check(
                                table in tables
                                and db.execute(sql).fetchone()[0]
                                >= old.execute(sql).fetchone()[0]
                            )
        os.replace(path, target)


def tick(now):
    """Only the scheduler's idle branch dispatches a live probe."""
    local = now.astimezone(capture.EAST)
    slot = now.astimezone(UTC).replace(second=0, microsecond=0)
    if local.hour == 22 and DB.exists() and slot <= _now() < slot + MIN:
        backup(local.date())
    if (
        now.utcoffset() is None
        or local.year < 2027
        or not 3 <= local.month <= 10
        or local.minute % 5
        or not 8 <= local.hour < 22
        or local.strftime("%H:%M") in capture.SLOTS
        or not slot <= _now() < slot + MIN
    ):
        return {}
    key = os.getenv("SPORTSAPI_API_KEY")
    if key is None:
        try:
            key = credentials.file_key("sportsapi")
        except (OSError, ValueError, RuntimeError):
            return {"key_unavailable": 1}
    if not re.fullmatch(r"[!-~]{8,512}", key):
        return {"key_unavailable": 1}
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB, timeout=1)) as db:
        DB.chmod(0o600)
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        return _poll(db, key, slot)


def status(now=None):
    """Publicly safe aggregate counts from a read-only local connection."""
    now = now or _now()
    day = now.astimezone(capture.EAST).date().isoformat()
    result = {
        "day": day,
        "configured": bool(os.getenv("SPORTSAPI_API_KEY"))
        or credentials.present("sportsapi"),
        "state": "no_history",
        "limit": LIMIT,
    }
    if not DB.exists():
        return result
    with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        result["reserved_24h"] = db.execute(
            "SELECT count(*) FROM requests WHERE sent>=?", (_iso(now - DAY),)
        ).fetchone()[0]
        states = Counter()
        games, confirmed = set(), set()
        changes = 0
        for gid, state, changed, sent, received, remaining in db.execute(
            """
            SELECT game,state,changed,sent,received,remaining FROM requests LEFT JOIN receipts USING(id)
            WHERE day=? ORDER BY id""",
            (day,),
        ):
            states[state or "reserved"] += 1
            if gid:
                games.add(gid)
                changes += changed or 0
                if state == "confirmed":
                    confirmed.add(gid)
            result.update(
                state=state or "reserved",
                sent=sent,
                received=received,
                remaining=remaining,
            )
        result.update(
            states=dict(states),
            sampled=len(games),
            ever_confirmed=len(confirmed),
            changes=changes,
        )
    return result


if __name__ == "__main__":
    print(json.dumps(status(), indent=2, sort_keys=True))
