"""Build a local read-only research catalog from explicitly pinned MLB inputs."""
from pathlib import Path
import json
import os
import tempfile

import duckdb

from . import fetch, lineups, props
from .baseball import CREDIT

OUT = Path("data/catalog")
LABELS = Path("data/replay/primary.jsonl")
FOCUS = "lower(book) in ('draftkings','fanduel')"


def sources():
    tables = {"smart_mainlines": [], "smart_props": [], "smart_lineups": []}
    for name, meta in fetch.inputs().items():
        if name.endswith(".parquet"):
            fetch.acquire((name, meta), offline=True)
            tables["smart_mainlines"].append(fetch.RAW / name)
    for name, key in [("games", "archive_games"), ("bookmaker_odds", "archive_books"),
                      ("line_history", "archive_history")]:
        tables[key] = [fetch.RAW / (name + ".parquet")]
    for month, sha in lineups.SHA.items():
        path = lineups.ROOT / (month + ".parquet")
        if fetch.checksum(path) != sha:
            raise ValueError(path)
        tables["smart_lineups"].append(path)
    for part, sha in props.SHA.items():
        path = props.OUT / part.replace("/", "-")
        if fetch.checksum(path) != sha:
            raise ValueError(path)
        tables["smart_props"].append(path)
    expected = json.loads(Path("research/runs/history.json").read_text())["sha256"]
    expected[str(LABELS)] = json.loads(Path("research/runs/replay.json").read_text())["ledgers"]["primary.jsonl"]
    for path in [LABELS, *[paths[0] for k, paths in tables.items() if k.startswith("archive_")]]:
        if fetch.checksum(path) != expected[str(path)]:
            raise ValueError(path)
    return tables


def literal(path):
    return "'" + str(path.resolve()).replace("'", "''") + "'"


def query(db, sql):
    result = db.execute(sql)
    names = [r[0] for r in result.description]
    return [dict(zip(names, row)) for row in result.fetchall()]


def register(db, tables):
    for name, files in tables.items():
        paths = ",".join(map(literal, sorted(files)))
        clock = {"archive_games":"start_time_utc","archive_history":"quote_time_utc"}.get(name)
        select = f"* replace ({clock} at time zone 'UTC' as {clock})" if clock else "*"
        db.execute(f"create view {name} as select {select} from read_parquet([{paths}], hive_partitioning=false)")
    db.execute(f"""
        create view matched_events as
        select id as game_id, day, label.state as outcome_state, label.game_id as retro_id
        from read_json({literal(LABELS)}, format='newline_delimited',
          columns={{id:'VARCHAR', day:'DATE', label:'STRUCT(state VARCHAR, game_id VARCHAR)'}})
    """)
    db.execute("""
        create view mainlines as
        select * from smart_mainlines where book in ('draftkings','fanduel');
        create view player_props as
        select * exclude(result, won) from smart_props where book in ('draftkings','fanduel');
        create view lineup_prices as
        select * from smart_lineups where book in ('draftkings','fanduel')
    """)


def historical(db):
    for source, view in [("archive_books","archive_coverage"),("archive_history","consensus_coverage")]:
        timed = source == "archive_history"
        clock = "p.quote_time_utc" if timed else "NULL::TIMESTAMP"
        kind = "'timed_consensus'" if timed else "price_type"
        db.execute(f"""
          create table {view} as
          with prices as (
            select p.game_id, g.season, season_type, date, bookmaker as book, market,
                   {kind} as kind, {clock} as observed, start_time_utc,
                   home_score is not null and away_score is not null and status like 'Final%'
                     and home_score<>away_score as scored,
                   case when market='total' then over_american else home_american end as a,
                   case when market='total' then under_american else away_american end as b,
                   line
            from {source} p left join archive_games g using(game_id)
          ), boards as (
            select game_id, season, season_type, date, book, market, kind, observed,
                   start_time_utc, scored, count(*) as n,
                   count(distinct (a,b,line)) as versions,
                   bool_and(coalesce(abs(a)>=100 and abs(b)>=100 and
                       (market='moneyline')=(line is null),false)) as paired
            from prices group by all
          )
          select season, season_type, book, market, kind, min(date) first_date, max(date) last_date,
                 sum(n)::bigint as records, count(distinct game_id) games,
                 sum(n-1)::bigint as extra_rows, countif(versions>1) conflicting_keys,
                 count(distinct game_id) filter(where paired and versions=1) paired_games,
                 count(distinct game_id) filter(where scored is not true) unscored_games,
                 count(distinct game_id) filter(where paired and versions=1 and observed<start_time_utc)
                     prestart_games, countif(observed>=start_time_utc) nonpregame_keys
          from boards group by all
        """)


