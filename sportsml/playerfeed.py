"""MLB H17. Collect independently graded baseball observations, separate from odds."""

import hashlib
import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
import zlib
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import credentials
from .props import normalize
from .teams import TEAMS

DB = Path("data/playerfeed/receipts.sqlite3")
BDA, FAST = "baseball", "fastball"
BASE = {
    BDA: "https://api.baseballapi.net/v1/mlb/games",
    FAST: "https://mcp.fastballapi.com/v1/",
}
EAST = ZoneInfo("America/New_York")
DAY = timedelta(days=1)
SCHEMA = """
CREATE TABLE IF NOT EXISTS requests(
 id INTEGER PRIMARY KEY, source TEXT, sent REAL, query TEXT, cost INTEGER,
 received TEXT, state TEXT, remaining INTEGER, sha256 TEXT, payload BLOB
);
CREATE INDEX IF NOT EXISTS by_time ON requests(source,sent);
CREATE TABLE IF NOT EXISTS revisions(
 revision INTEGER PRIMARY KEY, fixture TEXT, received TEXT, source TEXT, state TEXT,
 digest TEXT, body TEXT, receipts TEXT
);
CREATE INDEX IF NOT EXISTS by_game ON revisions(fixture,revision);
"""


def _key(source):
    value = os.getenv(source.upper() + "_API_KEY")
    if value is None:
        try:
            value = credentials.file_key(source)
        except (OSError, ValueError, RuntimeError):
            return None
    return value if re.fullmatch(r"[!-~]{8,512}", value) else None


