"""Read a pinned Retrosheet season CSV ZIP for independent P02 settlement checks."""

import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from io import TextIOWrapper
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile

from .teams import TEAMS

_YEAR = "2027"
_STATS = ("pa", "h", "d", "t", "hr")
_CLUBS = set(TEAMS.values())


def _rows(archive, table):
    name = _YEAR + table + ".csv"
    if archive.namelist().count(name) != 1:
        raise ValueError(f"Missing or ambiguous Retrosheet member {name}")
    with (
        archive.open(name) as raw,
        TextIOWrapper(raw, encoding="latin1", newline="") as stream,
    ):
        rows = csv.DictReader(stream, strict=True)
        if not rows.fieldnames or len(set(rows.fieldnames)) != len(rows.fieldnames):
            raise ValueError(f"Invalid Retrosheet header in {name}")
        for r in rows:
            if None in r or None in r.values():
                raise ValueError(f"Malformed record in {name}")
            yield r


def _check(condition):
    if not condition:
        raise ValueError("Unverified fixture")


def _number(value):
    _check(value.isascii() and value.isdecimal())
    return int(value)


def _verified(info, teams, lines, players, plays):
    gid, home, away = info["gid"], info["hometeam"], info["visteam"]
    day = date.fromisoformat(info["date"])
    _check(info["season"] == str(day.year) == _YEAR and info["gametype"] == "regular")
    _check(
        home != away
        and {home, away} <= _CLUBS
        and info["number"] == "0"
        and gid == home + info["date"] + "0"
        and info["site"]
    )
    _check(
        not info["suspend"]
        and not info["forfeit"]
        and info["htbf"] in ("", "false")
        and info["innings"] == "9"
        and info["lineups"] == info["box"] == info["pbp"] == "y"
    )
    runs = {home: _number(info["hruns"]), away: _number(info["vruns"])}
    _check(
        runs[home] != runs[away]
        and info["wteam"] == max(runs, key=runs.get)
        and info["lteam"] == min(runs, key=runs.get)
    )
    box = {r["team"]: r for r in teams}
    _check(len(teams) == 2 and set(box) == set(runs))
    outs = _number(box[home]["p_ipouts"])
    other = _number(box[away]["p_ipouts"])
    _check(outs >= 27 and outs % 3 == 0)
    _check(outs - 3 <= other <= outs if runs[home] > runs[away] else other == outs)
    for r in teams + lines:
        team = r["team"]
        _check(
            team in runs
            and r["opp"] == (away if team == home else home)
            and r["vishome"] == ("h" if team == home else "v")
            and r["tie"] == "0"
        )
        _check(
            all(
                r[k] == info[k]
                for k in ("date", "number", "site", "gametype", "box", "pbp")
            )
        )

    # Total every PA directly from plays before comparing player or team statistics.
    events = defaultdict(Counter)
    seen = set()
    for p in plays:
        _check(p["gametype"] == "regular" and p["pa"] in ("0", "1"))
        if p["pa"] == "0":
            continue
        n = _number(p["pn"])
        _check(n not in seen)
        seen.add(n)
        s, d, t, hr = (_number(p[f]) for f in ("single", "double", "triple", "hr"))
        _check(s + d + t + hr <= 1)
        events[p["batteam"], p["batter"]].update(
            pa=1, h=s + d + t + hr, d=d, t=t, hr=hr
        )

    batters, starters, ids = [], [], set()
    totals = defaultdict(Counter)
    for r in lines:
        team, pid = r["team"], r["id"]
        _check(pid and pid not in ids and len(players[team, pid]) == 1)
        ids.add(pid)
        (name,) = players[team, pid]
        stats = {k: _number(r["b_" + k]) for k in _STATS}
        recorded = events.pop((team, pid), Counter())
        _check(name and all(stats[k] == recorded[k] for k in _STATS))
        starter = r["b_seq"] == "1"
        if starter:
            slot = _number(r["b_lp"])
            _check(1 <= slot <= 9 and box[team][f"start_l{slot}"] == pid)
            starters.append(team)
        totals[team].update(stats)
        totals[team]["r"] += _number(r["b_r"])
        batters.append(
            dict(
                name=name,
                team=team,
                player_id=pid,
                starter=starter,
                pa=stats["pa"],
                h=stats["h"],
                doubles=stats["d"],
                triples=stats["t"],
                hr=stats["hr"],
            )
        )
    _check(not events and Counter(starters) == {home: 9, away: 9})
    for team, opp in ((home, away), (away, home)):
        _check(totals[team]["r"] == runs[team] and totals[team]["pa"] >= 24)
        for k, value in totals[team].items():
            field = "p_bfp" if k == "pa" else "p_" + k
            _check(_number(box[team]["b_" + k]) == value == _number(box[opp][field]))
    return dict(
        id=gid,
        source="retrosheet",
        day=day.isoformat(),
        home=home,
        away=away,
        start=None,
        batters=sorted(batters, key=lambda b: (b["team"], b["player_id"])),
    )


def _read(archive):
    info, counts, players = {}, Counter(), defaultdict(list)
    for r in _rows(archive, "gameinfo"):
        info[r["gid"]] = r
        counts[r["gid"]] += 1
        for side in ("hometeam", "visteam"):
            counts[r["date"], r[side]] += 1
    for r in _rows(archive, "allplayers"):
        players[r["team"], r["id"]].append((r["first"] + " " + r["last"]).strip())
    teams, lines = defaultdict(list), defaultdict(list)
    for table, index in (("teamstats", teams), ("batting", lines)):
        for r in _rows(archive, table):
            if r["stattype"] == "value":
                index[r["gid"]].append(r)
    result = {}
    for gid, plays in groupby(_rows(archive, "plays"), lambda p: p["gid"]):
        r = info.get(gid)
        if not r or counts[gid] != 1:
            result.pop(gid, None)
            continue
        counts[gid] += 1  # Reject any second, disjoint block of plays for this game.
        if any(counts[r["date"], r[side]] != 1 for side in ("hometeam", "visteam")):
            continue
        try:
            result[gid] = _verified(r, teams[gid], lines[gid], players, plays)
        except (KeyError, ValueError):
            continue
    return list(result.values())


def games(path: Path, sha256: str) -> list[dict]:
    """Verify the exact local archive first. Return only unambiguous, reconciled 2027 finals."""
    with path.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
        if actual != sha256.lower():
            raise ValueError("Retrosheet ZIP SHA-256 mismatch")
        f.seek(0)
        with ZipFile(f) as archive:
            results = _read(archive)
    received = datetime.now(UTC).isoformat()
    for game in results:
        canonical = json.dumps([actual, game], sort_keys=True, separators=(",", ":"))
        game.update(
            received=received, digest=hashlib.sha256(canonical.encode()).hexdigest()
        )
    return results
