# H05 · Do recent relief appearances predict late runs?

**Set aside the team count as a standalone predictor.** The heavier-used bullpen's team conceded slightly more late runs. The estimate was imprecise, the difference weakened in recent seasons, and raw market probabilities scored better than the workload model.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

The [protocol](protocol-v3.md) was added after the first four studies. [Retrosheet's field guide](https://www.retrosheet.org/gamelogs/glfields.txt) identifies visiting and home pitchers used in fields 39 and 67. Subtract one starter per game. Sum across the two calendar days before the game, including prior doubleheaders. Do not count today's appearances. Treat dates of suspension and resumption as uncertain. This proxy weights a one-batter specialist the same as a long reliever. Historical records lack the time each earlier result was first available.

## Mechanism

Take ordinary games where one team used at least three more relief appearances. Subtract runs allowed by the lighter-used team from runs allowed by the heavier-used team. The same calculation in innings one through three is a negative control. Restricting late scoring to six through eight keeps both offenses at three innings each. Matchups, starters, travel, rest and opposition quality remain plausible confounders.

| Seasons | Games | Early gap | Late gap | Late minus early | 95% weekly interval for difference |
|---|---:|---:|---:|---:|---:|
| 2016–23 | 4,966 | −0.012 | +0.022 | +0.035 | −0.069 to +0.130 |
| 2024–26 | 1,914 | −0.018 | +0.007 | +0.025 | −0.129 to +0.174 |
| All | 6,880 | −0.014 | +0.018 | +0.032 | −0.051 to +0.109 |

## Price test

Fit a market logit with intercept and slope, then add a linear away-minus-home relief count. Include all eligible workload differences here. Use prior seasons only. Restrict starts to 13:00 Eastern or later to allow a buffer for the preceding day's results. For 2026 transfer the 2018–23 training fit from the TeamRankings one-hour observations to a different source and horizon, the published DraftKings close. The opening H02–03 analysis already saw these seasons. Treat these as exploratory context.

| Market | Games | Raw log loss | Recalibrated | With workload | Augmented minus raw, 95% weekly interval |
|---|---:|---:|---:|---:|---:|
| 2021–23 consensus | 5,915 | 0.671071 | 0.671350 | 0.671348 | −0.000233 to +0.000776 |
| 2026 close | 2,318 | 0.678752 | 0.678769 | 0.678871 | −0.000411 to +0.000637 |

Both fitted models produced **zero** 2026 offers over the 1% estimated return hurdle. ROI is undefined. There was no capital at risk. Inspect [model coefficients and intervals](runs/workload.json), `data/workload/contrasts.csv` and `data/workload/predictions.csv`. The first contrast, ANA201604070, has four recent home and nine visiting relief appearances. The heavier side allowed one fewer run in each block.

A different hypothesis would measure who pitched and with what workload. Validate a predicted change in deployment first. Matching yesterday's usage to the same team's current active roster requires roster vintages. Actual appearances later in today's game can only supply labels.
