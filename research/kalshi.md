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
