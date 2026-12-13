"""H17. Reconstruct price-only decisions, then grade a previously frozen panel."""

import json
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from itertools import groupby
from pathlib import Path

import duckdb

from . import archive, baseball, batters, fetch, props
from .contracts import devig
from .props import EAST, MIN, normalize
from .teams import TEAMS

OUT = Path("data/study")
SMART = (
    "draftkings",
    "fanduel",
    "betmgm",
    "betrivers",
    "pinnacle",
    "hard_rock",
    "bally_bet",
    "thescore",
)
SEPT = tuple("hardrock" if b == "hard_rock" else b for b in SMART)
SCHEDULE_SHA = "0bfa4128fd262cc628843e46dc60b4790e8a68c7e303e306a6452bc4fd5b2f36"


def sources(db, *, grading=False):
    """Project only the fields needed at each stage from pinned local inputs."""
    smart = {props.OUT / k.replace("/", "-"): sha for k, sha in props.SHA.items()}
    sept = {
        archive.OUT / k: sha
        for k, (_, sha) in archive.FILES.items()
        if k.endswith(".gz")
    }
    panel = json.loads(Path("research/runs/batters.json").read_text())["parquet_sha256"]
    pins = {
        **smart,
        **sept,
        props.SCHEDULE: SCHEDULE_SHA,
        **{batters.OUT / k: panel[k] for k in ("batters.parquet", "players.parquet")},
    }
    for path, sha in pins.items():
        if fetch.checksum(path) != sha:
            raise ValueError(f"H17 input differs from pinned vintage: {path}")
    db.execute("SET TimeZone = 'UTC'")
    db.read_parquet(list(map(str, smart))).create_view("raw_smart" if grading else "smart")
    db.read_csv(list(map(str, sept)), all_varchar=True).create_view("raw_september" if grading else "september")
    db.read_parquet(str(batters.OUT / "batters.parquet")).create_view("panel")
    db.read_parquet(str(batters.OUT / "players.parquet")).create_view("directory")
    db.read_parquet(str(props.SCHEDULE)).create_view("schedule")
    if grading:
        grading_tables(db)
    return {str(p): sha for p, sha in pins.items()}


def legs(later=False):
    # A minute is first knowable at its end. Opening fields and closing fields
    # in PropLine are different observations, possibly of different contracts.
    if later:
        period = "closing"
        window = "(known BETWEEN listed - INTERVAL 116 MINUTE AND listed - INTERVAL 5 MINUTE)"
        smart_books = sept_books = "('draftkings')"
    else:
        period = "opening"
        window = "known >= listed - INTERVAL 150 MINUTE AND known < listed - INTERVAL 60 MINUTE"
        smart_books, sept_books = SMART, SEPT
    return f"""
        SELECT 'smart' AS src, game_id AS event_id, player AS pname, player AS native_id,
               NULL::VARCHAR AS home_team, NULL::VARCHAR AS away_team, book,
               start_time AS listed, ts + INTERVAL 1 MINUTE AS known,
               side, odds AS price
        FROM smart
        WHERE market='player bases' AND line=1.5 AND side IN ('over','under')
          AND book IN {smart_books} AND player IS NOT NULL AND game_id IS NOT NULL
          AND date_trunc('minute',ts)=ts AND {window}
        UNION ALL
        SELECT 'september', event_id, player_name, player_id, home_team, away_team, bookmaker,
               commence_time::TIMESTAMPTZ::TIMESTAMP AS listed, {period}_at::TIMESTAMPTZ::TIMESTAMP AS known,
               lower(outcome_name), CASE WHEN {period}_price::INT >= 100 THEN 1+{period}_price::INT/100.
                            WHEN {period}_price::INT <= -100 THEN 1-100./{period}_price::INT END
        FROM september
        WHERE sport_key='baseball_mlb' AND market='batter_total_bases' AND {period}_point::DOUBLE=1.5
          AND bookmaker IN {sept_books} AND outcome_name IN ('Over','Under')
          AND player_id IS NOT NULL AND player_name IS NOT NULL AND event_id IS NOT NULL
          AND known < listed
    """


