# H08 · Does predicted depletion translate into late runs?

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

**No clear late-run signal emerged.** [H06](deployment.md) improved forecasts of relief appearances. Here, a one-percentage-point increase in estimated home versus away depletion corresponded to just 0.003 additional runs allowed in innings 6–8. The early-inning control was larger. The [prespecified](protocol-v7.md) late-minus-early contrast has wide uncertainty and points opposite the proposed mechanism. Defer this depletion measure as a pricing input.

| Outcome | Runs per percentage point | Paired 95% interval |
|---|---:|---:|
| Innings 6–8 | +0.003 | −0.070 to +0.071 |
| Innings 1–3 | +0.043 | −0.038 to +0.123 |
| Late minus early | −0.040 | −0.157 to +0.078 |

Of the 6,233 H06 games, 5,852 had eligible pools for both teams and complete scoring windows. The signed depletion contrast had standard deviation 0.840 percentage points. The primary slope was −0.046 in 2024 (1,925 games), −0.006 in 2025 (1,941) and −0.070 in 2026 (1,986). Substituting the simpler usage model for hypothetical rest produced a smaller signal spread of 0.282 points, with a late-minus-early slope of −0.147 (−0.486 to +0.187). See [full results](runs/depletion.json).

## Construction

1. Use [Retrosheet pitching records](https://www.retrosheet.org/downloads/csvdownloads.html) to estimate each pitcher's relief strikeouts minus walks per batter faced over the prior 365 days. Add 100 batters at the 2018–23 pooled rate, 58,557 / 414,073. Omit games completed on later dates.
2. Weight candidate quality by the frozen H06 length-model probabilities and normalize by their sum. For the reference, remove only the previous two days' individual use and extra batters faced from the same model, holding all other inputs fixed. Team depletion is reference quality minus forecast quality. This measures sensitivity to the model's recent workload terms.
3. Subtract away depletion from home depletion and express the result in percentage points. From [game logs](https://www.retrosheet.org/gamelogs/index.html), subtract home batting runs from away batting runs to measure the corresponding gap in runs **allowed**. Regress each outcome on the contrast with an intercept, one observation per game, resampling all games in each ISO week together over 2,000 draws from 71 weeks.

The same-game comparison shares park and scoring conditions. Different starters, lineup strength and game states remain confounders. This reuses the H06 evaluation years, misses about one in five actual relief appearances, and weights possible appearances without modeling batters faced today. Neither rest causality nor economic returns can be inferred.

## Offline reproduction after H06

```sh
.venv/bin/python -m sportsml.depletion
cmp data/depletion/summary.json research/runs/depletion.json
head -2 data/depletion/games.csv
```

The first record, ARI202404170, has a +0.436 percentage-point contrast. Arizona conceded one fewer run early and three more late. The paired outcome is +4. A second offline run reproduced the report byte for byte.
