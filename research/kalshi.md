# Kalshi · MLB public observations

**The first capture found 30 two-sided futures markets on a single 2027 championship event.** No game, spring-training or sampled player prop markets were open in the monitored series. This is useful for validating the collector. Thirty outcomes on one championship share a settlement event and provide no evidence about single-game performance.

## First run · December 13, 2026

From 21:06:04 to 21:06:10 UTC, 25 unauthenticated public GET requests returned the monitored series listings, a batch of 30 books and 64 public trades across the six selected high-volume futures tickers in the preceding 24 hours. No sampled trade page had a continuation cursor. The raw response digests and derived files passed an offline verification. No credentials, account access, order submission or portfolio actions are used.

One book illustrates the difference between size and price. At the 21:06:09.412 UTC client receipt, the `KXMLB-27-LAD` top YES bid was $0.1530 for 61.65 contracts. The top NO bid was $0.8340 for 10.96. Subtracting the NO bid from one gives the implied YES ask of $0.1660 for 10.96 contracts. The displayed spread was $0.0130. This is historical displayed depth. Orders can disappear, and actual acceptance, fees, local eligibility, and account-specific limits remain unknown.

## Reproduction and scope

```sh
.venv/bin/python -m sportsml.kalshi
.venv/bin/python -m sportsml.kalshi --offline
```

The first command appends a new private snapshot under `data/kalshi/<UTC-time>-<nonce>/`. The second checks the latest finalized manifest against its SHA-256 sidecar, then verifies each decompressed raw response and the derived JSONL files on completed runs. It performs no network activity. A partial run can carry an error type and HTTP status and exits nonzero. Ignore directories without a final digest when interpreting results. A digest detects local changes but provides no external proof of acquisition time.

* **Discovery.** Kalshi documents [public read access](https://docs.kalshi.com/getting_started/quick_start_market_data). The [series directory](https://docs.kalshi.com/api-reference/market/get-series-list) informed the explicit MLB allowlist in [kalshi.py](../sportsml/kalshi.py). Every run queries [open markets](https://docs.kalshi.com/api-reference/market/get-markets) for those 18 series, at most three pages of 1,000 per series. Check the page-cap, duplicate and rejection counts. Only active $1 binary contracts with matching series and event prefixes enter the sample.
* **Separation.** Track MLB game winners, totals and spreads for full games and first five innings separately from strikeout and total-base props, spring games, and championship, pennant and division futures. There is no automatic assumption that a currently open game is pregame. Resolve the historical event clock and read each market's archived rules before comparison with another quote source.
* **Sampling.** Rank within group by published 24-hour volume then ticker. Take at most 600 game books, 200 prop books, 60 spring books and 180 futures books. Read [multiple books](https://docs.kalshi.com/api-reference/market/get-multiple-market-orderbooks) in batches of 30 with repeated ticker parameters. Preserve all returned levels, exact decimal strings, absent or one-sided states and flags for locked or crossed books. Kalshi's [book documentation](https://docs.kalshi.com/api-reference/market/get-market-orderbook) defines the complementary asks and identical quantities. A missing side gets no invented price.
* **Trades.** Read one [public trade page](https://docs.kalshi.com/api-reference/market/get-trades) per selected ticker, at most 100 prints since 24 hours before collection started. Sample at most eight game, three prop, three spring and six futures tickers. Check partial pages. Deduplicate overlapping snapshots by trade ID before aggregation. Preserve block flags and exchange creation times. These are other participants' prints, with no queue priority or fill inference for this project.
* **Clocks.** Each manifest records local send and receipt UTC, HTTP Date, response size, URL, status and SHA-256. The book has a client receipt time, without a verified exchange snapshot creation timestamp. The listing's updated time is a separate field. All calls are sequential with at least 250 ms between starts, an eight-second request timeout and an 80-second process alarm on this Mac. The API is read via `external-api.kalshi.com/trade-api/v2`. Keep archived JSON, rules and derived records local. Public access alone establishes no general redistribution rights.

## Shared local data cleaning

`sportsml.exchanges tick` and `once` incrementally index finalized captures from both venues after sampling. Direct venue commands only append raw captures. To import those or catch up without network activity, run the following from the project root.

```sh
.venv/bin/python -B -m sportsml.exchanges clean
.venv/bin/python -B -m sportsml.exchanges status
```

The private `data/exchanges/clean.sqlite3` index is derived. Preserve original receipts and manifests. Import verifies new receipt digests, validates identities, prices and quantities, then commits each receipt in one transaction. A failed parse leaves the receipt unindexed for review. Incomplete Kalshi attempts contribute no quotes. Re-running skips previously indexed receipts. A routine catch-up does not rehash every earlier file.

| Table or view | Meaning |
|---|---|
| `receipts` | Relative capture marker, provider result, snapshot and trade row counts, and trade messages without sufficient identity. |
| `snapshots` | One best bid and ask with sizes per observed outcome. Keep venue, scope, event, market, asset, outcome, source and capture together. Repeated snapshots are observations, never trades. |
| `trades` | One row per venue and provider trade ID. Keeps first receipt time, last observation time, repeat count, block flag where known and conflict indicator. |
| `unique_trades` | Excludes reused IDs with conflicting terms and future-dated prints. Filter on `received_utc` for information available to the collector. |

The initial offline check used two Kalshi and three [Polymarket](polymarket.md) receipts. Kalshi's 60 binary book observations became 120 outcome rows. Both snapshots covered the same 64 public prints. The index reduced 128 trade rows to 64 IDs, each with two observations. Re-import added no rows. An in-memory check verified conflicts, first-observed order, duplicate IDs across venues, crossed books and clock flags.

For Kalshi the asset key is ticker plus YES or NO. A trade price corresponds to the recorded taker's outcome. The complementary book sides mirror each other and cannot be added as independent depth. `clock_flag='unknown'` is expected for Kalshi books because their exchange observation time is absent. `received_utc` remains available. Restriction status is unknown when null. Quote prices and sizes are numeric for analysis, with original precision retained in the source files. Neither common field names nor the `games`, `props`, `spring` and `futures` groups establish identical contracts or settlement across venues.

```sql
SELECT venue, scope, source, state, clock_flag, count(*) AS observations
FROM snapshots
GROUP BY venue, scope, source, state, clock_flag;

SELECT venue, count(*) AS prints, sum(observations) AS archived_rows
FROM unique_trades GROUP BY venue;
```