def observations(db, later=False):
    db.sql(f"""
        CREATE TEMP TABLE ticks AS
        SELECT src, event_id, native_id, book, known, min(pname) AS pname,
               min(home_team) AS home_team, min(away_team) AS away_team, min(listed) AS listed,
               min(price) FILTER (side='over') AS op, min(price) FILTER (side='under') AS up,
               coalesce(count(*)=2 AND min(pname)=max(pname) AND min(listed)=max(listed)
                   AND (src='smart' OR (min(home_team)=max(home_team) AND min(away_team)=max(away_team)))
                   AND isfinite(op) AND isfinite(up) AND op>1.02 AND up>1.02
                   AND 1/op + 1/up BETWEEN 1 AND 1.20, false) AS valid
        FROM ({legs(later)}) GROUP BY src, event_id, native_id, book, known
    """)


def candidates(db):
    """Keep the first qualifying pair even if a later record revises the schedule."""
    observations(db)
    db.sql("""
        CREATE TEMP VIEW target AS
        SELECT * FROM ticks WHERE book='draftkings'
          AND (src='september' OR known>=listed-INTERVAL 120 MINUTE)
    """)
    counts = {}
    for src, events, names, valid in db.sql("""
        SELECT src, count(DISTINCT event_id), count(DISTINCT (event_id,native_id)),
               count(DISTINCT (event_id,native_id)) FILTER(valid)
        FROM target GROUP BY src
    """).fetchall():
        counts[src] = dict(
            events=events, contracts=names, no_pair=names - valid, paired=valid
        )
    db.sql("""
        CREATE TEMP TABLE first_quotes AS
        SELECT * FROM target WHERE valid
        QUALIFY row_number() OVER(PARTITION BY src,event_id,native_id ORDER BY known)=1
    """)
    rows = {}
    for src, event, native, name, home, away, start, at, op, up in db.sql("""
        SELECT src,event_id,native_id,pname,home_team,away_team,listed,known,op,up FROM first_quotes
    """).fetchall():
        rows[src, event, native] = dict(
            source=src,
            event=event,
            native=native,
            name=name,
            fixture=(home, away),
            start=start.replace(tzinfo=UTC),
            at=at.replace(tzinfo=UTC),
            odds=[op, up],
            peers={},
            peer_at={},
            drift=None,
        )
    # The most recent peer update must itself be a valid pair. A newer
    # one-sided change invalidates an older pair. Own drift uses valid pairs only.
    for src, event, native, book, at, op, up, valid in db.sql("""
        SELECT a.src, a.event_id, a.native_id, b.book, b.known, b.op, b.up, b.valid
        FROM first_quotes a JOIN ticks b USING (src,event_id,native_id,listed,pname)
        WHERE (a.src='smart' OR (a.home_team=b.home_team AND a.away_team=b.away_team))
          AND ((b.book!='draftkings' AND b.known BETWEEN a.known-INTERVAL 5 MINUTE AND a.known)
            OR (b.book='draftkings' AND b.valid AND b.known<a.known AND b.known>=a.known-INTERVAL 30 MINUTE))
        QUALIFY row_number() OVER(PARTITION BY a.src,a.event_id,a.native_id,b.book ORDER BY b.known DESC)=1
        ORDER BY b.book
    """).fetchall():
        r = rows[src, event, native]
        if book == "draftkings":
            r["drift"] = devig(r["odds"])[0] - devig([op, up])[0]
        elif valid:
            r["peers"][book] = [op, up]
            r["peer_at"][book] = at.replace(tzinfo=UTC).isoformat()
    return list(rows.values()), counts


def lookup(db):
    # Only retrospective identity metadata for player-team seasons already
    # represented in completed games. No batting performance fields are read.
    names = defaultdict(dict)
    for pid, first, last, day in db.sql("""
        SELECT player_id,first_name,last_name,min(completed_date)
        FROM panel JOIN directory USING(player_id,team,season)
        GROUP BY player_id,first_name,last_name
    """).fetchall():
        key = normalize(f"{first} {last}")
        names[key][pid] = min(names[key].get(pid, day), day)
    clubs = defaultdict(list)
    for pid, team, day, done in db.sql("""
        SELECT DISTINCT player_id,team,game_date,completed_date FROM panel
        ORDER BY game_date DESC
    """).fetchall():
        clubs[pid].append((day, done, team))
    schedules = defaultdict(list)
    for day, h, a, start in db.sql("""
        SELECT date, home_team, away_team, start_time_utc::TIMESTAMP FROM schedule
        WHERE season='2026' AND season_type='regular'
    """).fetchall():
        if h not in TEAMS or a not in TEAMS:
            continue
        for club in (TEAMS[h], TEAMS[a]):
            schedules[day, club].append(
                (TEAMS[h], TEAMS[a], start.replace(tzinfo=UTC) if start else None)
            )
    return names, clubs, schedules


