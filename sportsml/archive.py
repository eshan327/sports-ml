"""Inventory additional public MLB releases without pooling their prices or games."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

import duckdb

from . import baseball, fetch, history, props
from .teams import TEAMS

OUT = Path("data/archive")
PROP = "https://huggingface.co/datasets/propline/graded-player-props-sample/resolve/f37857bfdc67ac4e3ecb2851eb274aee7601057d/"
SMART = f"{props.SOURCE}/resolve/{props.REV}/mon=2026-07/part-000.parquet"
SARAOGI = "https://github.com/ArnavSaraogi/mlb-odds-scraper/releases/download/dataset/mlb_odds_dataset.json"
FILES = {
    "mlb_graded_props_14d_part1.csv.gz": (PROP+"mlb_graded_props_14d_part1.csv.gz",
                                        "a0791c1659bf4efd0425fd7000a39803c401a5f061772e3ba3d0f18e3c39775e"),
    "mlb_graded_props_14d_part2.csv.gz": (PROP+"mlb_graded_props_14d_part2.csv.gz",
                                        "caf4648845938367ad6a8e80b67af32fe9794b25ba4dbacb25bc1420f33a4d4a"),
    "mon=2026-07-part-000.parquet": (SMART, "b8c28cbd0f4cc37597772dfff99d9cbd0a59a6fa2e6fd1cfef49c399ed6d0ada"),
    "mlb_odds_dataset.json": (SARAOGI, "3f952fd0bfae9f4f2d17e66692cb936ce6e1a5f6b415318012090c85933b882b"),
}
BOOKS = ("draftkings", "fanduel")


def acquire(offline):
    OUT.mkdir(exist_ok=True, parents=True)
    manifest = {}
    for name, (url, expected) in FILES.items():
        path = OUT / name
        if not offline and not path.exists():
            with TemporaryDirectory(dir=OUT) as folder:
                tmp = Path(folder) / name
                fetch.curl(url, tmp)
                if fetch.checksum(tmp) != expected:
                    raise ValueError(f"Unexpected release for {name}")
                tmp.replace(path)
        if fetch.checksum(path) != expected:
            raise ValueError(f"Corrupt or changed {name}")
        manifest[name] = dict(sha256=expected, url=url, bytes=path.stat().st_size)
    return manifest


def table(db, sql):
    cursor = db.sql(sql)
    return [dict(zip(cursor.columns, row)) for row in cursor.fetchall()]


def september(db):
    files = [str(OUT / name) for name in FILES if name.endswith(".gz")]
    db.read_csv(files, all_varchar=True).create_view("pp")
    db.sql("""
      CREATE TEMP TABLE releases AS
      SELECT event_id, sport_key, home_team, away_team, commence_time::TIMESTAMPTZ AS scheduled,
             player_id, player_name, bookmaker AS book, market, outcome_id, outcome_name AS side,
             line::DOUBLE AS source_line, opening_at::TIMESTAMPTZ AS open_time,
             opening_price::INT AS open_price, opening_point::DOUBLE AS open_line,
             closing_at::TIMESTAMPTZ AS close_time, closing_price::INT AS close_price,
             closing_point::DOUBLE AS close_line, actual_value::DOUBLE AS actual
      FROM pp
    """)
    report = table(db, """
      SELECT count(*) AS rows, count(distinct outcome_id) AS outcomes, count(distinct event_id) AS events,
             count(distinct book) AS providers, min(scheduled)::VARCHAR AS first_start,
             max(scheduled)::VARCHAR AS last_start, countif(sport_key IS DISTINCT FROM 'baseball_mlb') AS wrong_sport
      FROM releases
    """)[0]
    if report["wrong_sport"] or report["outcomes"] != report["rows"]:
        raise ValueError("Unexpected sport or repeated PropLine outcome")
    db.sql("""
      CREATE TEMP TABLE target AS SELECT * FROM releases WHERE book IN ('draftkings','fanduel')
    """)
    report["coverage"] = table(db, """
      SELECT book, market, count(*) AS rows, count(distinct event_id) AS events,
             count(distinct (event_id, player_id)) AS player_events, count(actual) AS labeled_rows,
             countif(open_line IS NOT NULL AND close_line IS NOT NULL) AS comparable_lines,
             coalesce(countif(open_line != close_line), 0) AS line_changes,
             countif(open_time > close_time OR close_time > scheduled) AS out_of_order
      FROM target GROUP BY ALL ORDER BY book, market
    """)
    # Pair each published horizon on its own threshold. Reject repeated sides,
    # asynchronous endpoints, ambiguous players and conflicting labels.
    db.sql("""
      CREATE TEMP TABLE paired AS
      WITH endpoints AS (
          SELECT *, 'open' AS mark, open_price AS price, open_line AS point, open_time AS observed FROM target
          UNION ALL
          SELECT *, 'close' AS mark, close_price AS price, close_line AS point, close_time AS observed FROM target
      )
      SELECT event_id, scheduled, home_team, away_team, book, player_id, player_name,
             market, mark, point, min(observed) AS recorded,
             max(price) FILTER (WHERE side='Over') AS over_american,
             max(price) FILTER (WHERE side='Under') AS under_american,
             CASE WHEN count(actual)=2 THEN max(actual) END AS actual
      FROM endpoints
      WHERE side IN ('Over','Under') AND point IS NOT NULL AND player_id IS NOT NULL
      GROUP BY ALL
      HAVING count(*)=2 AND count(distinct side)=2 AND count(price)=2 AND min(abs(price))>=100
         AND count(observed)=2 AND min(observed)=max(observed) AND max(observed)<scheduled
         AND countif(open_time>close_time)=0 AND count(distinct actual)<=1
    """)
    report["paired"] = table(db, """
      SELECT book, market, mark, count(*) AS pairs, count(actual) AS labeled,
             count(distinct event_id) AS events, count(distinct (event_id, player_id)) AS player_events
      FROM paired GROUP BY ALL ORDER BY book, market, mark
    """)
    report["common_thresholds"] = table(db, """
        SELECT market, mark, count(*) AS contracts, count(distinct event_id) AS events,
               countif(synchronous) AS same_timestamp, countif(agreed) AS agreeing_actuals,
               countif(conflict) AS conflicting_actuals
        FROM (SELECT market, mark, event_id, player_id, point,
                     min(recorded)=max(recorded) AS synchronous,
                     count(actual)=2 AND min(actual)=max(actual) AS agreed,
                     min(actual)<>max(actual) AS conflict
              FROM paired GROUP BY ALL HAVING count(*)=2 AND count(distinct book)=2)
        GROUP BY ALL ORDER BY market, mark
    """)
    db.sql("""COPY (FROM paired ORDER BY event_id,book,player_id,market,mark,point)
              TO 'data/archive/september_pairs.parquet' (FORMAT parquet, COMPRESSION zstd)""")
    return report


def july(db):
    db.read_parquet(str(OUT/"mon=2026-07-part-000.parquet")).create_view("july")
    report = table(db, """
        SELECT count(*) AS rows, count(distinct game_id) AS games, count(result) AS labeled,
               min(start_time)::VARCHAR AS first_utc, max(start_time)::VARCHAR AS last_utc FROM july
    """)[0]
    db.read_parquet([str(props.OUT / key.replace("/", "-")) for key in props.SHA]).create_view("prior")
    report["prior_prop_game_overlap"] = db.sql("""
        SELECT count(distinct game_id) FROM prior SEMI JOIN (SELECT DISTINCT game_id FROM july) USING (game_id)
    """).fetchone()[0]
    db.sql("""
        CREATE TEMP TABLE july_target AS SELECT game_id,start_time,player,book,market,line,side,ts,odds
        FROM july WHERE book IN ('draftkings','fanduel')
    """)
    report["coverage"] = table(db, """
        SELECT book, market, count(*) AS rows, count(distinct game_id) AS games
        FROM july_target GROUP BY ALL ORDER BY book,market
    """)
    db.sql("""
        CREATE TEMP TABLE july_pairs AS
        SELECT game_id,start_time,player,book,market,line,ts,
               max(odds) FILTER (WHERE side='over') AS over_decimal,
               max(odds) FILTER (WHERE side='under') AS under_decimal
        FROM july_target WHERE ts+INTERVAL '1 minute' <= start_time AND side IN ('over','under')
          AND line IS NOT NULL AND player IS NOT NULL
        GROUP BY ALL HAVING count(*)=2 AND count(distinct side)=2 AND count(odds)=2
               AND min(odds)>1.02 AND bool_and(isfinite(odds))
    """)
    report["paired"] = table(db, """
        SELECT book,market,count(*) AS paired_minutes, count(distinct game_id) AS games,
               count(distinct (game_id,player,line)) AS player_game_lines
        FROM july_pairs GROUP BY ALL ORDER BY book,market
    """)
    db.sql("""COPY (FROM july_pairs ORDER BY game_id,book,player,market,line,ts)
              TO 'data/archive/july_pairs.parquet' (FORMAT parquet, COMPRESSION zstd)""")
    return report


def valid(line, market):
    if not line:
        return False
    sides = ("overOdds", "underOdds") if market == "totals" else ("homeOdds", "awayOdds")
    if not all(type(line.get(k)) in (int, float) and abs(line[k]) >= 100 for k in sides):
        return False
    if market == "totals":
        return isinstance(line.get("total"), (int, float)) and line["total"] > 0
    if market == "pointspread":
        return all(isinstance(line.get(k), (int, float)) for k in ("homeSpread","awaySpread")) and (
            line["homeSpread"] == -line["awaySpread"])
    return True


def club(name, day):
    return "ATH" if day >= "2025" and name == "Oakland Athletics" else TEAMS.get(name)


def historic(db):
    """File inventory and overlap audit only. No timestamp claims for currentLine."""
    prior = defaultdict(set)
    for day, h, a, book in db.sql("""
        SELECT DISTINCT date,home_team,away_team,bookmaker
        FROM 'data/raw/games.parquet' JOIN 'data/raw/bookmaker_odds.parquet' USING(game_id)
        WHERE season_type='regular' AND market='moneyline'
          AND bookmaker IN ('DraftKings (old)','DraftKings','FanDuel')
    """).fetchall():
        prior[day,club(h,day),club(a,day)].add(book.split()[0].lower())
    retro = defaultdict(list)
    with Path("data/baseball/forecasts.csv").open() as fp:
        for r in csv.DictReader(fp):
            retro[r["date"], r["home"], r["away"]].append(r)
    contents = json.loads((OUT / "mlb_odds_dataset.json").read_bytes())
    games, types = [], Counter()
    for day, slate in contents.items():
        for row in slate:
            g = row["gameView"]
            types[g["gameType"]] += 1
            if g["gameType"] == "R":
                key = (day, club(g["homeTeam"]["fullName"], day), club(g["awayTeam"]["fullName"], day))
                games.append((key, g, row["odds"]))
    copies = Counter(key for key, _, _ in games)
    excluded, years = Counter(), defaultdict(Counter)
    for key, g, offers in games:
        day = key[0]
        why = history.join_reason(key, copies[key], retro[key], g["homeTeamScore"],
                                  g["awayTeamScore"], g["gameStatusText"])
        if why or datetime.fromisoformat(g["startDate"]).astimezone(ZoneInfo("America/New_York")).date().isoformat() != day:
            excluded[why or "date_mismatch"] += 1
            continue
        stat = years[day[:4]]
        stat["matched"] += 1
        both = set()
        for market in ("moneyline", "pointspread", "totals"):
            for book in BOOKS:
                candidates = [o for o in offers.get(market, []) if o["sportsbook"] == book]
                if len(candidates) != 1:
                    continue
                quote = candidates[0]
                if all(valid(quote.get(k),market) for k in ("openingLine","currentLine")):
                    stat[f"{book}_{market}"] += 1
                    if market == "moneyline":
                        both.add(book)
                        if book in prior[key]:
                            stat[book+"_also_in_v4"] += 1
        stat["both_moneyline"] += int(len(both)==2)
        stat["either_moneyline"] += bool(both)
    return dict(first=min(contents), last=max(contents), game_types=dict(types), exclusions=dict(excluded),
                by_year={y: dict(v) for y,v in years.items()},
                totals=dict(sum(years.values(),Counter())))


def run(offline=False):
    manifest = acquire(offline)
    prior = json.loads(Path("research/runs/history.json").read_bytes())["sha256"]
    for file in ("data/raw/games.parquet", "data/raw/bookmaker_odds.parquet", "data/baseball/forecasts.csv"):
        if fetch.checksum(Path(file)) != prior[file]:
            raise ValueError("Prior archive changed")
    for part, expected in props.SHA.items():
        if fetch.checksum(props.OUT/part.replace("/", "-")) != expected:
            raise ValueError("Prior prop partition changed")
    with duckdb.connect(config={"threads":3}) as db:
        db.execute("SET timezone='UTC'")
        report = dict(attribution=[baseball.CREDIT, "PropLine (prop-line.com), CC BY 4.0",
                                  "SmartStake MLB Player Prop Odds and Results (2026), CC BY 4.0",
                                  "Arnav Saraogi, MLB Odds Dataset, public file inventory only",
                                  "Archangel0x01 v4, coverage comparison"],
                      files=manifest, saraogi=historic(db), propline=september(db), smartstake=july(db))
    (OUT / "archive.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False)+"\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    print(json.dumps(run(parser.parse_args().offline), indent=2))
