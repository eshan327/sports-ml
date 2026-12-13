"""H09. Link H07b revisions to changed-minute pairs and independently checked labels."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import UTC, datetime, timedelta
from io import TextIOWrapper
from itertools import groupby
import json
import math
from pathlib import Path
import random
import re
from tempfile import TemporaryDirectory
import unicodedata
from zipfile import ZipFile
from zoneinfo import ZoneInfo

import duckdb

from . import baseball, fetch, lineups
from .contracts import devig, overround
from .teams import SMARTSTAKE, TEAMS

OUT = Path("data/props")
SOURCE = "https://huggingface.co/datasets/SmartStake/mlb-player-props"
REV = "7cedfd3fe29f2de4f675039410a48160739323fc"
RETRO = "https://www.retrosheet.org/downloads/2026/2026csvs.zip"
RETRO_SHA = "6d63c69145d9bb09c61299c18c2db3b14d8bb9cf8ff57350c81729ff24d68ed5"
SCHEDULE = Path("data/raw/games.parquet")
PANELS = Path("data/lineups/panels.jsonl")
EAST = ZoneInfo("America/New_York")
MIN = timedelta(minutes=1)
SHA = {
    "mon=2026-03/part-000.parquet": "c1058237807fbd39306a3b5091460cf4c02e63948e457e3c0a2a3b1aa4e0fba3",
    "mon=2026-04/part-000.parquet": "d3eb5e15fa0309ea5b1e698daf40d32d9f6376b0600eb60a07451a12668ceebd",
    "mon=2026-04/part-001.parquet": "af9938e78c3bf9ee5cda96cd646da7671e547bfbf1763f3c14c8ef53bdd97aad",
    "mon=2026-04/part-002.parquet": "aab964eb77b573a3f1552ae89b0e9447fd9bb8b342370d2578f51c3ebabfa2b4",
    "mon=2026-04/part-003.parquet": "e96441885d057603d4b88ede94e676a3d4cbe56e720b370a3d094e59327f4b92",
    "mon=2026-04/part-004.parquet": "69b645f171c5824ae8f2f5cc6a24b652a7436d7d6a805b0b0b70310080c33188",
    "mon=2026-05/part-000.parquet": "89ae9088c8e9b4c5c836dea3c7b974bb88c09b88448d69273f2aa28dcbaaa24f",
    "mon=2026-05/part-001.parquet": "f501494c33f392d741a249a9b2343a9541fd2670ecd9856612d92586ab5c8dce",
    "mon=2026-05/part-002.parquet": "e30429626ff7a67de411747e1aa71a1831ed2f6b00cebdf187a339d6fdc4cdd1",
    "mon=2026-05/part-003.parquet": "cf3d3e6d53bff65265e81463cb9d5d57a27017d691ded4fe285bdc3896dd8dd1",
    "mon=2026-05/part-004.parquet": "1e977f189be9d0e3c1cc080db71fb21d259d2f67376d864302ef7c8aef33a5bf",
    "mon=2026-05/part-005.parquet": "76b125153f7fa69bdcabd454d7160dc1df0fcd8f239aabc76e9160c081e41949",
    "mon=2026-05/part-006.parquet": "a4e6015c7eb73b6e55120d5d3ed4ed99743ca217b4d81b72c5503c09b7dcf016",
    "mon=2026-06/part-000.parquet": "616dccd4e06c3138942236eed2531ade8db7d13c93f5f6babca504be40aba7d6",
    "mon=2026-06/part-001.parquet": "dc9c09351caf0976bbc46990713a8c37c62ed14a42fdea71202fb9ada827bb74",
    "mon=2026-06/part-002.parquet": "1b5db24a71e7a237f2f76bab0bbb619602b0693cac801766b13e2ac90562c37c",
    "mon=2026-06/part-003.parquet": "c9e1138e9b4776fbe635b4bde94fa6bf01ea09e3a35f553fa706b2e3d545ebd1",
}


def prepare(offline=False):
    OUT.mkdir(parents=True, exist_ok=True)

    def get(part):
        path = OUT / part.replace("/", "-")
        url = RETRO if part == "2026csvs.zip" else f"{SOURCE}/resolve/{REV}/{part}"
        expected = SHA.get(part, RETRO_SHA)
        if not offline and not path.exists():
            with TemporaryDirectory(dir=OUT) as folder:
                tmp = Path(folder) / path.name
                fetch.curl(url, tmp)
                if fetch.checksum(tmp) != expected:
                    raise ValueError(f"Upstream change to {part}")
                tmp.replace(path)
        if fetch.checksum(path) != expected:
            raise ValueError(f"Unexpected checksum for {path}")
        return str(path)

    get("2026csvs.zip")
    with ThreadPoolExecutor(3) as pool:
        return list(pool.map(get, SHA))


def normalize(name):
    folded = unicodedata.normalize("NFKD", name.casefold()).encode("ascii", "ignore").decode()
    return re.sub("[^a-z]", "", re.sub(r"\s+(jr|sr|ii|iii|iv)\.?$", "", folded))


def first_change(ticks):
    previous = None
    for stamp, group in groupby(ticks, key=lambda t: t[0]):
        values = {t[1:] for t in group}
        if len(values) != 1:
            previous = None
            continue
        price, suspended, alt, post = values.pop()
        if suspended is not False or alt is not False or not price or not math.isfinite(price) or price <= 1.02:
            previous = None
            continue
        if (previous and post <= stamp < post + timedelta(seconds=150)
                and stamp - previous[0] <= timedelta(seconds=150)
                and abs(1/price - 1/previous[1]) >= .01):
            return dict(at=stamp, initial_over=price, prior=previous[1],
                        pick="over" if price < previous[1] else "under")
        previous = stamp, price
    raise ValueError("Cannot recover H07b move")


def reconstruct(db, offline):
    expected = json.loads(Path("research/runs/lineups.json").read_bytes())["panels_sha256"]
    if fetch.checksum(PANELS) != expected:
        raise ValueError("H07b panels differ from the archived run")
    with PANELS.open() as f:
        movers = [r for r in map(json.loads, f) if "post" in r["moves"]]
    sample = {(r["game"], r["player"]): r for r in movers if r["date"] < "2026-07"}
    db.execute("CREATE TEMP TABLE wanted(game_id VARCHAR, player_id BIGINT, event_id VARCHAR)")
    db.executemany("INSERT INTO wanted VALUES (?,?,?)", [(g, i, r["post"]) for (g, i), r in sample.items()])
    db.read_parquet(lineups.prepare(offline)).create_view("posts")
    rows = db.sql("""
        SELECT game_id, player_id, player, ts, odds, is_suspended, is_alt, tweet_ts
        FROM posts JOIN wanted USING(game_id,player_id,event_id)
        WHERE book='draftkings' AND market='bases' AND line=1.5 AND side='over' AND ts IS NOT NULL
        ORDER BY game_id, player_id, ts
    """).fetchall()
    events = []
    for key, group in groupby(rows, key=lambda r: r[:2]):
        ticks = list(group)
        names = {r[2] for r in ticks}
        source = sample[key]
        event = dict(game=key[0], player_id=key[1], post=source["post"], date=source["date"])
        if len(names) != 1:
            event["status"] = "ambiguous_player"
        else:
            event.update(name=normalize(names.pop()), **first_change([r[3:] for r in ticks]))
        events.append(event)
    if len(events) != len(sample):
        raise ValueError("Missing H07b movers")
    return events, len(movers)


def sources(db, paths):
    db.read_parquet(paths).create_view("quotes")
    n_rows = db.sql("SELECT count(*) FROM quotes").fetchone()[0]
    rows = db.sql("""
        SELECT game_id, player, start_time, ts, side, odds, result, won FROM quotes
        SEMI JOIN wanted USING(game_id) WHERE market='player bases' AND line=1.5
        AND book='draftkings' AND side IN ('over','under')
    """)
    streams, starts, names = defaultdict(list), defaultdict(set), defaultdict(set)
    for batch in iter(lambda: rows.fetchmany(10000), []):
        for game, player, start, stamp, side, price, stat, won in batch:
            key = game, normalize(player)
            streams[key].append((stamp, side, price, stat, won))
            starts[game].add(start)
            names[key].add(player)
    schedules = defaultdict(list)
    if fetch.checksum(SCHEDULE) != "0bfa4128fd262cc628843e46dc60b4790e8a68c7e303e306a6452bc4fd5b2f36":
        raise ValueError("Schedule release changed")
    for day, h, a, epoch in db.sql("""
        SELECT date, home_team, away_team, epoch(start_time_utc)
        FROM 'data/raw/games.parquet' WHERE season=2026
    """).fetchall():
        if h in TEAMS and a in TEAMS and epoch is not None:
            sides = TEAMS[h], TEAMS[a]
            for club in sides:
                schedules[day, club].append((sides, datetime.fromtimestamp(epoch, UTC).replace(tzinfo=None)))
    return n_rows, streams, starts, names, schedules


def retro():
    fixtures, players, results = defaultdict(list), defaultdict(set), defaultdict(list)
    with ZipFile(OUT / "2026csvs.zip") as archive:
        def read(table):
            with archive.open("2026" + table + ".csv") as stream:
                yield from csv.DictReader(TextIOWrapper(stream, encoding="latin1"))
        for r in read("gameinfo"):
            if r["gametype"] == "regular":
                for club in (r["hometeam"], r["visteam"]):
                    fixtures[r["date"], club].append(r)
        for r in read("allplayers"):
            players[r["team"], normalize(r["first"] + " " + r["last"])].add(r["id"])
        for r in read("batting"):
            if r["gametype"] == "regular" and r["stattype"] == "value":
                results[r["gid"], r["team"], r["id"]].append(r)
    return fixtures, players, results


def fixture(event, starts, schedules, fixtures):
    team, when = event["post"].split("~")
    codes = {code for name, code in SMARTSTAKE.items() if name == team or name.endswith(" " + team)}
    if len(codes) != 1:
        return "ambiguous_team"
    if len(starts) != 1 or None in starts:
        event["listed_starts"] = sorted(str(t) for t in starts)
        return "ambiguous_start"
    start, club = next(iter(starts)), codes.pop()
    day = start.replace(tzinfo=UTC).astimezone(EAST).date()
    if datetime.fromisoformat(when).replace(tzinfo=UTC).astimezone(EAST).date() != day:
        return "date_mismatch"
    schedule = schedules[day.isoformat(), club]
    games = fixtures[day.strftime("%Y%m%d"), club]
    if len(schedule) != 1 or len(games) != 1:
        return "ambiguous_fixture"
    (home, away), listed = schedule[0]
    game = games[0]
    if ((home, away) != (game["hometeam"], game["visteam"]) or game["number"] != "0"
            or abs(start - listed) > 15*MIN):
        return "fixture_mismatch"
    cutoff = min(listed, start)
    if event["at"] >= cutoff - 15*MIN:
        return "too_late"
    event.update(start=cutoff, gid=game["gid"], home=home, away=away)
    return None


def pair(ticks, start, stop, gap=0, final=False):
    """Minute labels are lower bounds. Only complete bins are observable."""
    minutes = defaultdict(lambda: defaultdict(set))
    for ts, side, price in ticks:
        if ts is not None and start <= ts and ts + MIN <= stop:
            minutes[ts][side].add(price)
    latest = {}
    for ts in sorted(minutes):
        for side, prices in minutes[ts].items():
            latest[side] = ts, prices
        if not final and len(latest) == 2 and abs(latest["over"][0]-latest["under"][0]) <= gap*MIN:
            break
    if len(latest) < 2:
        return dict(state="missing")
    labels, values = zip(*(latest[side] for side in ("over", "under")))
    if abs(labels[0]-labels[1]) > gap*MIN:
        return dict(state="asynchronous")
    if any(len(v) != 1 for v in values):
        return dict(state="conflict")
    odds = [next(iter(v)) for v in values]
    if any(v is None or not math.isfinite(v) or v <= 1.02 for v in odds) or not 0 <= overround(odds) <= .2:
        return dict(state="invalid")
    return dict(state="ok", known=max(labels)+MIN, labels=labels, prices=odds, p_over=devig(odds)[0])


def freeze(event, ticks, gap):
    begin = event["at"].replace(second=0, microsecond=0) + MIN
    stop = event["start"] - 15*MIN
    first = pair(ticks, begin, min(stop, begin + 5*MIN), gap)
    view = {"first": first}
    if first["state"] == "ok":
        later = first["known"] + MIN
        view["repeat"] = pair(ticks, later, min(stop, later + 5*MIN), gap)
        view["mark"] = pair(ticks, stop - 5*MIN, stop + 10*MIN, 2, final=True)
    return view


def grade(event, games, players, results, ticks):
    if games["suspend"] or games["forfeit"] or int(games["innings"]) < 9:
        return "nonstandard"
    matches = [(club, pid) for club in (event["home"], event["away"])
               for pid in players[club, event["name"]]]
    if len(matches) != 1:
        return "roster_unmatched"
    club, pid = matches[0]
    lines = results[event["gid"], club, pid]
    if len(lines) != 1 or lines[0]["b_seq"] != "1" or int(lines[0]["b_pa"] or 0) < 1:
        return "unverified_starter"
    r = lines[0]
    total = int(r["b_h"]) + int(r["b_d"]) + 2 * int(r["b_t"]) + 3 * int(r["b_hr"])
    reported = {v for _, _, _, v, _ in ticks if v is not None}
    event.update(team=club, retro_player=pid, retro_bases=total, publisher_stats=sorted(reported))
    if not reported:
        return "missing_result"
    if reported != {total} or any(won is not None and won != ((total > 1.5) == (side == "over"))
                                  for _, side, _, _, won in ticks):
        return "conflicting_grade"
    event["bases"] = total
    return "graded"


def match(events, inputs, retro_inputs):
    _, streams, starts, names, schedules = inputs
    fixtures, players, results = retro_inputs
    by_id = {r["gid"]: r for rows in fixtures.values() for r in rows}
    counts = Counter((e["game"], e.get("name")) for e in events)
    for e in events:
        if "status" in e:
            continue
        key = e["game"], e["name"]
        if not streams[key]:
            e["status"] = "no_contract"
            continue
        if counts[key] != 1 or len(names[key]) != 1:
            e["status"] = "name_conflict"
            continue
        reason = fixture(e, starts[e["game"]], schedules, fixtures)
        if reason:
            e["status"] = reason
            continue
        prices = [r[:3] for r in streams[key]]
        e["strict"] = freeze(e, prices, 0)
        e["async"] = freeze(e, prices, 2)
        e["status"] = grade(e, by_id[e["gid"]], players, results, streams[key])


def sample(rows):
    return dict(positions=len(rows), games=len({r["game"] for r in rows}), dates=len({r["date"] for r in rows}))


def distribution(rows, values):
    """Equal positions, block resampling by UTC post date."""
    result = sample(rows)
    if not rows:
        return result
    result["mean"] = math.fsum(values) / len(values)
    dates = defaultdict(list)
    for e, v in zip(rows, values, strict=True):
        dates[e["date"]].append(v)
    if len(dates) > 1:
        rng = random.Random(909)
        chunks = [(sum(v), len(v)) for _, v in sorted(dates.items())]
        draws = []
        for _ in range(2000):
            draw = rng.choices(chunks, k=len(chunks))
            draws.append(sum(a for a, _ in draw) / sum(b for _, b in draw))
        draws.sort()
        result["date_ci95"] = [draws[49], draws[1949]]
    return result


def payout(rows, side, price):
    graded = [r for r in rows if r["status"] == "graded"]
    values = [price(r) * int((r["bases"] > 1.5) == (side(r) == 0)) - 1 for r in graded]
    return dict(distribution(graded, values), ungraded=len(rows)-len(graded),
                net=math.fsum(values), net_after_cost=math.fsum(values)-.01*len(graded))


def summarize(rows, mode):
    initial = [e for e in rows if e[mode]["first"]["state"] == "ok"]
    repeat = [e for e in initial if e[mode]["repeat"]["state"] == "ok"]
    mark = [e for e in initial if e[mode]["mark"]["state"] == "ok"]
    summary = dict(first=sample(initial), repeated=sample(repeat),
                   first_states=dict(Counter(e[mode]["first"]["state"] for e in rows)),
                   repeat_states=dict(Counter(e[mode]["repeat"]["state"] for e in initial)),
                   mark_states=dict(Counter(e[mode]["mark"]["state"] for e in initial)))
    for direction in ("follow", "opposite"):
        def side(e):
            return int((e["pick"] == "under") == (direction == "follow"))

        def price(e):
            return e[mode]["first"]["prices"][side(e)]

        kept = [e for e in repeat if e[mode]["repeat"]["prices"][side(e)] >= price(e)]
        marks = []
        for e in mark:
            p = e[mode]["mark"]["p_over"]
            marks.append((1-p if side(e) else p)*price(e)-1)
        summary[direction] = dict(initial=payout(initial, side, price),
                                  delayed=payout(kept, side, price), survived=sample(kept),
                                  worse=len(repeat)-len(kept), late_value=distribution(mark, marks))
    return summary


def run(offline=False):
    paths = prepare(offline)
    with duckdb.connect(config={"threads": 3}) as db:
        events, n = reconstruct(db, offline)
        inputs = sources(db, paths)
    match(events, inputs, retro())
    aligned = [e for e in events if "strict" in e]
    details = OUT / "events.jsonl"
    with details.open("w") as out:
        for e in events:
            print(json.dumps(e, default=str, allow_nan=False, sort_keys=True), file=out)
    report = dict(credit=baseball.CREDIT, source=f"{SOURCE}/tree/{REV}",
                  attribution="SmartStake (2026), MLB Player Prop Odds and Results and MLB Lineup Reactions, "
                              "CC BY 4.0. Matched player, price and result summaries.",
                  sha256=SHA, retro=RETRO, retro_sha256=RETRO_SHA,
                  protocol=fetch.checksum(Path("research/protocol-v8.md")),
                  h07b_sha256=fetch.checksum(PANELS), schedule_sha256=fetch.checksum(SCHEDULE),
                  events_sha256=fetch.checksum(details), archive_rows=inputs[0], all_movers=n,
                  outside_sample=n-len(events), eligible=sample(events), aligned=sample(aligned),
                  status=dict(Counter(e["status"] for e in events)),
                  over_at_trigger=payout(aligned, lambda _: 0, lambda r: r["initial_over"]),
                  strict=summarize(aligned, "strict"), asynchronous=summarize(aligned, "async"))
    (OUT / "props.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    r = run(parser.parse_args().offline)
    print(json.dumps({k: v for k, v in r.items() if k != "sha256"}, indent=2))
