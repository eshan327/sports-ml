# MLB sportsbook and prediction-market data

**December 13, 2026 · [Hosted handoff](hosting.md).** The Mac LaunchAgents were removed. The private cloud job now runs the original collection logic. Local checks read the old snapshot. Do not start another writer. The local setup below records the earlier configuration.

December 13, 2026. Use these commands from the repository root. They inspect local captures without taking any action on an account.

```sh
.venv/bin/python -m sportsml.schedule report mlb
.venv/bin/python -m sportsml.exchanges status
.venv/bin/python -m sportsml.extra
.venv/bin/python -m sportsml.lineupfeed
.venv/bin/python -m sportsml.lineup_paper status
launchctl list | grep local.sports-ml
```

[Confirmed lineup receipts and P03](p03.md) use the same scheduled process and an independent free quota. Only the idle branch polls SportsAPI Pro. The forecast comparison reads receipts that were already present before the scheduled decision minute.

## Sportsbook coverage

The version 2 collection policy begins December 14, 2026 Eastern. The [H17 protocol](protocol-v18.md) sets out the 2027 prospective study. Collection can start before a model is ready. The separate [P01 study](prospective.md) still uses the same three primary snapshots, four books and score checks. Exchange collection is unchanged.

[The Odds API bookmaker directory](https://the-odds-api.com/sports-odds-data/bookmaker-apis.html) identifies which suppliers are offered on the free plan. The [API documentation](https://the-odds-api.com/liveapi/guides/v4/) groups ten named bookmakers into one region equivalent. The scheduled collector requests these panels. Book participation varies by market and date.

| Eastern time | Request | Maximum credits |
|---|---|---:|
| 18:00, 18:05, 18:50 | Moneylines, spreads, totals for DraftKings, FanDuel, BetMGM, BetRivers, Pinnacle, theScore Bet, Bally Bet, Hard Rock Bet, betPARX and BetOnline | 9 per day |
| 18:00 | Batter total bases and pitcher strikeouts from the primary ten books for one selected game | 2 |
| 18:05 | Repeat total bases for the same game. With no draw, use the previous ten-book supplementary moneyline panel instead | 1 |
| 18:50 | [Score reconciliation](prospective.md) if there are prior eligible slates | 2 |
| 18:55–19:55, one tick | Repeat total bases at the last five-minute tick at least five minutes before the original listed start | 1 |

**Sampling.** Use the scheduled 18:00 MLB receipt received within its minute. Include unique valid event identifiers with distinct teams and starts from 19:00 through 20:00 Eastern, inclusive. The selected event has the lowest SHA-256 of the UTF-8 string `H17-v2|YYYY-MM-DD|event_id` using that Eastern date. Preserve the candidate IDs, selected event, teams, original start and computed late slot in the primary receipt. The draw ignores quote availability and model outputs. There is no redraw or substitution after a missing board. A failed 18:05 check does not prevent the later check. For a 19:12 start the late slot is 19:05. Use actual UTC receipt times for elapsed delays.

**Budget.** The [free plan](https://the-odds-api.com/) provides 500 monthly credits. A full day costs at most 15, including the possible two-credit score request. At most 31 late attempts per UTC month keep the scheduled ceiling at 465 even when the last February slate falls in March UTC and daylight saving time begins during March. Leave 25 credits in reserve. Each supplementary call checks the latest balance and protects the remaining primary and score requests that month. The near-start check has a separate reservation and a fresh free MLB discovery. It can run without an 18:50 attempt. After UTC midnight it protects all of the new UTC day's primary and score requests. The 100-attempt limit still applies to primary reservations only. Missed windows, manual use and other consumers of the same key can reduce coverage.

**Earlier policy.** Receipts without the version marker retain the December 13 version 1 replay. That selection used the earliest start one to five hours after 18:00, with ties broken by event ID. The 18:05 supplement always covered BetUS, Bovada, LowVig, MyBookie, BetAnySports, Betsson, Coolbet, Unibet NL, William Hill and 1xBet. The original total-bases repeat ran at 18:50 if that event was still listed. Two manual validations of the named panels returned HTTP 200 and empty MLB arrays on December 13 at 21:04 UTC. Both cost zero, leaving 498. MLB, preseason and World Series futures were inactive. Participation varies by market and book. Offshore and international prices are market references only. The provider cautions that Pinnacle can be delayed.

### Reading the version 2 player snapshots

Use `prop_quotes` for accepted pairs at every receipt, including identical timestamps. This view is installed by the next collector run or the offline additive index sync. The separate `mlb_timeline` below filters repeated updates and covers primary, legacy and fallback panels only.

```sh
sqlite3 -readonly -header -column data/capture.sqlite3 \
  "SELECT slot,role,received,updated,book,player,line,over_decimal,under_decimal
   FROM prop_quotes WHERE market='batter_total_bases' AND line=1.5
   ORDER BY received DESC LIMIT 20"
```

The [event odds endpoint](https://the-odds-api.com/liveapi/guides/v4/#get-event-odds) returns market-level clocks. Requests include source IDs and published limits where available. Neither establishes personal capacity. [Player prop updates](https://the-odds-api.com/sports-odds-data/update-intervals.html) are nominally one minute apart. The [provider guide](https://the-odds-api.com/liveapi/guides/v4/#get-odds) describes a stopped clock and eventual removal after a suspension or closure. Record absent books, markets, players, changed lines, one-sided quotes, invalid clocks and explicit status flags separately. A gap alone cannot establish its cause. The same event, original start and ordered teams must match. The delayed study requires a newer market clock on the original contract. Even a fresh quote cannot establish acceptance.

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

The hosted exchange process runs [Kalshi](kalshi.md) and [Polymarket](polymarket.md) collectors in parallel at noon, 4 PM, 6 PM, 6:05 PM, 6:50 PM and 9 PM Eastern. The three shared minutes support comparisons with the sportsbook feed. Compare actual receive times before joining. These are samples, with no interpolation during sleep or network gaps. In-season loads, host uptime and simultaneous book freshness remain open questions.

* [Kalshi public market data](https://docs.kalshi.com/getting_started/quick_start_market_data) supplies full displayed depth and selected public trades. [Kalshi WebSockets](https://docs.kalshi.com/getting_started/quick_start_websockets) require authentication. The installed client uses public REST. No account key was created.
* [Polymarket public data](https://docs.polymarket.com/market-data/realtime-data) includes outcome books and a short WebSocket sample. The global market data service is separate from Polymarket US. The observed futures were flagged restricted. No wallet, account or eligibility assumptions.
* Treat a contract, its event and each outcome token as distinct units. Repeated trades overlap across snapshots. Deduplicate trade IDs. Reject mismatched settlement rules and stale or one-sided books. Displayed depth cannot guarantee a fill.

Run `.venv/bin/python -m sportsml.exchanges once` for a new public sample. Each attempt gets a UTC marker under `data/exchanges/`. A matching JSON report records both worker outcomes. A marker alone means a pending or interrupted run. Each venue keeps its own raw archive. The [odds recovery drill](health.md) backs up the SQLite database only. The exchange files also need a separate disk for protection from device loss.

The schedule is generated by `.venv/bin/python -m sportsml.exchanges plist`. Its former path was `~/Library/LaunchAgents/local.sports-ml.exchanges.plist`. To pause for this login, use `launchctl bootout "gui/$(id -u)/local.sports-ml.exchanges"`. To resume, use `launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/local.sports-ml.exchanges.plist"`. For the separate sportsbook job see [collector setup](capture.md).
