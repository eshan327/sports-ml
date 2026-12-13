# H16 · Kalshi against DraftKings and FanDuel

**A small observed advantage for Kalshi remains uncertain.** On 189 games spanning 31 dates, the Kalshi midpoint improved Brier loss by 0.000455 against the mean of two sportsbook forecasts. The paired difference was −0.000455 with a 95% interval of −0.001518 to +0.000662. Lower is better. Keep the sportsbook benchmark and record future exchange observations alongside it.

December 13, 2026 · [Design](protocol-v17.md) · [Code](../sportsml/crossvenue.py) · [Frozen results](runs/crossvenue.json)

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

## How the comparison works

The public Kalshi game-winner series produced 9,412 contract records with 9,390 distinct tickers across the live settled and archived endpoints. Some contracts appear in both. Home and away claims are separate tickers for the same game. Count one game once. The [API's archive boundary](https://docs.kalshi.com/getting_started/historical_data) moves. Keep the original local pages, timestamps and digests for replication.

Begin with the [catalog's](catalog.md) 191 games with usable DraftKings and FanDuel full-game moneyline pairs one hour before scheduled start. Match the home YES ticker using ordered club abbreviations and the exact scheduled Eastern date and minute. All matched uniquely. Retrieve [one-minute bid and ask bars](https://docs.kalshi.com/api-reference/historical/get-historical-market-candlesticks) ending by the cutoff. Each game had a valid two-sided bar ending at the cutoff. Eleven showed zero traded volume in that minute. A fresh bar can contain an unchanged price. The median spread was one cent, and median absolute midpoint disagreement with the sportsbook mean was 0.51 percentage points.

Independently normalize each sportsbook pair by dividing both implied probabilities by their sum. Average the two home probabilities. Score only where the Retrosheet result is available and agrees with the exchange resolution. Two games lacked an independent label. Resample whole dates together 4,000 times. This sample overlaps prior research and conditions on the intersection of three venues.

| Forecast | Brier loss |
|---|---:|
| Kalshi home YES midpoint | 0.241484 |
| Equal blend of exchange and sportsbook mean | 0.241697 |
| DraftKings and FanDuel mean | 0.241939 |
| FanDuel | 0.241909 |
| DraftKings | 0.241997 |

For example, `KXMLBGAME-26JUL172138DETLAA-LAA` matched game `m~009bf4b8`. The YES bid was 49 cents and the ask 50. The midpoint was 49.5%, versus DraftKings 48.48% and FanDuel 48.46%. A buyer could not infer access to the midpoint. Historical depth, actual costs, acceptance and receipt delays are unknown. Postponement and settlement terms differ. No simulated profit follows from the score comparison.

## Reproduce the private snapshot

```sh
.venv/bin/python -m sportsml.crossvenue
cmp data/exchange_history/report.json research/runs/crossvenue.json
```

Run after building the catalog. The main historical archive and these 191 requests are cached on this Mac. Each raw JSON file has an adjacent `.meta` file with request, digest and UTC receipt. The local audit rows are in `data/exchange_history/paired.jsonl`. A second offline run matched the report exactly. For a separate clean checkout use `.venv/bin/python -m sportsml.crossvenue --download` once after building the catalog. Later upstream pagination or corrections may yield a new digest. Keep that vintage separate. The default historical pipeline automatically checks H16 when the archive is cached and skips it with a notice otherwise.
