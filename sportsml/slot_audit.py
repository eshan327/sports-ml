"""D02. Reconstruct fifth-slot visits for the archived H18 PA-four risk set."""

import json
from pathlib import Path

import duckdb
import numpy as np

from .fetch import checksum

RUN = Path("research/runs/slot-audit.json")
H17 = Path("data/study")
H18 = Path("data/lineup_study")


def starts(db, year):
    # Team PA numbers start at 1. A slot's fifth visit is its initial number + 36.
    query = """
        WITH h AS (SELECT * FROM history WHERE year(game_date) = ?),
        ordered AS (
            SELECT gid, team, batter,
                   row_number() OVER (PARTITION BY gid, team ORDER BY pn) AS n
            FROM plays SEMI JOIN h ON gid = game_id
        ), lineups AS (
            SELECT gid, p.team, list(batter ORDER BY n) AS batters,
                   bool_or(lineup_slot IS DISTINCT FROM (n-1)%9+1) AS mismatch
            FROM ordered p LEFT JOIN h ON gid=game_id AND p.team=h.team AND batter=player_id
            GROUP BY gid, p.team
        )
        SELECT game_id, player_id, is_home, lineup_slot, mismatch,
               game_date - DATE '0001-01-01' + 1 AS ordinal,
               least(total_bases, 2) AS outcome,
               plate_appearances >= 4 AND list_sum(sequence[:4]) < 2 AS at_risk,
               plate_appearances >= 5 AS continued,
               len(batters) >= lineup_slot + 36 AS reached,
               coalesce(batters[lineup_slot + 36] = player_id, false) AS retained
        FROM h JOIN lineups ON game_id=gid AND h.team=lineups.team
        WHERE lineup_starter AND plate_appearances > 0
        ORDER BY game_date, game_id, h.team, player_id
    """
    return db.execute(query, [year]).fetchnumpy()


def aligned(d, previous, forecast):
    for old, field in (
        ("gid", "game_id"),
        ("player", "player_id"),
        ("day", "ordinal"),
        ("y", "outcome"),
    ):
        np.testing.assert_array_equal(previous[old], d[field])
    np.testing.assert_array_equal(forecast["actual_slot"], d["lineup_slot"])
    np.testing.assert_allclose(forecast["control"], previous["boost_pa"], atol=1e-10, rtol=0)
    steps = forecast["steps"]
    fourth = steps[steps[:, 1] == 3]
    idx = np.flatnonzero(d["at_risk"])
    np.testing.assert_array_equal(fourth[:, 0], idx)
    np.testing.assert_array_equal(fourth[:, 2], d["continued"][idx])
    clean = idx[~d["mismatch"][idx]]
    np.testing.assert_array_equal(d["continued"][clean], d["retained"][clean])
    return np.rec.fromarrays(
        [d[key][idx] for key in ("is_home", "lineup_slot", "mismatch", "reached", "retained")]
        + [fourth[:, 4], fourth[:, 5]],
        names="home,slot,mismatch,reached,retained,mixture,oracle",
    )


def summary(rows):
    n, reached, retained = len(rows), int(rows.reached.sum()), int(rows.retained.sum())
    return {
        "at_risk": n,
        "slot_not_reached": n - reached,
        "slot_reached": reached,
        "slot_reach_rate": round(reached / n, 9),
        "replaced_when_reached": reached - retained,
        "starter_continued": retained,
        "retention_given_reached": round(retained / reached, 9) if reached else None,
        "observed_continuation": round(retained / n, 9),
        "inferred_slot_forecast": round(float(rows.mixture.mean()), 9),
        "actual_slot_forecast": round(float(rows.oracle.mean()), 9),
    }


def audit():
    manifest = json.loads((H18 / "manifest.json").read_bytes())
    panels = json.loads(RUN.with_name("h17.json").read_bytes())["audit"]["panels"]
    files = {H17 / f: panels[f] for f in ("history.parquet", "plays.parquet")}
    for year in (2024, 2025):
        for path, group in (
            (H17 / f"pred-{year}.npz", "inputs"),
            (H18 / f"forecast-{year}.npz", "outputs"),
        ):
            files[path] = manifest[group][str(path)]
    for path, digest in files.items():
        if checksum(path) != digest:
            raise ValueError(f"Changed input {path}")

    parts = []
    with duckdb.connect() as db:
        db.read_parquet(str(H17 / "history.parquet")).create_view("history")
        db.read_parquet(str(H17 / "plays.parquet")).create_view("plays")
        for year in (2024, 2025):
            with (
                np.load(H17 / f"pred-{year}.npz") as previous,
                np.load(H18 / f"forecast-{year}.npz") as forecast,
            ):
                parts.append(aligned(starts(db, year), previous, forecast))
    rows = np.concatenate(parts).view(np.recarray)
    ref = json.loads(RUN.with_name("h18.json").read_bytes())
    if len(rows) != ref["baseball"]["pooled"]["continuation"]["after_4"]["oracle"]["n"]:
        raise ValueError("Incomplete H18 fourth-PA risk set")
    clean = rows[~rows.mismatch]
    return {
        "study": "D02",
        "years": [2024, 2025],
        "sha256": {str(p): v for p, v in files.items()},
        "before_cyclic_check": len(rows),
        "excluded_team_order_mismatch_starts": len(rows) - len(clean),
        "all": summary(clean),
        "home": summary(clean[clean.home]),
        "away": summary(clean[~clean.home]),
        "by_slot": {str(s): summary(clean[clean.slot == s]) for s in range(1, 10)},
    }


if __name__ == "__main__":
    result = audit()
    if result != json.loads(RUN.read_bytes()):
        raise ValueError("D02 differs from its saved snapshot")
    print(json.dumps(result, indent=2))
