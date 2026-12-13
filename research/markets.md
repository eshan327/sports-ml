# MLB sportsbook and prediction-market data

December 13, 2026. Use these commands from the repository root. They inspect local captures without taking any action on an account.

```sh
.venv/bin/python -m sportsml.schedule report mlb
.venv/bin/python -m sportsml.exchanges status
.venv/bin/python -m sportsml.extra
launchctl list | grep local.sports-ml
```

## Sportsbook coverage

[The Odds API bookmaker directory](https://the-odds-api.com/sports-odds-data/bookmaker-apis.html) identifies which suppliers are offered on the free plan. The [API documentation](https://the-odds-api.com/liveapi/guides/v4/) groups ten named bookmakers into one region equivalent. The scheduled collector requests these panels. Book participation varies by market and date.

| Eastern time | Request | Maximum credits |
|---|---|---:|
| 18:00, 18:05, 18:50 | Moneylines, spreads, totals for DraftKings, FanDuel, BetMGM, BetRivers, Pinnacle, theScore Bet, Bally Bet, Hard Rock Bet, betPARX and BetOnline | 9 per day |
| 18:00 | Batter total bases and pitcher strikeouts at the first ten books for a single game | 2 |
| 18:05 | Moneylines for BetUS, Bovada, LowVig, MyBookie, BetAnySports, Betsson, Coolbet, Unibet NL, William Hill and 1xBet | 1 |
| 18:50 | Repeat batter total bases for the original event if still listed | 1 |
| 18:50 | [Score reconciliation](prospective.md) if there are prior eligible slates | 2 |

A complete active day costs at most 15 credits. A full 31-day schedule uses at most 465 of 500, leaving 35. Supplementary calls require capacity for remaining primary odds and scores plus a 25-credit reserve. Manual reads and other consumers can reduce coverage. The 100-attempt monthly cap applies to primary odds reservations. Extra and score reads have separate, unique reservations tied to scheduled attempts. No live odds calls fire during an inactive league discovery. Two manual validations of the named panels returned HTTP 200 and empty MLB arrays on December 13 at 21:04 UTC. Both cost zero, leaving 498. MLB, preseason and World Series futures were all inactive on that provider. No claim that 20 books will all quote a game.

The extra game is the earliest start between one and five hours after the initial slot, breaking ties by event ID. The four-book [P01 test](prospective.md) stays fixed. Extra books cannot retroactively make a panel eligible. Offshore and international prices are market references only. The provider cautions that Pinnacle can be delayed.

### Reading the MLB timeline

Use the `mlb_timeline` view in `data/capture.sqlite3` for first sightings of provider updates. The scheduled job adds normalized pairs after each collection window. The earlier discovery checks found MLB inactive, so the initial local timeline on December 13 contains zero observations. The manually validated empty arrays were outside this scheduled series.

```sh
sqlite3 -readonly -header -column data/capture.sqlite3 \
  "SELECT received,updated,panel,book,event,market,player,line,first_decimal,second_decimal
   FROM mlb_timeline WHERE book IN ('draftkings','fanduel')
   ORDER BY received DESC,id DESC LIMIT 20"
```

| Market | First side | Second side | Line |
|---|---|---|---|
| Moneyline | Home | Away | Empty |
| Spread | Home | Away | Signed home handicap |
| Total, total bases, strikeouts | Over | Under | Shared threshold |

Use UTC `received` for availability. `updated` comes from the provider, with `update_level` indicating market or book scope. The view keeps the first observation and then only strictly newer provider timestamps within the same event ID, teams, scheduled start, book, market, player description and threshold. A fresh update may carry unchanged prices. Later repeats, backward timestamps and changes bearing the same timestamp stay available in the receipt-level tables for auditing. No interpolation or imputed availability across gaps. Restrict by `received` before comparing books. A shared slot or request ID does not establish simultaneous availability.

Supplementary moneylines must match the primary event and pass its two-sided price and clock filters. [Player markets](https://the-odds-api.com/sports-odds-data/betting-markets.html) require an exact Over and Under on the same player description and positive integer or half-point line. Repeated sides, conflicting spelling within the same case-folded group, invalid decimal payouts and absent market timestamps are rejected. An update must be at most 300 seconds old and the game must start more than two minutes after receipt. These observations use provider descriptions. Assigning MLB player IDs, checking participation and verifying book-specific settlement rules remain necessary before grading.

I found no documented free direct retail sportsbook API for these two priority books. [FanDuel](https://www.fanduel.com/terms) restricts automated access without permission and [DraftKings Sportsbook](https://sportsbook.draftkings.com/legal/us-terms-of-use) restricts automated collection. This system uses an authenticated data provider and downloadable research archives. It never signs into betting accounts or scrapes retail sites. Historical access starts with the [DuckDB catalog](catalog.md) and [additional archives](archive.md).

## Exchange coverage

A separate macOS LaunchAgent runs [Kalshi](kalshi.md) and [Polymarket](polymarket.md) collectors in parallel at noon, 4 PM, 6 PM, 6:05 PM, 6:50 PM and 9 PM Eastern. The three shared minutes support comparisons with the sportsbook feed. Compare actual receive times before joining. These are samples, with no interpolation during sleep or network gaps. In-season loads, host uptime and simultaneous book freshness remain open questions.

* [Kalshi public market data](https://docs.kalshi.com/getting_started/quick_start_market_data) supplies full displayed depth and selected public trades. [Kalshi WebSockets](https://docs.kalshi.com/getting_started/quick_start_websockets) require authentication. The installed client uses public REST. No account key was created.
* [Polymarket public data](https://docs.polymarket.com/market-data/realtime-data) includes outcome books and a short WebSocket sample. The global market data service is separate from Polymarket US. The observed futures were flagged restricted. No wallet, account or eligibility assumptions.
* Treat a contract, its event and each outcome token as distinct units. Repeated trades overlap across snapshots. Deduplicate trade IDs. Reject mismatched settlement rules and stale or one-sided books. Displayed depth cannot guarantee a fill.

Run `.venv/bin/python -m sportsml.exchanges once` for a new public sample. Each attempt gets a UTC marker under `data/exchanges/`. A matching JSON report records both worker outcomes. A marker alone means a pending or interrupted run. Each venue keeps its own raw archive. The [odds recovery drill](health.md) backs up the SQLite database only. The exchange files also need a separate disk for protection from device loss.

The schedule is generated by `.venv/bin/python -m sportsml.exchanges plist`. Its installed path is `~/Library/LaunchAgents/local.sports-ml.exchanges.plist`. To pause for this login, use `launchctl bootout "gui/$(id -u)/local.sports-ml.exchanges"`. To resume, use `launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/local.sports-ml.exchanges.plist"`. For the separate sportsbook job see [collector setup](capture.md).
