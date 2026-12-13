# Lessons from open sports projects

## What transferred

| Code inspected | Design choice | Application here |
|---|---|---|
| [nflverse, nflfastR win probability](https://github.com/nflverse/open-source-football/blob/master/_posts/2020-09-28-nflfastr-ep-wp-and-cp-models/nflfastr-ep-wp-and-cp-models.Rmd#L372-L395) and [spread version](https://github.com/nflverse/open-source-football/blob/master/_posts/2020-09-28-nflfastr-ep-wp-and-cp-models/nflfastr-ep-wp-and-cp-models.Rmd#L504-L524) | Hold out a season, score the same plays with and without the market, then pool. Training on all other years can use future games. | Keep the paired comparison. Fit only on earlier seasons to mimic a real forecast. |
| [FiveThirtyEight, NFL Elo](https://github.com/fivethirtyeight/nfl-elo-game/blob/master/forecast.py#L23-L51) | Regress ratings between seasons, account for neutral sites and adjust postgame changes for margin and favorite strength. | Check whether [our team benchmark](baseball.md) mainly loses through probability scaling or ranking before spending time tuning Elo. NFL update constants stay out of MLB. |
| [penaltyblog, implied odds](https://github.com/martineastwood/penaltyblog/blob/master/penaltyblog/implied/implied.py#L110-L215) | Proportional, additive and power methods allocate the same market margin differently. | Hold both American prices and their timestamp fixed. Compare the three methods with the existing [local pricing functions](../sportsml/contracts.py). |

## Design recorded before this diagnostic

This is an exploratory reuse of [H02](history.md), whose results were already known. Use its exact moneyline sample and the TeamRankings consensus available in the archive one hour before scheduled start. Keep eligibility at both original cutoffs. No new test season is claimed.

Use [Dimitriadis, Gneiting and Jordan's CORP decomposition](https://pmc.ncbi.nlm.nih.gov/articles/PMC7923594/). Fit a nondecreasing map from home forecast to home win rate, pooling ties first and merging adjacent blocks that violate monotonicity. Under squared error, the Brier score equals base-rate uncertainty minus discrimination plus miscalibration. Discrimination is the improvement from the constant sample home-win rate to the fitted curve. Miscalibration is the apparent improvement from the supplied probabilities to that same curve. Both use the evaluation outcomes and can overstate what transfers.

For a forward check, fit a fresh monotone curve to proportional consensus from 2018 through the year before each of 2021, 2022 and 2023. Interpolate linearly between adjacent block endpoints and hold the tail rates constant. Use Brier throughout, including extreme predictions of zero and one. Compare each alternative against proportional consensus by game. Resample paired differences in whole ISO weeks with H02's 2,000 deterministic draws. Intervals condition on the fitted forecasts and omit training uncertainty and multiple-testing adjustments.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

## What changed the decision

**Keep proportional consensus as the benchmark. Prioritize information that can change the ordering of games.** Even fitting the best single nondecreasing curve to Elo with all 6,083 outcomes in hand gives a Brier score of 0.240172. That still trails raw consensus at 0.239219. The market separates home wins from losses better on this sample, with discrimination of 0.011173 against Elo's 0.008561. Adjusting only the global Elo probability scale cannot close that gap here.

The apparent consensus calibration gain also disappears when tested forward. Fitting on the same outcomes lowers Brier by 0.001659 to 0.237561. Fitting on earlier seasons raises it by 0.000425 overall. Annual changes were +0.001244 in 2021, +0.000140 in 2022, and −0.000239 through August 17, 2023. The uncertainty interval allows modest gains as well as losses.

| Home forecast | Brier ↓ | Difference from proportional | Paired 95% interval |
|---|---:|---:|---:|
| Proportional | 0.239219 | 0 | — |
| Additive | 0.239237 | +0.000017 | −0.000040 to +0.000078 |
| Power | 0.239252 | +0.000032 | −0.000055 to +0.000124 |
| Prior-season isotonic | 0.239644 | +0.000425 | −0.000198 to +0.001055 |
| H02 consensus with Elo and drift | 0.239283 | +0.000063 | −0.000203 to +0.000329 |
| Elo alone | 0.241465 | +0.002245 | +0.000831 to +0.003744 |

These scores describe forecasts over 498 dates and 75 weeks. Consensus snapshots can be stale and lack named-book execution evidence. A next test should lock an observable starter change or lineup announcement time, measure whether it reorders games beyond contemporaneous consensus and score on fresh dates. Include cases where the market already moved before receipt.

## Reproduce

Run `.venv/bin/python -m sportsml.diagnostic` from the repository root with the [H02 inputs](history.md) cached. The [code](../sportsml/diagnostic.py) checks the archived input hashes and reproduces all five H02 Brier scores before writing `data/diagnostic/report.json`. Use `cmp data/diagnostic/report.json research/runs/diagnostic.json` to verify the [saved run](runs/diagnostic.json). No API calls or additional packages are needed.
