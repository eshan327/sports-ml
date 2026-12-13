# H10 · Does the Pinnacle moneyline reverse after a 15-minute delay?

**No reliable reversal emerged.** In 2026 the side that lost ground during the signal window continued to lose 0.056 percentage points on average after the delay. Its later fair price implied negative value at entry. The positive simulated return over 19 graded games is too uncertain to support a strategy. The 2016 archive failed a timing check, leaving no independent replication.

See the [fixed design](protocol-v9.md), [code](../sportsml/reversal.py) and [machine-readable run](runs/reversal.json). This is a retrospective exploratory study dated December 13, 2026. Some games also appear in H01 and H04.

## Coverage and timing

For each game, take a paired Pinnacle quote two hours before scheduled start and another one hour before. A move of at least one percentage point in the proportional no-vig home probability triggers one intention. The fade takes the side that lost probability. Following takes the other side. At 45 minutes before start, use the latest pair if both sides have refreshed since the intention. Count adverse price changes. Compare against a final mark five minutes before scheduled start.

- **2016.** The [Pinnacle release](https://github.com/marcoblume/pinnacle.data/tree/ae883e4cdc5eac7418b2b3c86d383205b1cdbe2c) contains 241,039 rows on 2,462 games. Excluding 35 games outside the regular season, 28 doubleheader games and one unsupported identity leaves 1,171 first-period and 1,227 second-period games. Neither period had a single game with both decision quotes usable under the 90-minute maximum age. After observing this failure we measured the last prestart record. Its median lead was **421.08 minutes**. For 2,095 games it came 410–430 minutes before start. Only two had any record in the last 150 minutes. The [field dictionary](https://github.com/marcoblume/pinnacle.data/blob/ae883e4cdc5eac7418b2b3c86d383205b1cdbe2c/man/MLB2016.Rd) labels both timestamps UTC. We cannot distinguish a clock issue from collection policy, so we applied no shift. Keep this archive out of near-start studies pending independent reconciliation.
- **2026.** The [H01 integrity screen](replay.md) retained 390 of 565 game IDs. Of those, 89 lacked a usable decision pair at one or both marks. Another 279 moved less than the threshold. Of 22 intentions (14 away, eight home), two were deleted by arrival. Twenty had refreshed pairs. Eighteen had a usable later mark. Separately, 19 had an ordinary finish for grading. Missing later marks never affected entry or grading.

## Direction and price

Among the 18 marked entries across 12 game dates, six reversed, three held steady and nine continued. Positive changes would favor fading. Intervals below are descriptive 95% bootstrap intervals from 4,000 resamples of entire Eastern game dates.

| Measurement | Mean | Interval |
|---|---:|---:|
| Fade side's probability change, −45 to −5 minutes | −0.056 pp | −0.278 to +0.127 pp |
| Same games, reusing the signal endpoint at −60 minutes | −0.030 pp | −0.295 to +0.169 pp |
| Entry decimal payout × later no-vig probability − 1 | −2.18% | −2.71% to −1.76% |

A price move measured from the decision quote can appear to reverse because the two changes share that quote. The primary window leaves a 15-minute gap and requires a refreshed pair. Repeated prices can still reflect common feed behavior. The last measurement uses the same bookmaker, so a negative value can reflect ordinary margin and does not prove the closing estimate is true.

For example, on July 17 in Detroit at the Angels (SmartStake ID `m~009bf4b8`), the home probability fell from 49.53% to 47.80%. The delayed home payout was 2.02, down from 2.05 at the decision. Home fair probability recovered to 48.48% by entry and slipped to 48.36% by the last mark. The shared-endpoint measure shows a rebound. The separated window shows a decline.

## Historical payouts

Both policies separately risk one unit per graded game at the delayed raw price, assuming action at fixed odds through extra innings. Across 19 graded games on 13 dates, the paired ROI difference was +3.52 percentage points with an interval of −102.46 to +112.64 points.

| Policy | Net units | ROI | Interval | ROI after 1% turnover cost |
|---|---:|---:|---:|---:|
| Fade | +0.8200 | +4.32% | −53.66% to +61.84% | +3.32% |
| Follow | +0.1505 | +0.79% | −50.18% to +49.72% | −0.21% |

This simulation has no local receipt times, personal access information, verified pitcher conditions, limits or acceptance. A feed update is insufficient evidence of an obtainable price. Do not tune the threshold on these games.

## Reproduce

From the repository root use the project Python environment, DuckDB and base R with `Rscript` on PATH. The [R importer](../sportsml/pinnacle.R) exports only the identity, clock and price fields. It runs after SHA-256 verification. If the Retrosheet forecasts have not been built, first run `.venv/bin/python -m sportsml.baseball`. For the first price download omit `--offline`. Repeated runs write to `data/reversal/` and leave the frozen report intact.

```sh
.venv/bin/python -m sportsml.reversal --offline
cmp data/reversal/report.json research/runs/reversal.json
grep 'm~009bf4b8' data/reversal/games.jsonl
```

SmartStake (2026), [MLB Mainline Odds](https://huggingface.co/datasets/SmartStake/mlb-mainlines/tree/2f2bbc6e315e93a32bf417fc2e53be7bc84e14d8), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include filtering, pairing, margin removal, fixed-time reconstruction and outcome matching.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
