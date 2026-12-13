"""Build an audited Retrosheet player-game panel. These are retrospective labels."""
import argparse
import csv
from io import BufferedReader, TextIOWrapper
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import duckdb

from . import baseball, fetch, workload

OUT = Path("data/batters")
BASE = "https://retrosheet.org/downloads/"
SHA = {"allplayers": "623863b59089eb66d41f165fc8eaf8730512e58dc10904a9248d85d06c4dfa71",
       "batting": "c503fc782cb79817b4609aa6c9d14fba2a3cb3ef4bec0510f955a893c2b35431"}
# First 16 team batting fields in the log are in exactly this order.
CODE = dict(ab="at_bats", h="hits", d="doubles", t="triples", hr="home_runs", rbi="rbi",
            sh="sac_hits", sf="sac_flies", hbp="hit_by_pitch", w="walks", iw="intentional_walks",
            k="strikeouts", sb="stolen_bases", cs="caught_stealing", gdp="grounded_into_dp",
            xi="interference", r="runs")
FIELDS = {**CODE, "pa": "plate_appearances", "roe": "reached_on_error"}


def prepare(name, folder, offline):
    path = OUT / "raw" / (name + ".zip")
    if not path.exists() and not offline:
        temp = folder / path.name
        fetch.curl(BASE + path.name, temp)
        if fetch.checksum(temp) != SHA[name]:
            raise ValueError(f"New Retrosheet vintage for {name}. Review before repinning.")
        temp.replace(path)
    if fetch.checksum(path) != SHA[name]:
        raise ValueError(f"Invalid source archive: {name}")
    target = folder / (name + ".csv")
    with ZipFile(path) as z, BufferedReader(z.open(target.name), 1 << 20) as src, target.open("wb") as out:
        out.write(next(src))
        for line in src:
            # In batting the season is embedded in the game ID. In the directory
            # it is the final CSV column. Keep IDs and single-game numbers as text.
            year = line[3:7] if name == "batting" else line.rstrip()[-4:]
            if b"2018" <= year <= b"2026":
                out.write(line.decode("latin1").encode("utf8"))
    return target


def logs(folder):
    path = folder / "games.csv"
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["game_id", "team", "opponent", "home", "season", "day", "completed",
                         "game_number", "park", "game_outs", "forfeit", "lineup", *CODE.values()])
        for filename, years in baseball.FILES.items():
            with ZipFile(workload.ROOT / "raw" / filename) as z:
                for year in years:
                    if not 2018 <= year <= 2026:
                        continue
                    with z.open(f"gl{year}.txt") as src:
                        for r in csv.reader(TextIOWrapper(src, encoding="latin1")):
                            g = baseball.parse(r, year)
                            for team, other, start, slot, score in (
                                (g.away, g.home, 21, 105, g.away_score),
                                (g.home, g.away, 49, 132, g.home_score)):
                                lineup = "|".join(r[slot:slot+27:3])
                                writer.writerow([g.game_id, team, other, team == g.home, year, g.day,
                                                 g.completed, g.number, r[16], g.outs, g.forfeit,
                                                 lineup, *r[start:start+16], score])
    return path


def table(db, name, path):
    db.execute(f"CREATE TABLE {name} AS SELECT * FROM read_csv(?, header=true, all_varchar=true)",
               [str(path)])


def unique(db, name, keys):
    if db.sql(f"SELECT 1 FROM {name} GROUP BY {keys} HAVING count(*)>1 LIMIT 1").fetchone():
        raise ValueError(f"{name} is not unique on {keys}")