def smart(db):
    db.execute("""
        create temp table mainlines_by_game as
        select book,market,game_id,count(*) as records,min(ts) first_tick,max(ts) last_tick,
          min(start_time)::date first_utc, max(start_time)::date last_utc,
          countif(is_deleted) deleted_rows, countif(is_suspended) suspended_rows,
          countif(is_alt) alternate_rows, count(contract_id) contract_id_rows,
          countif(ts>=start_time or ts is null) bad_clock_rows
        from smart_mainlines group by all;
        create table smart_coverage as
        select book,market,sum(records)::bigint as records,count(game_id) games,
          min(first_utc) first_utc, max(last_utc) last_utc,
          sum(deleted_rows) deleted_rows, sum(suspended_rows) suspended_rows,
          sum(alternate_rows) alternate_rows, sum(contract_id_rows) contract_id_rows,
          sum(bad_clock_rows) bad_clock_rows
        from mainlines_by_game group by all
    """)
    # Restrict to H01 stable schedules. Keep both extremes at the most recent
    # timestamp to detect ties without materializing the full update stream.
    db.execute("""
      create view smart_pairs_60m as
      with ticks as (
        select p.game_id, book, market, start_time, ts, side,
               case when side='away' and market like '%run line' then -line else line end as strike,
               struct_pack(price:=odds, alt:=is_alt, dead:=is_deleted, halted:=is_suspended) as state
        from smart_mainlines p semi join matched_events using(game_id)
        where ts between start_time - interval 180 minute and start_time - interval 60 minute
          and contract_id is null and ((market like '%moneyline')=(line is null))
      ), latest as (
        select game_id, book, market, start_time, strike, side, max(ts) as clock,
               max((ts,state))[2] as hi, min((-epoch_us(ts),state))[2] as lo
        from ticks group by all
      ), pairs as (
        select game_id, book, market, start_time, strike,
               max(hi.price) filter(where side in ('home','over')) as first_price,
               max(hi.price) filter(where side in ('away','under')) as second_price,
               min(clock) as oldest, max(clock) as newest
        from latest
        where hi is not distinct from lo and not hi.dead and not hi.halted and not hi.alt
          and hi.price>1.02 and isfinite(hi.price)
        group by all having count(*)=2 and max(clock)-min(clock)<=interval 120 second
      )
      select *, 1/first_price + 1/second_price - 1 as overround
      from pairs where 1/first_price + 1/second_price between 1 and 1.15
      qualify count(*) over(partition by game_id, book, market)=1
    """)
    db.execute("""
        create temp table usable as select * from smart_pairs_60m;
        create table clock_coverage as
        select book,market,count(*) pairs_60m,count(distinct day) dates,
               countif(outcome_state='matched') full_game_labels
        from usable join matched_events using(game_id) group by all
    """)
    # A single scan for the market and book summaries. Do not sum distinct
    # game counts across markets. A fixture can contribute to several markets.
    for name, table, focus, field in [
        ("props_coverage", "smart_props", "player_props", "result"),
        ("lineups_coverage", "smart_lineups", "lineup_prices", "event_id"),
    ]:
        db.execute(f"""
            create temp table {focus}_by_game as
            select book, market, game_id, count(*) records,
                   min(ts) first_tick, max(ts) last_tick, count({field}) populated
            from {table} group by all;
            create table {name} as
            select book, market, sum(records)::bigint as records, count(game_id) games,
                   min(first_tick)::date first_utc, max(last_tick)::date last_utc,
                   sum(populated)::bigint as rows_with_{field}
            from {focus}_by_game group by all
        """)


def build(db, tables, folder):
    register(db, tables)
    historical(db)
    smart(db)
    reports = {}
    for name in ("archive_coverage","consensus_coverage","smart_coverage",
                 "clock_coverage","props_coverage","lineups_coverage"):
        path = folder / (name + ".csv")
        db.execute(f"copy (from {name} order by all) to {literal(path)} (header)")
        reports[name] = dict(sha256=fetch.checksum(path), **query(db, f"""
            select count(*) groups_n, count(distinct book) providers,
                   sum({'pairs_60m' if name=='clock_coverage' else 'records'}) as records
            from {name}
        """)[0])
    focus = {}
    for name in ("mainlines","player_props","lineup_prices"):
        focus[name] = query(db, f"""
            select book, sum(records)::bigint as records, count(distinct game_id) as games,
                   min(first_tick)::date as first_utc, max(last_tick)::date as last_utc
            from {name}_by_game where book in ('draftkings','fanduel') group by all order by all
        """)
    for name in ("smart_coverage","props_coverage","lineups_coverage"):
        focus[name] = query(db, f"from {name} where {FOCUS} order by all")
    focus["clock_coverage"] = query(db, f"from clock_coverage where {FOCUS} order by all")
    focus["archive"] = query(db, f"""
        select book,kind,market,min(first_date) first_date,max(last_date) last_date,
               sum(paired_games) paired_games, sum(extra_rows) extra_rows,
               sum(conflicting_keys) conflicts, sum(unscored_games) unscored
        from archive_coverage where {FOCUS} group by all order by all
    """)
    overlap = query(db, """
        select a.market, count(*) simultaneous_games,
          countif(a.strike is not distinct from b.strike) same_strike
        from usable a join usable b using(game_id,market)
        where a.book='draftkings' and b.book='fanduel' group by all order by all
    """)
    return dict(credit=CREDIT, archives=reports, focus=focus, both=overlap,
                files={name:len(paths) for name,paths in tables.items()},
                manifest=fetch.checksum(fetch.PIN), labels=fetch.checksum(LABELS),
                smart_revisions=[fetch.REV,props.REV,lineups.REVISION],
                archive_sha256=fetch.KAGGLE_HASH)


def main():
    tables = sources()
    OUT.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=OUT) as folder:
        tmp = Path(folder)
        path = tmp / "mlb.duckdb"
        with duckdb.connect(str(path), config={"threads": 4, "memory_limit": "1GB"}) as db:
            report = build(db,tables,tmp)
        (tmp/"report.json").write_text(json.dumps(report, indent=2, sort_keys=True, default=str)+"\n")
        for file in [*tmp.glob("*.csv"), path, tmp/"report.json"]:
            os.replace(file,OUT/file.name)
    print("Built", OUT/"mlb.duckdb", report["archives"])


if __name__ == "__main__":
    main()