def identify(r, names, clubs, schedules):
    key = normalize(r["name"])
    day = r["start"].astimezone(EAST).date()
    cutoff = min(day, r["at"].astimezone(EAST).date()) - baseball.LAG
    if r["source"] == "smart" and not date(2026, 3, 1) <= day <= date(2026, 6, 30):
        return "outside_period"
    ids = [pid for pid, seen in names.get(key, {}).items() if seen <= cutoff]
    if len(ids) != 1:
        return "unknown_name" if not ids else "ambiguous_name"
    pid = ids[0]
    prior = [(d, t) for d, done, t in clubs.get(pid, []) if done <= cutoff]
    if not prior:
        return "no_prior_club"
    teams = {t for d, t in prior if d == prior[0][0]}
    if len(teams) != 1:
        return "ambiguous_club"
    team = teams.pop()
    matches = schedules.get((day.isoformat(), team), [])
    if len(matches) != 1:
        return "no_fixture" if not matches else "multiple_fixtures"
    home, away, start = matches[0]
    if start is None or abs(start - r["start"]) > 15 * MIN:
        return "clock_conflict"
    if r["source"] == "september" and tuple(TEAMS.get(t) for t in r["fixture"]) != (
        home,
        away,
    ):
        return "team_conflict"
    r.update(
        id=f"{r['source']}:{r['event']}:{key}",
        day=day.isoformat(),
        gid=f"{home}{day:%Y%m%d}0",
        player=pid,
        team=team,
        opponent=away if team == home else home,
        home=team == home,
    )
    return None


def match(rows, lookup_data):
    """Resolve collisions only from previously observed and simultaneous pairs."""
    rejects = defaultdict(Counter)
    used = set()
    mapping = defaultdict(set)
    by_game = defaultdict(set)
    selected = []
    for _, group in groupby(sorted(rows, key=lambda r: r["at"]), key=lambda r: r["at"]):
        batch = []
        for r in group:
            reason = identify(r, *lookup_data)
            if reason:
                rejects[r["source"]][reason] += 1
                continue
            mapping[r["source"], r["event"]].add(r["gid"])
            by_game[r["source"], r["gid"]].add(r["event"])
            batch.append(r)
        counts = Counter((r["gid"], r["player"]) for r in batch)
        for r in batch:
            src, gid = r["source"], r["gid"]
            k = (gid, r["player"])
            if len(mapping[src, r["event"]]) > 1 or len(by_game[src, gid]) > 1:
                rejects[src]["fixture_collision"] += 1
            elif k in used or counts[k] > 1:
                rejects[src]["player_collision"] += 1
            else:
                used.add(k)
                r.pop("fixture")
                r.update(at=r["at"].isoformat(), start=r["start"].isoformat())
                selected.append(r)
    return sorted(selected, key=lambda r: (r["at"], r["id"])), rejects