def normalize(db):
    unique(db, "logs", "game_id, team")
    db.sql("""
        CREATE TABLE players AS
        SELECT season::SMALLINT AS season, team, id AS player_id, first AS first_name,
               last AS last_name, bat AS bats, throw AS throws
        FROM directory SEMI JOIN logs USING (season, team)
    """)
    unique(db, "players", "season, team, player_id")
    stats = ", ".join(f"b_{code}::SMALLINT AS {col}" for code, col in FIELDS.items())
    db.sql(f"""
        CREATE TABLE performances AS
        SELECT gid AS game_id, team, id AS player_id, gametype AS game_type,
               date AS source_date, number AS source_number, site, vishome, opp,
               b_lp::TINYINT AS lineup_slot, b_seq::TINYINT AS slot_sequence,
               coalesce(b_seq='1',false) AS lineup_starter,
               coalesce(dh='1',false) AS designated_hitter, coalesce(ph='1',false) AS pinch_hitter,
               coalesce(pr='1',false) AS pinch_runner, {stats},
               hits + doubles + 2*triples + 3*home_runs AS total_bases
        FROM raw WHERE gametype IN ('regular','playoff') AND stattype='value'
    """)
    unique(db, "performances", "game_id, team, player_id")
    if db.sql("SELECT count(*) FROM performances ANTI JOIN logs USING(game_id,team)").fetchone()[0]:
        raise ValueError("Unmapped batting record")
    db.sql("""
        CREATE TABLE panel AS
        SELECT game_id, team, player_id, l.season::SMALLINT AS season, l.day::DATE AS game_date,
               l.completed::DATE AS completed_date, l.game_number, l.park, p.site AS batting_park, l.park=p.site AS park_verified, l.opponent,
               l.home::BOOLEAN AS is_home, l.game_outs::SMALLINT AS game_outs, l.forfeit,
               p.* EXCLUDE (game_id,team,player_id,source_date,source_number,site,vishome,opp),
               (p.source_date=replace(l.day,'-','') AND p.opp=l.opponent
                AND p.source_number=l.game_number AND (p.vishome='h')=l.home::BOOLEAN) AS identity_ok,
               CASE WHEN lineup_starter THEN string_split(l.lineup,'|')[lineup_slot] = player_id
                    ELSE true END AS lineup_ok
        FROM performances p JOIN logs l USING(game_id,team)
    """)


def reconcile(db):
    sums = ", ".join(f"sum({s}) AS {s}" for s in CODE.values())
    diff = ", ".join(f"l.{s}::INT IS DISTINCT FROM t.{s} AS {s}_error" for s in CODE.values())
    missing = " OR ".join(f"{s} IS NULL" for s in FIELDS.values())
    db.sql(f"""
        CREATE TABLE audit AS
        WITH t AS (
          SELECT game_id, team, count(*) AS records, {sums},
                 countif(lineup_starter) AS starters,
                 count(DISTINCT lineup_slot) FILTER (lineup_starter) AS slots,
                 countif(lineup_ok IS NOT TRUE) AS lineup_errors,
                 countif(park_verified IS NOT TRUE) AS park_errors,
                 countif(identity_ok IS NOT TRUE) AS identity_errors,
                 countif({missing}) AS incomplete,
                 countif(plate_appearances != at_bats+walks+hit_by_pitch+sac_hits+sac_flies+interference
                         OR total_bases < hits OR hits < doubles+triples+home_runs
                         OR hits > at_bats OR (lineup_slot IS NULL AND plate_appearances>0)) AS invalid
          FROM panel GROUP BY game_id, team
        )
        SELECT game_id, team, t.records, t.starters, t.slots, t.lineup_errors, t.identity_errors, t.park_errors,
               t.incomplete, t.invalid, {diff}
        FROM logs l LEFT JOIN t USING(game_id,team)
    """)
    any_error = " OR ".join(f"{s}_error" for s in CODE.values())
    db.sql(f"""
        CREATE TABLE team_checks AS SELECT *,
          NOT (records IS NULL OR starters!=9 OR slots!=9 OR lineup_errors>0 OR identity_errors>0
               OR park_errors>0 OR incomplete>0 OR invalid>0 OR {any_error}) AS team_verified FROM audit
    """)
    db.sql("""
        CREATE VIEW batters AS SELECT p.* EXCLUDE (identity_ok,lineup_ok), c.team_verified,
               d.player_id IS NOT NULL AS directory_matched
        FROM panel p JOIN team_checks c USING(game_id,team)
        LEFT JOIN players d USING(season,team,player_id)
    """)


