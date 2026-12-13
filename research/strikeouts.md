# H12 · Does changing start length improve strikeout forecasts?

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

**Retire this correction.** On 163 verified May–June 2026 pitcher-games, the raw DraftKings forecast had the lowest aggregate error. Adding recent outing length worsened log loss against the simpler historical correction by 0.00359, with a paired 95% interval from −0.00127 to +0.00894. Even the intermediate forecast was weak. Predicting batters faced from the last three starts instead of ten increased mean squared error by 1.38 batters squared across 177 starts (−0.48 to +3.38).

[Protocol v11](protocol-v11.md) was written after inspecting coverage but before comparing outcomes. [Full results](runs/strikeouts.json) preserve coefficients, hashes, attrition, intervals and monthly checks. Inputs include SmartStake's [MLB Player Prop Odds and Results](https://huggingface.co/datasets/SmartStake/mlb-player-props/tree/7cedfd3fe29f2de4f675039410a48160739323fc) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [Retrosheet player records](https://www.retrosheet.org/downloads/csvdownloads.html), [game logs](https://www.retrosheet.org/gamelogs/index.html) and the [Archangel0x01 schedule](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4). These are derived historical summaries of matched prices, workloads and independent grades.

## Forecasts

Fit on 150 verified March–April observations and freeze for May–June. The history model corrects the market logit for an intercept and average strikeouts across the last ten starts minus today's line. The length model adds the difference in batters faced between the last three and preceding seven starts, scaled by strikeouts per batter across all ten. Both corrections use fixed shrinkage. The fitted length coefficient was negative (−0.128). This small historical sample cannot establish that longer outings cause a decline.

| Forecast | Log loss | Brier | Mean over probability |
|---|---:|---:|---:|
| Market, proportional margin removal | 0.67715 | 0.24205 | 49.68% |
| History correction | 0.68020 | 0.24356 | 47.79% |
| History plus length | 0.68379 | 0.24531 | 47.13% |

The over won 51.53% of verified test cases across 98 pitchers, 121 games and 36 dates. Length minus history log loss was +0.00419 in May (109 cases) and +0.00238 in June (54). Limiting the initial over/under timestamp gap to two minutes left 128 verified cases and a +0.00307 difference. Intervals use 2,000 paired resamples of Eastern game dates. They condition on the fitted models and do not account for residual dependence across a pitcher's starts or multiple research attempts.

## Historical price check

Choose the side with greater forecast net return only if it reaches 1%. Each initial attempt uses one unit. At T−45 require a new two-sided observation since T−60 and the selected side still priced at least as high. Credit the original payout even on improvement. The repeated observation may be stale. These are synthetic contracts with no evidence of acceptance, size or location-specific rules.

| Correction | Initial signals | Graded | Initial net | Refreshed pairs | Survived | Graded after delay | Delayed net |
|---|---:|---:|---:|---:|---:|---:|---:|
| History | 32 | 29 | −4.72 | 14 | 13 | 13 | −2.90 |
| Length | 60 | 56 | −13.25 | 29 | 23 | 22 | −2.74 |

Length-model ROI was −23.67% initially (−46.34% to −4.45%) and −12.44% after delay (−49.64% to +20.91%). The latter spans only nine dates. Charging 1% on known turnover reduces length-model returns to −13.81 and −2.96 units respectively. Unresolved grades are excluded from cash totals. No actual money changed hands.

## Selection and audit

* The 1,009 SmartStake game IDs contained 2,071 normalized player-games. We excluded 851 for changing or missing listed starts, 39 by date or time, 15 for unresolved names, 217 for prior starting history, 18 for prior club conflicts and 29 for ambiguous fixtures, schedule conflicts or mapping collisions.
* Exact normalized names map through the full-season directory without using role totals. Require at least two starts in the last three pitching appearances and ten in the previous 365 days. Use the most recent prior club and reconcile a unique schedule with Retrosheet. This uses historical fixture records and future metadata stability. Real-time reproducibility of those filters is unknown.
* Of 902 matching candidates, 574 lacked a valid paired threshold. Freeze the latest sides in the hour ending T−60, require completed minute bins no more than ten minutes apart, then choose the pair closest to even fair probability. The archive lacks a main-line indicator. We verified 313 of 328 pairs against independent strikeout totals. Fourteen had missing provider grades and one game was nonstandard. Zero nonstarter voids, pushes or contradictory grades were observed. Every observed DraftKings threshold was a half-integer. The synthetic convention voids a nonstarter and refunds equality.
* On May 31, Michael Wacha's over/under 4.5 pair was 1.64935/2.21, recorded at 17:33 UTC for a listed 18:35 start. The length model estimated 54.12% over versus a 57.26% fair market mark. The under survived a 17:49 refresh and lost when he struck out five. Find this record under game ID `m~07e066d4`.

Run after the props, schedule, pitching and game-log caches exist. The second local run matched the saved report byte for byte.

```sh
.venv/bin/python -m sportsml.strikeouts
cmp data/strikeouts/report.json research/runs/strikeouts.json
grep 'm~07e066d4' data/strikeouts/events.jsonl
```