def _encode(item):
    return json.dumps(item, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _clock():
    return datetime.now(UTC)


def _utc(value):
    t = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(t, datetime) or t.utcoffset() is None:
        raise ValueError("timestamp")
    return t.astimezone(UTC)


class Unavailable(Exception):
    """Only fixed, credential-free status codes may escape a provider."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _request(source, endpoint, params, secret, timeout):
    body = _encode(params).encode() if source == FAST else None
    req = urllib.request.Request(
        BASE[source] + endpoint,
        data=body,
        headers={"X-API-Key": secret, "Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as response:
            raw = response.read(4_000_001)
            if len(raw) > 4_000_000:
                raise Unavailable("invalid_body")
            field = "x-credits-remaining" if source == FAST else "x-quota-remaining"
            balance = response.headers.get(field, "")
            return raw, int(balance) if balance.isdigit() else None
    except Unavailable:
        raise
    except urllib.error.HTTPError as err:
        err.close()
        raise Unavailable(f"http_{err.code}") from None
    except Exception:
        raise Unavailable("transport") from None


class Client:
    """Charge before I/O. Cache successes by request, never retry ambiguous charges in a slot."""

    def __init__(self, db, source, secret, deadline):
        self.db, self.source, self.secret = db, source, secret
        self.deadline = deadline
        self.used = 0
        self.ids = []
        self.halted = False
        self.recheck = False

    def fetch(self, endpoint, params=None):
        source = self.source
        query = _encode([endpoint, params])
        cost = {"get_games": 2, "get_game": 5, "get_plate_appearances": 10}.get(
            endpoint, 1
        )
        while True:
            if self.halted:
                raise Unavailable("paused")
            now = _clock()
            midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
            since = midnight if source == BDA else now - 31 * DAY
            cache_from = midnight
            if endpoint == "get_games":
                cache_from = midnight - 7 * DAY
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                prior = self.db.execute(
                    """SELECT id,state,payload,sha256,sent FROM requests
                    WHERE source=? AND query=? AND sent>=? ORDER BY id DESC LIMIT 1""",
                    (source, query, cache_from.timestamp()),
                ).fetchone()
                if prior:
                    rid, state, payload, checksum, sent = prior
                    if state == "ok" and not (
                        self.recheck and now.timestamp() - sent >= 3 * 3600
                    ):
                        try:
                            raw = zlib.decompress(payload)
                        except (TypeError, zlib.error):
                            raise Unavailable("receipt_hash") from None
                        if _digest(raw) != checksum:
                            raise Unavailable("receipt_hash")
                        self.ids.append(rid)
                        return json.loads(raw)["data"]
                    if state != "ok" and sent >= midnight.timestamp():
                        raise Unavailable("already_attempted")
                spent, recent, oldest = self.db.execute(
                    """SELECT coalesce(sum(cost),0),
                    count(*) FILTER (WHERE sent>?), min(sent) FILTER (WHERE sent>?)
                    FROM requests WHERE source=? AND sent>=?""",
                    (
                        now.timestamp() - 61,
                        now.timestamp() - 61,
                        source,
                        since.timestamp(),
                    ),
                ).fetchone()
                balance = self.db.execute(
                    """SELECT remaining FROM requests WHERE source=?
                    AND sent>=? AND remaining IS NOT NULL ORDER BY id DESC LIMIT 1""",
                    (source, midnight.timestamp()),
                ).fetchone()
                if (
                    spent + cost > (50 if source == BDA else 500)
                    or balance
                    and balance[0] < cost
                ):
                    self.halted = True
                    raise Unavailable("budget")
                wait = max(0, oldest + 61 - now.timestamp()) if recent >= 10 else 0
                remaining = self.deadline - time.monotonic()
                if (
                    remaining <= wait + 2
                    or now + timedelta(seconds=wait + 2) >= midnight + DAY
                ):
                    self.halted = True
                    raise Unavailable("deadline")
                if not wait:
                    rid = self.db.execute(
                        """INSERT INTO requests(source,sent,query,cost,state)
                        VALUES(?,?,?,?,'reserved')""",
                        (source, now.timestamp(), query, cost),
                    ).lastrowid
                    break
            time.sleep(wait)
        self.ids.append(rid)
        self.used += cost
        raw = balance = None
        try:
            raw, balance = _request(
                source, endpoint, params, self.secret, min(8, remaining - 1)
            )
            if self.secret.encode() in raw:
                raw = None
                raise Unavailable("credential_echo")
            obj = json.loads(raw)
            if obj.get("error") or not isinstance(obj["data"], (dict, list)):
                raise Unavailable("invalid_envelope")
            meta = obj.get("meta") or {}
            if (
                meta.get("next_cursor")
                or meta.get("next_page")
                or (
                    source == BDA
                    and isinstance(obj["data"], list)
                    and meta.get("total", len(obj["data"])) != len(obj["data"])
                )
            ):
                raise Unavailable("truncated")
            state = "ok"
        except Unavailable as exc:
            state = str(exc)
        except Exception:
            state = "malformed"
        with self.db:
            self.db.execute(
                """UPDATE requests SET received=?,state=?,remaining=?,sha256=?,payload=?
                WHERE id=?""",
                (
                    _clock().isoformat(),
                    state,
                    balance,
                    _digest(raw) if raw else None,
                    zlib.compress(raw) if raw else None,
                    rid,
                ),
            )
        if state != "ok":
            self.halted = state in {
                "http_401",
                "http_402",
                "http_403",
                "http_429",
                "transport",
            }
            raise Unavailable(state)
        return obj["data"]


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _number(value):
    _require(type(value) is int and value >= 0, "count")
    return value


def _team(side):
    name = side["name"]
    if (
        name == "Tampa Bay Devil Rays"
    ):  # Historical franchise label in the published example.
        return "TBA"
    return "ATH" if name == "Oakland Athletics" else TEAMS[name]


def _identity(game):
    return game["date"], _team(game["home"]), _team(game["away"])


def _metadata(game, source):
    fast = source == FAST
    day, home, away = _identity(game)
    _require(home != away and game["season"] == date.fromisoformat(day).year, "fixture")
    _require(
        (fast or game["league"] == "mlb")
        and game["season_type" if fast else "stage"] == "regular",
        "nonregular",
    )
    _require(game["status"] == "final", "nonfinal")
    checks = game.get("checks") or {}
    _require(
        not checks.get("disputed")
        and not checks.get("disputes")
        and checks.get("sources_agree") is not False
        and checks.get("line_matches_final") is not False,
        "disputed",
    )
    _require(
        not any(game.get(f) for f in ("suspended", "resumed", "resume_date", "forfeit"))
        and _number(game["innings"]) >= 9,
        "nonstandard",
    )
    _require(_number(game["home"]["runs"]) != _number(game["away"]["runs"]), "tie")
    start = _utc(game["starts_at" if fast else "start_utc"])
    _require(start.astimezone(EAST).date().isoformat() == day, "date_mismatch")
    gid = game["game_id" if fast else "id"]
    _require(isinstance(gid, str) and re.fullmatch(r"[A-Za-z0-9_-]+", gid), "id")
    return dict(
        id=gid, day=day, home=home, away=away, start=start.isoformat(), source=source
    )


def _sides(game, box, side, fast):
    if not fast:
        return box[side]["batting"], box[side]["pitching"]
    tid = game[side]["team_id"]
    return (
        [row for row in box[part] if row["team_id"] == tid]
        for part in ("batting", "pitching")
    )


def _player(line, fast):
    if fast:
        return line["player_id"], line["name"]
    obj = line["player"]
    if isinstance(obj, str):
        return line.get("player_id"), obj
    return obj.get("id"), obj["name"]


def _appearances(game, plays, fast):
    bat = defaultdict(Counter)
    bf = Counter()
    names = {}
    previous = -1
    for seq, p in enumerate(plays, 1):
        side = {"top": "away", "bottom": "home"}[p["half"]]
        state = 2 * (_number(p["inning"]) - 1) + int(side == "home")
        _require(state >= 0 and state - previous in (0, 1), "pa_order")
        previous = state
        if fast:
            _require(
                p["game_id"] == game["game_id"]
                and p["batting_team"] == game[side]["abbrev"],
                "pa_game",
            )
        else:
            _require(p["seq"] == seq, "pa_sequence")
        pid = p["batter"].get("id")
        name = normalize(p["batter"]["name"])
        _require(name and names.setdefault((side, name), pid) == pid, "pa_identity")
        result = p["result"].replace("-", "_")
        line = bat[side, name]
        line["pa"] += 1
        line["h"] += result in {"single", "double", "triple", "home_run"}
        line["hr"] += result == "home_run"
        line["doubles"] += result == "double"
        line["triples"] += result == "triple"
        line["k"] += result.startswith("strikeout")
        line["bb"] += result in {"walk", "intentional_walk"}
        bf[(p.get("pitcher") or {}).get("id")] += 1
    _require(previous // 2 + 1 == game["innings"], "pa_innings")
    return bat, names, bf


def _final(game, box, plays, source):
    """Reconcile PA outcomes with both batting and pitching records before exposing any grade."""
    fast = source == FAST
    meta = _metadata(game, source)
    if fast:
        _require(box["plate_appearances"] == len(plays), "pa_count")
        tids = {game[s]["team_id"] for s in ("home", "away")}
        _require(
            len(tids) == 2
            and all(
                r["team_id"] in tids
                for part in ("batting", "pitching")
                for r in box[part]
            ),
            "teams",
        )
    else:
        _require(box["game_id"] == meta["id"] and box["held"] is True, "box_missing")
    pa, names, bf = _appearances(game, plays, fast)
    batters, relief = [], {}
    seen, ids = set(), set()
    for side, other in (("away", "home"), ("home", "away")):
        hitters, _ = _sides(game, box, side, fast)
        _, pitchers = _sides(game, box, other, fast)
        slots = []
        totals = Counter()
        for r in hitters:
            pid, name = _player(r, fast)
            key = side, normalize(name)
            _require(key not in seen and key[1], "name_conflict")
            seen.add(key)
            pid = pid or names.get(key)
            _require(
                isinstance(pid, str)
                and pid
                and pid not in ids
                and names.get(key) in (None, pid),
                "player_id",
            )
            ids.add(pid)
            flag = r["starter" if fast else "substitute"]
            _require(isinstance(flag, (bool, int)) and flag in (0, 1), "role")
            starter = bool(flag) if fast else not flag
            slot = r["batting_order" if fast else "order"]
            if slot in (0, None) and not starter:
                slot = None
            else:
                _require(1 <= _number(slot) <= 9, "slot")
            if starter:
                slots.append(slot)
            observed = pa.pop(key, Counter())
            stats = {
                s: _number(r["so" if s == "k" else s]) for s in ("h", "bb", "k", "hr")
            }
            for s in ("pa", "doubles", "triples"):
                stats[s] = observed[s] if fast else _number(r[s])
            _require(all(v == observed[k] for k, v in stats.items()), "pa_vs_box")
            _require(
                stats["h"] + stats["k"]
                <= _number(r["ab"])
                <= stats["pa"] - stats["bb"],
                "ab_vs_pa",
            )
            totals.update(stats)
            totals["r"] += _number(r["r"])
            batters.append(
                dict(
                    team=meta[side],
                    player_id=pid,
                    name=name,
                    starter=starter,
                    slot=slot,
                    **stats,
                )
            )
        _require(sorted(slots) == list(range(1, 10)), "lineup")
        _require(
            totals["r"] == game[side]["runs"]
            and totals["h"] == game[side].get("hits", totals["h"]),
            "game_vs_box",
        )
        flags = [p["starter" if fast else "started"] for p in pitchers]
        _require(all(f in (0, 1) for f in flags) and sum(flags) == 1, "pitchers")
        outs = sum(_number(p["outs"]) for p in pitchers)
        full = 3 * game["innings"]
        lower = (
            full - 3
            if side == "home" and game[side]["runs"] > game[other]["runs"]
            else full
        )
        _require(lower <= outs <= full, "shortened")
        for k in ("h", "hr", "bb", "k"):
            _require(
                sum(_number(p["so" if k == "k" else k]) for p in pitchers) == totals[k],
                "pitching_vs_batting",
            )
        if fast:
            pids = [p.get("player_id") for p in pitchers]
            if not all(pids) or len(set(pids)) != len(pids):
                continue
            counts = [bf[pid] for pid in pids]
        else:
            if any(p.get("bf") is None for p in pitchers):
                continue
            counts = [_number(p["bf"]) for p in pitchers]
        if sum(counts) == totals["pa"]:
            relief[meta[other]] = sum(n for n, start in zip(counts, flags) if not start)
    _require(not pa, "unmatched_batter")
    batters.sort(key=lambda r: (r["team"], r["player_id"]))
    return dict(meta, batters=batters, relief=relief if len(relief) == 2 else {})


def _fixture(identity):
    return ":".join(identity)


def _grades(game):
    return sorted(
        (
            b["team"],
            normalize(b["name"]),
            b["starter"],
            b["pa"],
            b["h"],
            b["doubles"],
            b["triples"],
            b["hr"],
            b["bb"],
            b["k"],
        )
        for b in game["batters"]
    )


def _remember(client, identity, state, game=None):
    """Append amendments. A later invalid record can quarantine an earlier grade."""
    db = client.db
    key = _fixture(identity)
    body = _encode(game) if game is not None else None
    digest = _digest(body.encode()) if body else None
    with db:
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute(
            """SELECT state,digest,source,body FROM revisions WHERE fixture=?
            ORDER BY revision DESC LIMIT 1""",
            (key,),
        ).fetchone()
        if previous and previous[:2] == (state, digest):
            return "unchanged"
        if previous and previous[0] == "valid":
            old = json.loads(previous[3])
            if previous[2] != client.source:
                if state == "unverified":
                    return "unchanged"  # Cached primary gap cannot invalidate a verified backup.
                if game and _grades(game) != _grades(old):
                    state, digest, body = "grade_conflict", None, None
            elif game and game["id"] != old["id"]:
                state, digest, body = "id_conflict", None, None
        db.execute(
            """INSERT INTO revisions(fixture,received,source,state,digest,body,receipts)
            VALUES(?,?,?,?,?,?,?)""",
            (
                key,
                _clock().isoformat(),
                client.source,
                state,
                digest,
                body,
                _encode(client.ids),
            ),
        )
    return state if state != "valid" or not previous else "amended"


def games(as_of=None):
    """One latest fully reconciled game per unambiguous fixture, optionally as received."""
    if not DB.exists():
        return
    stop = _utc(as_of).isoformat() if as_of is not None else "9999"
    with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for body, received, digest in db.execute(
            """SELECT body,received,digest FROM revisions
            WHERE state='valid' AND revision IN (SELECT max(revision) FROM revisions
              WHERE received<=? GROUP BY fixture) ORDER BY fixture""",
            (stop,),
        ):
            if _digest(body.encode()) != digest:
                raise ValueError("playerfeed checksum mismatch")
            yield dict(json.loads(body), received=received, digest=digest)


def _slate(client, day):
    if client.source == BDA:
        _require(day == _clock().date() - DAY, "outside_window")
        rows = client.fetch(f"?date={day}&per_page=50")
        _require(isinstance(rows, list) and len(rows) < 50, "bad_slate")
        _require(all(r["date"] == str(day) for r in rows), "wrong_day")
        return rows
    monday = day - day.weekday() * DAY
    params = {
        "season": day.year,
        "season_type": "regular",
        "from": str(monday),
        "to": str(monday + 6 * DAY),
        "limit": 200,
        "league": "mlb",
    }
    data = client.fetch("get_games", params)
    rows = data["games"]
    _require(not data.get("next_offset") and len(rows) == data["count"], "partial_week")
    return [r for r in rows if r["date"] == str(day)]


def _inspect(client, row, identity, expected):
    if client.source == BDA:
        meta = _metadata(row, BDA)
        if expected is not None:
            _require(
                abs(_utc(meta["start"]) - expected) <= timedelta(minutes=15),
                "start_conflict",
            )
        gid = meta["id"]
        box = client.fetch(f"/{gid}/boxscore")
        plays = client.fetch(f"/{gid}/plays")
        return _final(row, box, plays, BDA)
    # A previously cached schedule can still say "scheduled". Revalidate the final
    # including the original teams and start time from get_game, before reading plays.
    args = {"league": "mlb", "game_id": row["game_id"]}
    box = client.fetch("get_game", args)
    current = box["game"]
    meta = _metadata(current, FAST)
    _require(
        meta["id"] == row["game_id"] and _identity(current) == identity, "week_identity"
    )
    _require(
        abs(_utc(meta["start"]) - expected) <= timedelta(minutes=15), "start_conflict"
    )
    data = client.fetch("get_plate_appearances", dict(args, limit=200))
    plays = data["plate_appearances"]
    _require(not data.get("next_offset") and data["count"] == len(plays), "partial_pa")
    return _final(current, box, plays, FAST)


BAD_DATA = (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError)
BLOCK = {"suspended", "postponed", "cancelled", "canceled", "abandoned"}


def _collect(client, day, wanted, blocked, counts, targets):
    client.ids = []
    client.recheck = client.source == BDA and any(k[0] == str(day) for k in targets)
    try:
        rows = _slate(client, day)
    except Unavailable as exc:
        counts[str(exc)] += 1
        return
    except BAD_DATA:
        counts["schedule_schema"] += 1
        return
    slate = client.ids[:]
    fixtures = defaultdict(list)
    for r in rows:
        try:
            fixtures[_identity(r)].append(r)
        except BAD_DATA:
            counts["unknown_fixture"] += 1
    counts["listed"] += len(rows)
    for identity, candidates in sorted(
        fixtures.items(), key=lambda item: item[0] not in targets
    ):
        client.ids = slate[:]
        client.recheck = client.source == BDA and identity in targets
        if client.source == FAST and identity not in wanted:
            continue
        if identity in blocked:
            continue
        row = candidates[0]
        if len(candidates) != 1 or str(row.get("status")) in BLOCK:
            reason = "ambiguous" if len(candidates) != 1 else row["status"]
            _remember(client, identity, reason)
            blocked.add(identity)
            counts[reason] += 1
            if identity in targets:
                wanted[identity] = targets[identity]
            continue
        try:
            game = _inspect(client, row, identity, targets.get(identity))
        except Unavailable as exc:
            counts[str(exc)] += 1
            if client.halted:
                break
        except BAD_DATA as exc:
            reason = (
                str(exc)
                if isinstance(exc, ValueError) and re.fullmatch("[a-z_]+", str(exc))
                else "schema"
            )
            counts[reason] += 1
            if reason in {
                "nonregular",
                "nonstandard",
                "tie",
                "shortened",
                "disputed",
                "date_mismatch",
                "start_conflict",
                "week_identity",
            }:
                _remember(client, identity, reason)
                blocked.add(identity)
                if identity in targets:
                    wanted[identity] = targets[identity]
            elif reason not in {"nonfinal", "box_missing"}:
                if (
                    _remember(client, identity, "unverified") != "unchanged"
                    and identity in targets
                ):
                    wanted[identity] = targets[identity]
        else:
            update = _remember(client, identity, "valid", game)
            counts[update] += 1
            if update in {"grade_conflict", "id_conflict"}:
                blocked.add(identity)
                if identity in targets:
                    wanted[identity] = targets[identity]
            else:
                wanted.pop(identity, None)


def refresh(now, targets):
    """Call once in the Eastern afternoon. Never contact an API in historical replay."""
    now = _utc(now)
    yesterday = now.date() - DAY
    if yesterday.year < 2027 or not 3 <= yesterday.month <= 11:
        return {"state": "offseason"}
    if now.date() != _clock().date() or now.hour < 10:
        return {"state": "outside_window"}
    by_fixture = defaultdict(set)
    for target in targets:
        day = date.fromisoformat(target["day"])
        if yesterday - 13 * DAY <= day <= yesterday:
            by_fixture[(target["day"], target["home"], target["away"])].add(
                _utc(target["start"])
            )
    wanted = {k: next(iter(v)) for k, v in by_fixture.items() if len(v) == 1}
    targets = wanted.copy()
    secrets = {source: _key(source) for source in BASE}
    result = {
        "state": "checked",
        "day": str(yesterday),
        "ambiguous_targets": len(by_fixture) - len(wanted),
        "configured": {s: bool(key) for s, key in secrets.items()},
    }
    if not any(secrets.values()):
        return dict(result, state="missing_or_unsafe_keys")
    DB.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + 220
    with closing(sqlite3.connect(DB)) as db:
        DB.chmod(0o600)
        db.executescript(SCHEMA)
        blocked = set(by_fixture) - set(targets)
        # Schedule ambiguity supersedes any earlier single-fixture assumption.
        for identity in blocked:
            _remember(Client(db, "targets", None, deadline), identity, "ambiguous")
        for (
            key,
            state,
        ) in db.execute("""SELECT fixture,state FROM revisions WHERE revision IN
                (SELECT max(revision) FROM revisions GROUP BY fixture)"""):
            identity = tuple(key.split(":"))
            if state == "valid":
                wanted.pop(identity, None)
            elif state != "unverified":
                blocked.add(identity)
        for source, key in secrets.items():
            if not key:
                continue
            client = Client(db, source, key, deadline)
            counts = Counter()
            if source == BDA:
                _collect(client, yesterday, wanted, blocked, counts, targets)
            else:
                days = {date.fromisoformat(k[0]) for k in wanted if k not in blocked}
                for day in sorted(days, reverse=True):
                    _collect(client, day, wanted, blocked, counts, targets)
                    if client.halted:
                        break
            if (
                client.halted
                or any(k.startswith("http_") for k in counts)
                or any(
                    counts.get(k)
                    for k in (
                        "schedule_schema",
                        "schema",
                        "unknown_fixture",
                        "already_attempted",
                        "truncated",
                        "invalid_envelope",
                        "bad_slate",
                        "malformed",
                        "credential_echo",
                        "receipt_hash",
                        "wrong_day",
                        "partial_week",
                    )
                )
            ):
                result["state"] = "incomplete"
            result[source] = {"cost_reserved": client.used, "coverage": dict(counts)}
        result["pending"] = len(set(wanted) - blocked)
        result["quarantined"] = len(set(wanted) & blocked)
        if result["pending"] or result["quarantined"] or result["ambiguous_targets"]:
            result["state"] = "incomplete"
    return result