def prepare():
    OUT.mkdir(exist_ok=True, parents=True)
    with duckdb.connect(config={"threads": 3}) as db:
        inputs = sources(db)
        rows, counts = candidates(db)
        decisions, rejected = match(rows, lookup(db))
    for src, sample in counts.items():
        chosen = [r for r in decisions if r["source"] == src]
        sample.update(
            selected=len(chosen),
            excluded=dict(rejected[src]),
            dates=len({r["day"] for r in chosen}),
            games=len({r["gid"] for r in chosen}),
            by_month=dict(Counter(r["day"][:7] for r in chosen)),
            prior_day=sum(
                datetime.fromisoformat(r["at"]).astimezone(EAST).date().isoformat()
                < r["day"]
                for r in chosen
            ),
            drift=sum(r["drift"] is not None for r in chosen),
            peers=dict(Counter(b for r in chosen for b in r["peers"])),
            with_peer=sum(bool(r["peers"]) for r in chosen),
        )
        if len(chosen) + sum(rejected[src].values()) != sample["paired"]:
            raise ValueError("Unaccounted price candidates")
    if len({r["id"] for r in decisions}) != len(decisions):
        raise ValueError("Unresolved decision collision")
    path = OUT / "quotes.jsonl"
    path.write_text(
        "".join(
            json.dumps(d, sort_keys=True, allow_nan=False) + "\n" for d in decisions
        )
    )
    report = dict(
        credit=baseball.CREDIT,
        inputs=inputs,
        quotes_sha256=fetch.checksum(path),
        coverage=counts,
        smart=f"{props.SOURCE}/tree/{props.REV}",
        september=archive.PROP.replace("/resolve/", "/tree/"),
        attribution="SmartStake and PropLine (2026), CC BY 4.0. Derived price and identity coverage.",
    )
    (OUT / "tbquotes.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
    return decisions


def later_marks(db):
    observations(db, later=True)
    marks = defaultdict(dict)
    for key, at, op, up, delay in db.sql("""
        SELECT f.decision, t.known, t.op, t.up, t.known<f.listed-INTERVAL 10 MINUTE AS delayed
        FROM frozen f JOIN ticks t USING(src,event_id,native_id,pname,listed)
        WHERE t.valid AND t.known>f.observed AND
             ((t.src='smart' AND t.known BETWEEN f.observed+INTERVAL 4 MINUTE AND f.observed+INTERVAL 6 MINUTE)
               OR t.known BETWEEN f.listed-INTERVAL 10 MINUTE AND f.listed-INTERVAL 5 MINUTE)
        ORDER BY t.known
    """).fetchall():
        if delay and "delay" in marks[key]:
            continue
        kind = "delay" if delay else "late"
        marks[key][kind] = [op, up]
        marks[key][kind + "_at"] = at.replace(tzinfo=UTC).isoformat()
    return marks


def provider_grades(db, *, smart_only=False):
    # Match the exact legs that generated each forecast. Never propagate a
    # grade from another line, a later quote or another book.
    labels = defaultdict(list)
    smart_sql = """
        SELECT f.decision,q.side,q.result,q.won FROM frozen f JOIN smart q
          ON f.src='smart' AND q.game_id=f.event_id AND q.player=f.pname AND q.start_time=f.listed
          AND q.ts=f.observed-INTERVAL 1 MINUTE
        WHERE q.book='draftkings' AND q.market='player bases' AND q.line=1.5 AND q.side IN ('over','under')
    """
    september_sql = """
        SELECT f.decision,lower(q.outcome_name),q.actual_value::DOUBLE,NULL::BOOLEAN
        FROM frozen f JOIN september q ON f.src='september' AND f.event_id=q.event_id
          AND f.native_id=q.player_id AND f.pname=q.player_name
          AND q.commence_time::TIMESTAMPTZ::TIMESTAMP=f.listed
          AND q.opening_at::TIMESTAMPTZ::TIMESTAMP=f.observed
        WHERE q.sport_key='baseball_mlb' AND q.bookmaker='draftkings' AND q.market='batter_total_bases'
          AND q.opening_point::DOUBLE=1.5 AND q.outcome_name IN ('Over','Under')
    """
    sql = smart_sql if smart_only else smart_sql + " UNION ALL " + september_sql
    for key, side, value, won in db.sql(sql).fetchall():
        labels[key].append((side, value, won))
    return labels


def settle(row, labels):
    """Verified synthetic action requires a normal game, a starter and a PA."""
    if row is None:
        return "fixture_missing", None
    complete, club_ok, started, pa, bases = row
    if not complete:
        return "nonstandard", None
    if club_ok is None:
        return "unverified_participation", None
    if not club_ok:
        return "identity_conflict", None
    if not started or pa == 0:
        return "void", None
    if len(labels) != 2 or {side for side, _, _ in labels} != {"over", "under"}:
        return "missing_legs", None
    if any(value is not None and value != bases for _, value, _ in labels):
        return "conflicting_result", None
    if any(value is None for _, value, _ in labels):
        return "missing_result", None
    if any(
        won is not None and won != ((side == "over") == (bases > 1.5))
        for side, _, won in labels
    ):
        return "conflicting_flags", None
    return "graded", bases


def load_frozen(db, decisions):
    db.sql("""CREATE TEMP TABLE frozen(
        decision VARCHAR PRIMARY KEY, src VARCHAR, event_id VARCHAR, native_id VARCHAR, pname VARCHAR,
        listed TIMESTAMP, observed TIMESTAMP, gid VARCHAR, player VARCHAR, team VARCHAR, opp VARCHAR
    )""")

    def utc(value):
        return datetime.fromisoformat(value).astimezone(UTC).replace(tzinfo=None)

    if decisions:
        rows = [(r["id"], r["source"], r["event"], r["native"], r["name"],
                 utc(r["start"]), utc(r["at"]), r["gid"], r["player"], r["team"],
                 r["opponent"]) for r in decisions]
        # Single vectorized insert. Retain the PK check on every decision.
        db.execute("INSERT INTO frozen SELECT " + ", ".join(["unnest(?)"] * 11),
                   [list(column) for column in zip(*rows, strict=True)])


def grading_tables(db):
    # Only after forecasts freeze. Both later marks and grades need the same
    # subset of the compressed files. Keep opening and closing strikes separate.
    db.execute("""
        CREATE TEMP TABLE september AS
        SELECT sport_key, market, bookmaker, event_id, player_name, player_id,
               home_team, away_team, commence_time, opening_at, opening_point,
               outcome_name, closing_at, closing_price, closing_point, actual_value
        FROM raw_september
        WHERE sport_key='baseball_mlb' AND market='batter_total_bases'
          AND bookmaker='draftkings' AND outcome_name IN ('Over','Under')
    """)
    db.execute("""
        CREATE TEMP TABLE smart AS
        SELECT game_id, player, start_time, ts, side, odds, result, won, book, market, line
        FROM raw_smart
        WHERE market='player bases' AND line=1.5 AND book='draftkings' AND side IN ('over','under')
    """)


def settle_panel(db, decisions):
    load_frozen(db, decisions)
    marks = later_marks(db)
    labels = provider_grades(db)
    results = {}
    for decision, complete, club_ok, starter, pa, bases in db.sql("""
        WITH games AS (
            SELECT game_id, bool_and(completed_date=game_date AND game_outs>=51
                      AND coalesce(forfeit,'')='' AND game_type='regular') AS standard,
                   countif(lineup_starter)=18 AS verified
            FROM panel WHERE season=2026 GROUP BY game_id
        )
        SELECT f.decision, g.standard AND g.verified,
               p.team=f.team AND p.opponent=f.opp, p.lineup_starter,
               p.plate_appearances, p.hits+p.doubles+2*p.triples+3*p.home_runs
        FROM frozen f JOIN games g ON g.game_id=f.gid
        LEFT JOIN panel p ON p.game_id=f.gid AND p.player_id=f.player
    """).fetchall():
        results[decision] = (
            (complete, club_ok, starter, pa, bases)
            if decision not in results
            else (True, False, None, None, None)
        )
    output = {}
    for r in decisions:
        key = r["id"]
        status, bases = settle(results.get(key), labels[key])
        grade = dict(
            status=status,
            bases=bases,
            delay=None,
            delay_at=None,
            late=None,
            late_at=None,
        )
        grade.update(marks[key])
        output[key] = grade
    return output


def grade():
    """The study caller must persist forecasts *before* invoking this operation."""
    report = json.loads((OUT / "tbquotes.json").read_text())
    path = OUT / "quotes.jsonl"
    if fetch.checksum(path) != report["quotes_sha256"]:
        raise ValueError("H17 price panel changed after preparation")
    with duckdb.connect(config={"threads": 3}) as db:
        if sources(db, grading=True) != report["inputs"]:
            raise ValueError("H17 vintage changed after preparation")
        return settle_panel(
            db, [json.loads(line) for line in path.read_text().splitlines()]
        )


if __name__ == "__main__":
    prepare()
    print((OUT / "tbquotes.json").read_text())
