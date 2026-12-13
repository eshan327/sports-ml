# MLB sportsbook catalog

December 13, 2026 · [Builder](../sportsml/catalog.py) · [Frozen counts and CSV digests](runs/catalog.json)

**Use SmartStake for timestamped FanDuel and DraftKings comparisons.** One hour before listed start, 191 games had complete full-game moneylines at both books under the diagnostic below. For longer history, the Archangel release provides opening, closing and last-listed snapshots with uneven book coverage. Its only timestamped series is a consensus. The catalog uses the existing local MLB releases only.

## Start here

After preparing the historical price tables, H01, H07 and H09, run from the repository root. The builder checks pinned sources without making requests, writes six aggregate CSVs and a small DuckDB database in `data/catalog/`, and compares cleanly across project paths via its JSON report. Views point to explicit absolute filenames. Rebuild after moving the project. The database does not duplicate the underlying price files. Open it read-only.

```sh
.venv/bin/python -m sportsml.catalog
cmp data/catalog/report.json research/runs/catalog.json
.venv/bin/python - <<'PY'
import duckdb
with duckdb.connect("data/catalog/mlb.duckdb", read_only=True) as db:
    db.sql("""
        SELECT book, market, pairs_60m, dates, full_game_labels
        FROM clock_coverage
        WHERE book IN ('draftkings','fanduel')
        ORDER BY market, book
    """).show()
    db.sql("""
        SELECT game_id, book, first_price AS home, second_price AS away, newest
        FROM smart_pairs_60m
        WHERE book IN ('draftkings','fanduel') AND market='moneyline'
        QUALIFY count(*) OVER (PARTITION BY game_id)=2
        ORDER BY game_id, book LIMIT 10
    """).show()
PY
```

## Tables and views

| Source | Full archive views | Focus or summary |
|---|---|---|
| [SmartStake game prices](https://huggingface.co/datasets/SmartStake/mlb-mainlines/tree/2f2bbc6e315e93a32bf417fc2e53be7bc84e14d8) | `smart_mainlines` | `mainlines` filters the two priority books. `smart_coverage` counts by label and market. `smart_pairs_60m` reconstructs one cutoff across suppliers. `clock_coverage` counts those pairs. |
| [SmartStake player props](https://huggingface.co/datasets/SmartStake/mlb-player-props/tree/7cedfd3fe29f2de4f675039410a48160739323fc) | `smart_props` includes result fields | `player_props` filters the two books and hides result and won. `props_coverage` includes result-field completeness. |
| [SmartStake lineup reactions](https://huggingface.co/datasets/SmartStake/mlb-lineup-reactions/tree/94c5b194a8d12c7f3a560a7c9569c28c7524d019) | `smart_lineups` | `lineup_prices` filters the two books. `lineups_coverage` counts windows' rows by market. |
| [Archangel0x01 MLB v4](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4) | `archive_games`, `archive_books`, `archive_history` | `archive_coverage` and `consensus_coverage` separate season, regular/postseason, provider, market and price type. |

The six coverage tables are also CSV files named after their tables. The timestamp columns in the views use UTC without an attached offset. `matched_events` links [H01](replay.md) game IDs to Retrosheet IDs where reconciled. It includes outcome availability, which is retrospective. Archangel has separate numeric game IDs. Never equate IDs across publishers.

## What the two books cover

| Local release | All rows | Provider labels | DraftKings rows | FanDuel rows |
|---|---:|---:|---:|---:|
| Game markets, June 30–August 7 game dates | 149,734,016 | 67 | 1,486,275 | 5,455,845 |
| Changed-minute props, March–June | 582,421,320 | 74 | 42,337,487 | 5,655,619 |
| Lineup windows, March–July | 85,030,536 | 73 | 5,064,125 | 1,440,862 |

Both books appear on 487 game IDs in the mainline release. The player-prop release includes 1,017 DraftKings and 1,012 FanDuel game IDs. The lineup release has 1,229 and 1,233 respectively. The two player archives share provenance and overlap in time. Repeated prices and overlapping lineup windows are not additional games. A non-null result is only a provider statistic. The [H09 audit](props.md) documents grade disagreements. Keep calendar and role checks separate from quote pairing. The roster of labels includes exchanges and products with distinct rules.

### One-hour game price diagnostic

| Full-game market | DraftKings pairs | FanDuel pairs | Both books | Same signed line |
|---|---:|---:|---:|---:|
| Moneyline | 262 | 253 | 191 | 191 |
| Run line | 258 | 274 | 190 | 20 |
| Total runs | 229 | 223 | 145 | 124 |

Use the 390 H01 games retained after schedule and identity screening. Look back 120 minutes from the cutoff. For each book, market, side and normalized line retain the latest update, including state changes. Reject competing states at the identical timestamp, inactive or alternate legs, exchange identifiers, prices at or below 1.02, pairs more than two minutes apart, overround outside 0–15%, and cases with multiple qualifying lines. The prices are home then away, or over then under. Reverse away handicap signs to get the home strike. A main-line designation can change. Carrying the last qualifying state still cannot establish continuous availability.

A match in both columns can involve different contracts. The clock screen is a structural check, and the full-game labels count only ordinary matched outcomes. It gives no assurance of settlement, independent feeds, eligibility, execution or volume. In particular, first-five and first-inning moneyline pairs have no verified tie treatment. See [H13](firstfive.md).

### Longer historical pricing

Across 20,708 unique games, the Archangel files include 551,771 book-price rows over 27 provider labels. No duplicate or conflicting game/book/market/price-type key was found. The current DraftKings label has paired opening, closing and last-listed snapshots on 2,464 games in each of three markets from March 25 through October 18, 2026. FanDuel has only last-listed snapshots on 782 games in each market from June 21 through August 23, 2023. Keep `DraftKings (old)` separate. It has 8,920 last-listed moneyline games and 389 with opening and closing snapshots apiece.

The 361,155 timed TeamRankings consensus rows run through August 17, 2023. We found 661 rows beyond one per game/market/time, 659 conflicting timestamp keys, and 675 timestamp keys at or after listed start. The coverage tables count a board as paired when both relevant American prices have absolute magnitude at least 100, the line is present only where required, and all rows at that key agree. For consensus the prestart count requires at least one such state before start. Never backfill a missing named price with consensus or treat a last listing as a verified close.

SmartStake (2026), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Transformations include filtering, quote pairing, clock comparisons and grouped counts.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
