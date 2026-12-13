# H06 · Forecasting which relievers appear

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

**Recent outing length helped predict deployment in all three test seasons.** A model that knew how many batters each candidate faced improved on one that already knew which days he pitched. Log loss fell from 0.546846 to 0.540571. The paired change was −0.006275 with a 95% interval of −0.006892 to −0.005643. The improvement in ranking was smaller, about 0.69 percentage points within the same bullpen.

This supports testing how the expected mix of relievers changes. It gives no direct evidence about runs allowed or sportsbook pricing. The model often overestimates a third consecutive day of work, a consequential error if used to assess depleted bullpens.

## Design and evidence

[Protocol v4](protocol-v4.md) records the design before model fitting on December 13, 2026. [Results](runs/deployment.json) include all coefficients, annual metrics, coverage counts and input hashes. We used [Retrosheet pitching records](https://www.retrosheet.org/downloads/csvdownloads.html) with [game logs](https://www.retrosheet.org/gamelogs/index.html). The pinned archive actually contains 2026. The [reuse notice](https://www.retrosheet.org/notice.txt) allows use with attribution and warns that corrections may follow.

The target is a relief appearance by a given pitcher for a given team today. Only pitchers seen in relief at least three times with no starts for the club in the prior 28 calendar days, and last seen pitching for that club, enter the forecast pool. Today's lineup, roster and usage cannot select candidates. Relievers who start, sit out, move teams without another recorded outing, or go on the injured list can remain in that pool and receive a zero outcome. Yesterday's final records are assumed available. Historic archives lack receipt times and in-season revisions.

We estimated four logistic regressions on 172,452 candidate observations from 2018–23. All coefficients stayed fixed through 2024–26. Features continued updating daily. Prior studies have seen these seasons for other targets.

* **Constant** uses the training deployment rate of 31.45%.
* **Role** controls for home assignment, team games over 28 days and yesterday, club relief use over two days, the pitcher's outings, mean batters faced, fraction of outings finishing a game, strikeouts minus walks per batter faced, and seven days of inactivity.
* **Usage** adds separate indicators for yesterday and two days ago, a consecutive-day indicator and the number of outings three and four days ago.
* **Length** adds batters faced above or below four per outing yesterday, two days ago and three to four days ago combined. Four is a centering constant. Each day's measures include both games of prior doubleheaders. Batters faced is a workload proxy. It also reflects performance and role.

| Forecast | Log loss | Brier | Within-team ranking | Mean forecast |
|---|---:|---:|---:|---:|
| Constant | 0.625349 | 0.216873 | 50.00% | 31.45% |
| Role | 0.582924 | 0.201781 | 62.30% | 31.57% |
| Usage | 0.546846 | 0.187054 | 72.45% | 31.35% |
| Length | 0.540571 | 0.185337 | 73.14% | 31.31% |

Actual usage was 31.80%. Ranking is the fraction of pairs in which a used candidate scores higher than an unused teammate. Ties count half. Each of 11,474 informative team-games gets equal weight. Log loss and Brier weight each candidate equally. The paired Brier difference for length minus usage was −0.001717, with a 95% interval from −0.001956 to −0.001473. The intervals use 2,000 paired resamples of 71 ISO weeks. They preserve both teams and all candidates together, conditional on the fitted models. Repeated pitchers and team strategy may create dependencies spanning weeks.

| Test year | Candidates | Usage log loss | Length log loss | Actual appearances covered |
|---|---:|---:|---:|---:|
| 2024 | 33,742 | 0.554694 | 0.548167 | 10,848 / 13,069 |
| 2025 | 33,882 | 0.547185 | 0.540365 | 10,818 / 13,382 |
| 2026 | 32,276 | 0.538286 | 0.532847 | 10,098 / 13,165 |

## Limits on using the probabilities

| Prior two days | Candidates | Observed | Length forecast |
|---|---:|---:|---:|
| Neither | 47,445 | 34.18% | 33.46% |
| Two days ago only | 23,748 | 40.58% | 39.22% |
| Yesterday only | 23,658 | 24.03% | 24.08% |
| Both | 5,049 | 4.52% | 7.67% |

The group without an appearance in two days can include unavailable players. The gap between this group and those pitching two days ago illustrates selection. These rates do not measure the effect of mandated rest. Even within the lowest forecast band, below 10%, the model predicted 6.17% versus 4.11% observed.

Out of 14,576 holdout team-games, 1,722 fell in season warm-up, 320 were nonstandard on the day, 16 had uncertain timing and 433 had ambiguous recent history. The remaining 12,085 team-games across 6,233 games yielded 99,900 candidate opportunities for 863 pitchers on 481 dates. The candidate pool covered 31,764 of 39,616 actual relief appearances (80.18%). Coverage deteriorated in 2026. A later game model must allow for the unresolved group, especially newly promoted pitchers. The probabilities are marginal forecasts, with no joint constraints on innings or sequencing.

The game logs and player file come from the same provider. We compared team counts, unique pitcher IDs, starter flags and dates. The four mismatched training team-games in 2018 are consistent with the October 1 tiebreakers classified as playoffs by the pitching file. We discard uncertain days and quarantine affected teams for 28 days following either endpoint of a suspended game. We retain only decisive, same-day singles with at least 51 outs when home wins or 54 when away wins. These are retrospective evaluation filters. A pregame operator cannot know exclusions caused by later interruptions.

## Reproduction and audit

Start with the project's virtual environment and cached baseball game logs. The first invocation fetches the pinned 21 MB pitching archive if absent. A second offline run reproduced the saved report byte for byte.

```sh
.venv/bin/python -m sportsml.baseball
.venv/bin/python -m sportsml.deployment
.venv/bin/python -m sportsml.deployment --offline
cmp data/deployment/summary.json research/runs/deployment.json
grep 'ARI202404170,ARI,castm002' data/deployment/predictions.csv
```

For Arizona on April 17, 2024, candidate `castm002` pitched on both previous days, facing eight and four batters respectively. Usage forecast 8.63%, length forecast 2.60%, actual no appearance. `data/deployment/features.csv` includes both training and evaluation rows and the label `y`. Only the explicit predictor lists in [deployment.py](../sportsml/deployment.py) enter fitting. The holdout file contains each row's predictions for all four models.