def records(db, query):
    result = db.sql(query)
    return [dict(zip(result.columns, r)) for r in result.fetchall()]


def report(db):
    counts = """count(*) AS player_games, count(DISTINCT game_id) AS games,
        count(DISTINCT player_id) AS players, countif(lineup_starter) AS starters,
        countif(lineup_slot IS NULL) AS no_slot, countif(plate_appearances=0) AS zero_pa,
        countif(plate_appearances>0) AS with_pa, sum(plate_appearances) AS plate_appearances,
        sum(hits) AS hits, sum(total_bases) AS total_bases, sum(home_runs) AS home_runs,
        countif(NOT directory_matched) AS missing_directory,
        countif(NOT team_verified) AS discordant_rows,
        count(DISTINCT game_id) FILTER (completed_date!=game_date) AS delayed_games,
        count(DISTINCT game_id) FILTER (game_number!='0') AS multiple_game_dates_games"""
    errors = ", ".join(f"countif({s}_error) AS {s}" for s in CODE.values())
    return dict(
        credit=baseball.CREDIT,
        archives={BASE+name+".zip": digest for name, digest in SHA.items()},
        logs={f: fetch.checksum(workload.ROOT / "raw" / f) for f in baseball.FILES},
        directory=records(db,"SELECT count(*) AS team_seasons, count(DISTINCT player_id) AS players FROM players")[0],
        venue_conflicts=records(db, """SELECT season, park, batting_park, count(DISTINCT game_id) AS games,
            count(*) AS player_games FROM batters WHERE park_verified IS NOT TRUE GROUP BY ALL ORDER BY 1,2,3"""),
        total=records(db, f"SELECT {counts} FROM batters")[0],
        seasons=records(db, f"SELECT season, {counts} FROM batters GROUP BY season ORDER BY season"),
        sources=records(db, "SELECT gametype, stattype, count(*) AS n FROM raw GROUP BY ALL ORDER BY 1,2"),
        reconciliation=records(db, f"""SELECT count(*) AS team_games, countif(team_verified) AS verified,
           countif(records IS NULL) AS missing, countif(starters!=9 OR slots!=9) AS abnormal_starters,
           sum(park_errors) AS park_errors, sum(identity_errors) AS identity_errors, sum(lineup_errors) AS lineup_errors,
           sum(incomplete) AS incomplete, sum(invalid) AS invalid, {errors} FROM team_checks""")[0])


def build(offline):
    (OUT / "raw").mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=OUT) as folder, duckdb.connect(config={"threads": 1}) as db:
        tmp = Path(folder)
        table(db, "logs", logs(tmp))
        table(db, "directory", prepare("allplayers", tmp, offline))
        table(db, "raw", prepare("batting", tmp, offline))
        normalize(db)
        reconcile(db)
        result = report(db)
        result["parquet_sha256"] = {}
        for name, sort in (("batters", "game_date, game_id, team, player_id"),
                           ("players", "season, team, player_id"), ("team_checks", "game_id, team")):
            path = tmp / (name+".parquet")
            db.execute(f"COPY (SELECT * FROM {name} ORDER BY {sort}) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",
                       [str(path)])
            result["parquet_sha256"][path.name] = fetch.checksum(path)
            path.replace(OUT / path.name)
    baseball.write_atomic(OUT / "report.json", (json.dumps(result, sort_keys=True, indent=2)+"\n").encode())
    print(baseball.CREDIT)
    print(result["total"])
    print(result["reconciliation"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    build(parser.parse_args().offline)
