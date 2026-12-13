"""H17 source verification, PA reconstruction and two independent box-score audits."""

from io import BufferedReader
import json
import os
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZipFile

import duckdb

from . import batters, deployment, fetch, props

OUT = Path("data/study")
RAW = OUT / "raw"
PIN = Path("research/h17-inputs.json")


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(data, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")
    os.replace(f.name, path)


def sources(offline):
    RAW.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(PIN.read_text())
    sources = {RAW / name: item["sha256"] for name, item in manifest.items()}
    for name, item in manifest.items():
        path = RAW / name
        if not path.exists() and not offline:
            with TemporaryDirectory(dir=RAW) as temp:
                download = Path(temp) / name
                fetch.curl(item["url"], download)
                if fetch.checksum(download) != item["sha256"]:
                    raise ValueError(
                        f"Unrecognized vintage for {name}. Preserve original pin."
                    )
                download.replace(path)
    sources[props.OUT / "2026csvs.zip"] = props.RETRO_SHA
    sources[deployment.OUT / "pitching.zip"] = deployment.SHA
    panel = json.loads(Path("research/runs/batters.json").read_text())
    for file in ("batters.parquet", "players.parquet"):
        sources[batters.OUT / file] = panel["parquet_sha256"][file]
    for path, digest in sources.items():
        if not path.is_file() or fetch.checksum(path) != digest:
            raise ValueError(f"Missing or changed H17 input {path}")
    return {str(k): v for k, v in sources.items()}


def build_contact(db, tmp):
    with ZipFile(RAW / "chadwick.zip") as archive, (tmp / "ids.csv").open("wb") as ids:
        for i, file in enumerate(
            sorted(
                f
                for f in archive.namelist()
                if "/data/people-" in f and f.endswith(".csv")
            )
        ):
            with archive.open(file) as stream:
                if i:
                    next(stream)
                shutil.copyfileobj(stream, ids)
    db.execute(
        """
        CREATE TEMP TABLE ids AS
        SELECT key_mlbam::BIGINT AS batter,key_retro AS player_id
        FROM read_csv(?,all_varchar=true,header=true)
        WHERE key_retro IS NOT NULL AND key_mlbam IS NOT NULL
        QUALIFY count(*) OVER (PARTITION BY key_mlbam)=1 AND count(*) OVER (PARTITION BY key_retro)=1
    """,
        [str(tmp / "ids.csv")],
    )
    db.sql("""
        CREATE TEMP TABLE contact AS
        WITH dedup AS (
          SELECT game_year::INT AS yr, game_pk, at_bat_number, min(batter) AS batter,
                 min(launch_speed) AS ev, min(launch_angle) AS angle
          FROM 'data/study/raw/contact.parquet'
          WHERE game_type='R' AND game_year BETWEEN 2018 AND 2026
            AND description='hit_into_play' AND launch_speed IS NOT NULL AND launch_angle IS NOT NULL
          GROUP BY game_year,game_pk,at_bat_number
          HAVING count(DISTINCT (batter,launch_speed,launch_angle))=1
        ), balls AS (
          SELECT *,median(ev) OVER (PARTITION BY yr,batter) AS med FROM dedup
        )
        SELECT yr, player_id, count(*) AS tracked,
               round(avg(ev) FILTER (WHERE ev>=med),5) AS upper_ev,
               countif(ev>=95 AND angle BETWEEN 8 AND 32) AS barrels_proxy
        FROM balls JOIN ids USING(batter) GROUP BY ALL
    """)
    db.sql(
        """COPY (FROM contact ORDER BY yr,player_id) TO 'data/study/contact.parquet' (FORMAT parquet)"""
    )
    return batters.records(
        db,
        """SELECT yr, count(*) AS players,sum(tracked)::BIGINT AS balls
                                 FROM contact GROUP BY yr ORDER BY 1""",
    )


def build_events(db, tmp):
    db.sql("""
        CREATE TEMP TABLE plays(gid VARCHAR,team VARCHAR,batter VARCHAR,pitcher VARCHAR,
            pn INTEGER,tb TINYINT,k TINYINT,hand VARCHAR);
        CREATE VIEW box AS SELECT * FROM 'data/batters/batters.parquet' WHERE game_type='regular'
    """)
    for year in range(2018, 2027):
        root = props.OUT if year == 2026 else RAW
        with ZipFile(root / f"{year}csvs.zip") as z, z.open(f"{year}plays.csv") as src:
            with (tmp / "plays.csv").open("wb") as dest:
                shutil.copyfileobj(src, dest)
        db.execute(
            """
            INSERT INTO plays
            SELECT gid,batteam,batter,pitcher,pn::INT,
                   single::INT+2*"double"::INT+3*triple::INT+4*hr::INT,k::INT,pithand
            FROM read_csv(?,header=true,all_varchar=true) WHERE pa='1' AND gametype='regular'
        """,
            [str(tmp / "plays.csv")],
        )
    db.sql("""CREATE TEMP TABLE repeated AS SELECT DISTINCT gid FROM
               (SELECT gid,pn FROM plays GROUP BY gid,pn HAVING count(*)>1)""")
    db.sql("DELETE FROM plays WHERE gid IN (SELECT gid FROM repeated)")
    batters.unique(db, "plays", "gid,pn")
    if db.sql(
        "FROM plays WHERE tb IS NULL OR tb NOT BETWEEN 0 AND 4 OR pn IS NULL LIMIT 1"
    ).fetchone():
        raise ValueError("Invalid PA")
    with (
        ZipFile(deployment.OUT / "pitching.zip") as z,
        BufferedReader(z.open("pitching.csv"), 1 << 20) as src,
        (tmp / "pitchers.csv").open("wb") as out,
    ):
        out.write(next(src))
        for line in src:
            if b"2018" <= line[3:7] <= b"2026":
                out.write(line)
    db.execute(
        """
        CREATE TEMP TABLE pitchers AS
        SELECT gid,team,id AS pitcher,p_bfp::INT AS bf,p_k::INT AS k,coalesce(p_gs='1',false) AS starter
        FROM read_csv(?,header=true,all_varchar=true) WHERE gametype='regular' AND stattype='value'
    """,
        [str(tmp / "pitchers.csv")],
    )
    batters.unique(db, "pitchers", "gid,pitcher")
    db.sql("""
        CREATE TEMP TABLE appearances AS
        SELECT gid,team,batter,count(*) AS pa,countif(tb>0) AS hits,sum(tb) AS bases,
               sum(k) AS k,list(tb ORDER BY pn) AS sequence
        FROM plays GROUP BY ALL;
        CREATE TEMP TABLE bad_batting AS
        SELECT coalesce(b.game_id,a.gid) AS game_id
        FROM box b FULL JOIN appearances a
          ON b.game_id=a.gid AND b.team=a.team AND b.player_id=a.batter
        WHERE b.plate_appearances IS DISTINCT FROM coalesce(a.pa,0)
           OR b.hits IS DISTINCT FROM coalesce(a.hits,0)
           OR b.strikeouts IS DISTINCT FROM coalesce(a.k,0)
           OR b.total_bases IS DISTINCT FROM coalesce(a.bases,0);
        CREATE TEMP TABLE bad_pitching AS
        SELECT gid FROM pitchers p FULL JOIN
          (SELECT gid,pitcher,count(*) AS n,sum(k) AS ks FROM plays GROUP BY ALL) a USING(gid,pitcher)
        WHERE bf IS DISTINCT FROM coalesce(n,0) OR k IS DISTINCT FROM coalesce(ks,0);
        CREATE TEMP TABLE bad AS
        SELECT game_id FROM bad_batting UNION SELECT gid FROM bad_pitching;
        CREATE TEMP TABLE histories AS
        WITH relief AS (
           SELECT gid,team,coalesce(sum(bf) FILTER(WHERE NOT starter),0)::INT AS relief_bf
           FROM pitchers GROUP BY ALL
        )
        SELECT b.game_id,b.team,b.player_id,b.opponent,b.game_date,b.completed_date,
               b.is_home,b.lineup_starter,b.lineup_slot,b.plate_appearances,b.hits,
               b.doubles+b.triples+b.home_runs AS xbh,b.strikeouts,b.walks,b.total_bases,
               r.relief_bf,b.park_verified,p.bats,a.sequence
        FROM box b JOIN relief r ON b.game_id=r.gid AND b.team=r.team
        LEFT JOIN 'data/batters/players.parquet' p ON b.player_id=p.player_id AND b.season=p.season AND b.team=p.team
        LEFT JOIN appearances a ON b.game_id=a.gid AND b.team=a.team AND b.player_id=a.batter
        WHERE b.forfeit IS NULL AND b.game_id NOT IN (SELECT game_id FROM bad)
    """)
    db.sql("""COPY (FROM histories ORDER BY completed_date,game_id,team,player_id)
              TO 'data/study/history.parquet' (FORMAT parquet, COMPRESSION zstd)""")
    db.sql(
        """COPY (FROM plays ORDER BY gid,pn) TO 'data/study/plays.parquet' (FORMAT parquet)"""
    )
    return dict(
        checks=batters.records(
            db,
            """
          SELECT (SELECT count(*) FROM repeated) AS repeated_play_games, (SELECT count(*) FROM plays) AS pa,(SELECT count(*) FROM bad_batting) AS batter_errors,
                 (SELECT count(*) FROM bad_pitching) AS pitcher_errors,
                 (SELECT count(*) FROM bad) AS quarantined_games""",
        )[0],
        seasons=batters.records(
            db,
            """
          SELECT year(game_date) AS year,count(distinct game_id) AS games,
                 sum(plate_appearances)::INT AS pa, max(relief_bf) AS peak_relief_bf,
                 countif(lineup_starter AND plate_appearances>0) AS eligible,
                 countif(lineup_starter AND plate_appearances=0) AS zero_pa
          FROM histories GROUP BY 1 ORDER BY 1""",
        ),
    )


def prepare(offline=False):
    report = dict(inputs=sources(offline))
    with (
        TemporaryDirectory(dir=OUT) as folder,
        duckdb.connect(config={"threads": 1}) as db,
    ):
        db.execute("SET enable_progress_bar=false")
        db.execute("SET memory_limit='2GB'")
        report.update(build_events(db, Path(folder)))
        report["contact"] = build_contact(db, Path(folder))
    report["panels"] = {
        f: fetch.checksum(OUT / f)
        for f in ("history.parquet", "contact.parquet", "plays.parquet")
    }
    save(OUT / "audit.json", report)
    print(report["checks"], report["seasons"], report["contact"], flush=True)
    return report
