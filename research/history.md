# Historical moneyline tests · December 13, 2026

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

**Neither test supports promoting a strategy.** In H02 the raw consensus had the lowest aggregate loss. Adding team strength and drift barely moved the recalibrated forecasts' score. In H03 both sides of large moves lost money even with retrospective knowledge of the close.

The [design](protocol-v1.md) predates the price-linked results. [Full diagnostic output](runs/history.json) records annual fits, input hashes, coverage and paired intervals. The source tables are [Archangel0x01's MLB Sportsbook Odds and Results, version 4](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4) and [Retrosheet game logs](https://www.retrosheet.org/gamelogs/index.html). Use the [Elo benchmark documentation](baseball.md) for data credit, ratings, revisions and timing.

## H02 · Does team form and earlier movement improve consensus?

The test set is 6,083 games on 498 dates in 75 ISO weeks, 2021 through August 17, 2023. Every method sees the same games. Lower loss is better.

| Forecast | Log loss | Brier | Log-loss difference vs recalibrated | Paired 95% interval |
|---|---:|---:|---:|---:|
| Raw consensus at −60 min | 0.671257 | 0.239219 | −0.000254 | −0.000650 to +0.000136 |
| Recalibrated | 0.671511 | 0.239327 | 0 | — |
| Elo alone | 0.675835 | 0.241465 | +0.004325 | +0.001089 to +0.007719 |
| Recalibrated with Elo | 0.671380 | 0.239266 | −0.000131 | −0.000647 to +0.000417 |
| Recalibrated with Elo and drift | 0.671416 | 0.239283 | −0.000095 | −0.000622 to +0.000469 |

| Evaluation year | Training games | Evaluation games | Full model minus recalibrated log loss | Drift coefficient |
|---|---:|---:|---:|---:|
| 2021 | 5,010 | 2,161 | −0.000756 | +0.0068 |
| 2022 | 7,171 | 2,198 | +0.000501 | +0.1671 |
| 2023 | 9,369 | 1,724 | −0.000027 | −0.1030 |

Take the latest two-sided TeamRankings consensus record no later than each cutoff relative to scheduled start. A conflicting latest timestamp invalidates that observation. Preserve unchanged markets, including 1,842 games with the same estimated home probability at both cutoffs. Time since last update at the −180 and −60 cutoffs had medians of 49 and 51 minutes. For 543 and 426 games respectively the last price was over six hours old. Changes in coverage, staleness, missing receipt times and revised schedules limit interpretation. These quotes provide a consensus forecast benchmark with no named-book execution assumption.

For each year fit an unpenalized logistic regression by Newton iteration on eligible previous seasons beginning in 2018. Write M for the −60 minute home logit and E for the day-level Elo logit. Recalibration fits an intercept and M. The next model adds E − M. The full specification also includes M minus the −180 minute logit. Forecasts use proportional vig removal from paired American odds throughout. The sign of the fitted drift coefficient changes across years. Recalibration alone also underperformed raw prices in all three years. Keep the raw price benchmark in future comparisons.

## H03 · Fade a three-percentage-point move?

DraftKings open and close pairs were present for all 2,376 eligible games. The absolute change in home fair probability reached 0.03 in 499 games over 165 dates and 27 ISO weeks. For those games a rise selects away and a fall selects home. Each ticket risks one unit at the closing American price. Synthetic action moneyline includes extras without listed pitchers. The closing observation has no timestamp and is identified in hindsight. This is a historical diagnostic, with no evidence an order could have arrived or been accepted.

| Policy | Games | Wins | Net units | ROI | 95% interval |
|---|---:|---:|---:|---:|---:|
| Fade | 499 | 223 | −18.48 | −3.70% | −15.06% to +6.66% |
| Follow | 499 | 276 | −17.46 | −3.50% | −11.89% to +5.61% |
| Home on the same games | 499 | 262 | −31.74 | −6.36% | −13.03% to −0.18% |
| Home on every eligible game | 2,376 | 1,255 | −106.00 | −4.46% | −7.22% to −1.41% |

The paired fade-minus-follow ROI difference was −0.20 percentage points, with an interval of −21.09 to +18.31 points. A further 1% turnover cost takes the fade to −23.47 units. No limits, stake availability, rejection or personalized costs were observed. No threshold optimization was performed.

| Forecast | All log loss | All Brier | Triggered log loss | Triggered Brier |
|---|---:|---:|---:|---:|
| Open | 0.680324 | 0.243714 | 0.685276 | 0.245975 |
| Halfway between probabilities | 0.679181 | 0.243158 | 0.680057 | 0.243423 |
| Close | 0.678722 | 0.242929 | 0.677227 | 0.242014 |

On qualifying games the halfway forecast minus close had log-loss difference +0.002830 with interval −0.001387 to +0.007368. The direction favors close. The evidence is too imprecise to rule out a smaller reversal. A follow-up needs timestamped prices in an independent season. Overlapping 2026 games with H01 cannot serve as independent confirmation.

## Coverage and uncertainty

Only source regular-season rows in the study years enter the denominator. Match exact date and ordered team identities once on each side. Reject flagged doubleheaders, forfeits, ties, delayed completions, score mismatches, and games with fewer than 51 outs for a home win or 54 for an away win. No retained row had a missing score. The archive's regular rows also contain All-Star games. Reject unknown teams. Error counts are mutually exclusive in processing order.

| Year | Source rows | Ambiguous or unmatched incl. All-Star | Nonstandard | No history | Missing −180 | Conflicts | Eligible |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 2433 | 71 | 7 | 129 | 53 | 1 | 2172 |
| 2019 | 2429 | 67 | 14 | 103 | 89 | 1 | 2155 |
| 2020 | 898 | 120 | 4 | 47 | 44 | 0 | 683 |
| 2021 | 2430 | 119 | 17 | 68 | 43 | 22 | 2161 |
| 2022 | 2431 | 139 | 11 | 24 | 49 | 10 | 2198 |
| 2023 | 2431 | 71 | 9 | 598 | 25 | 4 | 1724 |
| 2026 | 2430 | 51 | 3 | — | — | 0 | 2376 |

Each interval uses 2,000 deterministic percentile bootstrap draws of entire ISO weeks, preserving all games and both methods in a sampled week. Returns and loss differences are weighted by games. Intervals condition on the fitted predictions and sample. They omit refit uncertainty, longer dependencies, provider error, selection across hypotheses and independent confirmation. H03 has only 27 weekly clusters.

## Reproduction and audit

After fetching project inputs and running the baseball benchmark, these commands are offline.

```sh
.venv/bin/python -m sportsml.history
.venv/bin/python -m unittest discover -s tests -p 'test_history.py'
cmp data/history/summary.json research/runs/history.json
grep '^5884,' data/history/h02.csv
grep '^18253,' data/history/h03.csv
grep '^19328,' data/history/excluded.csv
```

* Source 5884 had a scheduled start of 17:05 UTC. The two selected quote timestamps are 07:53 and 15:40 UTC. The home price changed from −171 to −172, with the corresponding away prices +156 and +158. The earlier price was already 372 minutes old at the first cutoff.
* Source 18253, Texas at Philadelphia, March 26, 2026. Home/away moved from −134/+111 to −175/+144. Home fair probability rose from 0.54716 to 0.60826. Fading at +144 lost one unit when Philadelphia won 5–3.
* Source 19328, San Francisco at Atlanta, June 16, 2026. The result was completed June 17, so the game is excluded.
