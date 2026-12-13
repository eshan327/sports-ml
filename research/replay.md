# Do competing prices lead DraftKings?

**The apparent price advantage mostly disappeared by the later reference mark.** Five signals averaged +1.96% against contemporaneous competitors and −0.10% at a mark five minutes before scheduled start. A signal here means a difference in posted prices after removing an estimated margin. It measures neither a customer's attainable price nor true probability.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

## H01 · Historical change stream

Source credit goes to SmartStake (2026), [MLB Mainline Odds](https://huggingface.co/datasets/SmartStake/mlb-mainlines/tree/2f2bbc6e315e93a32bf417fc2e53be7bc84e14d8), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include filtering to conventional books and full-game moneylines, reconstructing two-sided price states, removing margin and matching to [Retrosheet](baseball.md). See the [input manifest](price-inputs.json), [design](protocol-v1.md) and [results](runs/replay.json).

All 37 files from June 30 to August 7, 2026 passed the publisher's LFS digests. There were 149,734,016 rows and 565 game IDs. No row had a missing timestamp or a timestamp at or after its listed start. Records in the same game could disagree on the start. A retrospective integrity screen removed 100 such IDs, two with unsupported team names and 73 more with duplicated Eastern date and ordered teams. This conditions the study on later metadata quality. A live system would discover some changes only after deciding.

Of 390 remaining games, 382 had an unambiguous ordinary outcome. Seven unmatched or doubleheader games and one nonstandard finish remain in price diagnostics with unresolved grades. Across 1,950 intended observations, the target pair was open 1,325 times, stale 587 times, deleted three times and absent 35 times. At least one complete comparison existed for 277 games.

For each side use the latest record through the cutoff, including deletions and inferred suspensions. Treat unresolved simultaneous changes as unavailable. For each active pair divide reciprocal prices by their sum. Take the median across at least three eligible references excluding DraftKings. A valid entry at side probability p and raw decimal d requires p × d − 1 ≥ 0.01. One unit is at risk. At the delay, a worse or missing price cancels the simulation. No improvement is credited. Actual venue rules, acceptance and personal limits are unknown. Zero of 14,449 target rows supplied a size.

### Repricing

On 209 games across 31 dates with a valid later target, moving halfway from DraftKings to the reference lowered mean squared error from 0.00009247 to 0.00008620. The paired change was −0.00000627 with a 95% date bootstrap interval of −0.00001932 to +0.00000364. With a 30-minute freshness cap, only 84 observations remained and the change became +0.00000147. Both the gap and future movement contain the initial target price. A noisy initial price can therefore create a positive slope. Do not read the slope as causal price leadership.

### Simulated economics

| Pair freshness and method | Eligible games | Signals | Survived 60 s | Net units | Mean later reference value |
|---|---:|---:|---:|---:|---:|
| 120 min, proportional | 277 | 5 | 5 | −2.77 | −0.10% |
| 30 min, proportional | 133 | 3 | 3 | −3.00 | Missing for all three |
| 120 min, power | 277 | 5 | 5 | −0.99 | +0.76% |

All five primary signals were away underdogs on three dates. One won. Three occurred on August 4. Subtracting 1% turnover cost leaves −2.82 units. Each of these target prices was carried forward at 60 seconds. At 300 seconds only one had a new selected-side tick. Requiring positive reconfirmation within one minute leaves zero. The most flattering sensitivity, power with a five-minute delay, drops two cases and reports +1.01 units from three carried prices. Its small sample and dependence on filtering preclude promotion.

Intervals use 4,000 game-date bootstrap draws and condition on observed coverage. During reporting we suppressed intervals with fewer than ten dates because all-loss samples produced degenerate bounds. This is a reporting choice, with no change to selection. No multiple-search adjustment or independent validation has been performed.

| SmartStake ID | UTC decision in 2026 | Away at home | Away price | Final away–home |
|---|---|---|---:|---:|
| m~349225f7 | Jul 1 17:05 | DET at NYA | 2.23 | 6–2 |
| m~60e8afb6 | Aug 4 20:40 | WAS at PHI | 3.66 | 0–5 |
| m~112751bc | Aug 4 21:05 | ANA at BAL | 2.40 | 1–3 |
| m~784a07aa | Aug 4 21:10 | CHA at BOS | 2.37 | 2–14 |
| m~645260f4 | Aug 6 20:05 | WAS at PHI | 3.88 | 3–7 |

For Washington on August 4 the last record before decision was a repeat of 3.66 at 20:33:03.363 UTC. At 20:41 it was still carried. A new 3.81 price arrived at 20:41:13.023, after the one-minute check. Inspect the raw changes and the reconstructed decision locally.

```sh
.venv/bin/python -c "import duckdb; duckdb.sql(\"SELECT ts, side, odds, is_deleted, is_suspended FROM 'data/raw/2026-08-04.parquet' WHERE game_id='m~60e8afb6' AND book='draftkings' AND market='moneyline' ORDER BY ts\").show()"
grep 'm~60e8afb6' data/replay/primary.jsonl | .venv/bin/python -m json.tool
```

## H04 · Could the same idea survive the free feed?

[The provider's bookmaker list](https://the-odds-api.com/sports-odds-data/bookmaker-apis.html) marks Caesars and Fanatics as paid. The [second study](protocol-v2.md) therefore uses BetRivers, BetMGM and FanDuel together. This changes both the sample and the estimator. It reuses H01 dates and cannot independently replicate H01.

Of 103 qualifying games starting 19:00–20:00 Eastern, 71 had the target at 18:00 and 38 had a complete panel. Of those, 37 had target pairs at 18:05. One discrepancy met the threshold and survived the delayed check. On 34 comparable games across 16 dates the halfway forecast was worse than no change at 18:50 by 0.00001150 in mean squared error. [Historical coverage output](runs/coverage.json) reflects SmartStake update times. Prospective coverage could differ substantially.

Use `.venv/bin/python -m sportsml.coverage mlb` or `nba` after [scheduled collection](capture.md). Only the first scheduled receipt with at least one parsed pair for an event is represented at 18:00. Events missing entirely from that slot are outside this denominator. Compare the capture status for absent slots. No live data existed at the time of this study.
