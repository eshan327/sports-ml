# MLB prediction-market observations

**Two public samples worked. Neither contained a single MLB game.** On December 13, 2026, captures beginning at 21:06:54 and 21:07:41 UTC each returned four active baseball events, 73 active markets and 146 unique outcome books. All four events concerned 2027 futures or scheduling. They covered World Series winners, World Series participants, season length and first-game timing. A video game cover market carried the MLB tag and was excluded.

Both reads returned 112 books with bids and asks, 28 with one side, and six empty. In the first capture the median difference between receipt time and the book's timestamp was 8,508 seconds. In both captures 80 books had timestamps over an hour old. An unchanged market and an outdated feed are different possible explanations. Each four-second public stream sample supplied 100 initial book snapshots in one frame, without subsequent updates. These brief windows cannot establish continuous availability.

**All 73 included markets carried a restriction flag at the event or market level.** Public visibility establishes no personal trading eligibility. The [collector](../sportsml/polymarket.py) uses only public data endpoints. It does not use wallets, keys, user channels, orders or location overrides. It does not access a separate US exchange. Keep this market data distinct from sportsbook odds, fills and personal capacity. A contract's rules, fees and share quantities affect any comparison.

## Capture and audit

Run from the project root. The first command makes public requests. The second verifies the latest completed local receipt and prints its summary without contacting the provider.

```sh
.venv/bin/python -B -m sportsml.polymarket
.venv/bin/python -B -m sportsml.polymarket --offline
```

The collector stores separate files for every attempt in `data/polymarket/YYYY-MM-DD/` by UTC start. Each compressed JSONL file holds provider responses with local receipt clocks. A JSON completion marker contains counts, failures and the SHA-256 of the compressed file. A raw file without a marker may be incomplete. The first two files were `210654733383-ebad83cb.jsonl.gz` and `210741855633-fb62e9e3.jsonl.gz`. The first stream sample links to the event class through token identity. Later samples also label stream records directly. Review the status before consuming any rows.

- [Gamma sports metadata](https://docs.polymarket.com/api-reference/sports/get-sports-metadata-information) identified MLB primary tag 100381. [Keyset discovery](https://docs.polymarket.com/api-reference/events/list-events-keyset-pagination) requests active, open events with that tag, checks the MLB slug and excludes video-game tags. At most eight pages of 50 events are read per run. Preserve contract questions, outcome names, resolution language, schedule fields and token mappings at observation time. Games are identified by game ID, MLB series with a start time, or a sports-market type with game start. Other qualifying events are grouped separately under futures. Recheck classification when the season returns.
- [Public batch books](https://docs.polymarket.com/api-reference/market-data/get-order-books-request-body) uses POST to read snapshots. The collector prioritizes games, requests at most 2,000 tokens in batches of 100 and verifies token and condition identity before accepting a book. It stores full levels and sizes, best prices, exchange timestamp, and local request and response times. Conflicting, crossed, malformed or absent books are flagged. A two-sided book means a bid and ask for **one** token. Opposite tokens can mirror liquidity.
- [Market WebSocket](https://docs.polymarket.com/api-reference/wss/market) samples up to 100 validated tokens, 100 frames or four seconds. Stream status is independent of the REST result. There is no cross-run order-book reconstruction. Request failures and coverage caps are recorded. Partial or failed REST runs exit nonzero. Empty discovery can be a legitimate result. The collector uses a 72-second internal time budget.

Synthetic checks covered game and video-game classification, best-level selection, invalid and crossed prices and mismatched identities. Re-reading the second sample offline reproduced its summary and verified its digest. All raw data stays private.

## Local normalized snapshots

The [shared SQLite index](kalshi.md#shared-local-data-cleaning) updates after joint captures. Run `.venv/bin/python -B -m sportsml.exchanges clean` for a local catch-up. It joins each asset to that capture's Gamma event, market and named outcome, verifies the condition ID, and retains restriction status. The first three Polymarket captures contributed 438 REST and 300 WebSocket book snapshots, all futures. WebSocket snapshots can repeat REST information. Use `source='rest'` for one polling stream. Deltas never replace full books.

The index keeps the provider clock separate from local receipt UTC, flagging future timestamps and book clocks older than an hour. It distinguishes missing, empty, one-sided, two-sided, invalid and crossed or locked states. Keep sparse and flagged rows for coverage analysis. Summary prices are for the named token only. A print requires a stable provider trade ID for deduplication. Unidentified last-trade messages are counted separately. A last price embedded in a book snapshot is never counted as a new trade. No Polymarket trade prints were observed in the first three captures.
