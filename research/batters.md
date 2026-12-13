# Batter-game panel · 2018–26

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

**598,789 player-game rows cover 20,335 games, 3,548 players and 1,535,360 plate appearances.** The [run record](runs/batters.json) gives season-level coverage, mismatches and hashes. These are completed-game observations. A lineup position here cannot establish when the batting order became public.

The [Retrosheet daily logs](https://www.retrosheet.org/downloads/csvdownloads.html) provide [batting](https://retrosheet.org/downloads/batting.zip) and [player](https://retrosheet.org/downloads/allplayers.zip) archives. We kept the [value rows](https://www.retrosheet.org/downloads/csvoverview.html) for regular games and the two 2018 tiebreaker games coded `playoff` that also appear in the [game logs](https://www.retrosheet.org/gamelogs/index.html). Other postseason and All-Star rows remain in the raw archive. See the [field dictionary](https://www.retrosheet.org/downloads/csvcontents.html) and [reuse notice](https://www.retrosheet.org/notice.txt).

| Under data/batters/ | Unique key | Purpose |
|---|---|---|
| batters.parquet | game_id, team, player_id | Realized slot, sequence, starter flag, pinch roles, batting counts, total bases, game and completion dates |
| players.parquet | season, team, player_id | First and last name, batting and throwing hand for 14,497 player-team-seasons |
| team_checks.parquet | game_id, team | Team count, identity, park and lineup reconciliation |

* All 40,670 team-games reconciled on 17 offensive totals including hits, walks, strikeouts and runs. All 366,030 starting lineup slots matched game-log IDs and every player joined the directory. Both files share the same publisher.
* Venue codes disagreed on **82 games in 2026**. The batting file gave STP01 for 81 games with game-log code TAM02 and for BOS202609270 with game-log code BOS07. Both codes are retained as `batting_park` and `park`. The 2,404 affected rows have `park_verified=false` and `team_verified=false`. Quarantine for park-sensitive work until separately resolved.
* Only 416,999 rows have a plate appearance. Of 181,790 without one, 142,011 lack a batting slot. A zero-appearance record does not establish a settled under. A starter can leave before batting. Verify each contract's grade policy. Total bases equal hits plus doubles plus twice triples plus three times home runs.
* Use IDs across trades, preserve team and game number for the 736 multiple-game-date games and lag statistics by completion date for the 31 delayed games. A complete season directory is a retrospective crosswalk, insufficient for reconstructing active rosters. In any pregame replay, retain the independent timestamped announcement or mark lineup information unavailable.

## Rebuild

Run from the project root. The initial command for batter logs checks both source hashes before building. Two offline builds reproduced the report including all three Parquet hashes.

```sh
.venv/bin/python -m sportsml.baseball
.venv/bin/python -m sportsml.batters
.venv/bin/python -m sportsml.batters --offline
cmp data/batters/report.json research/runs/batters.json
```

A conservative historical aggregate for a July 1, 2026 decision, leaving a full calendar day for prior completions, can be queried with DuckDB.

```sql
SELECT player_id, sum(plate_appearances) AS pa, sum(total_bases) AS tb
FROM 'data/batters/batters.parquet'
WHERE season = 2026 AND completed_date <= DATE '2026-06-29'
  AND team_verified AND directory_matched
GROUP BY player_id
ORDER BY pa DESC, player_id;
```
