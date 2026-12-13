# A01 · Can a model learn how much to trust team ratings?

**Keep the market forecast.** Giving newer observations more influence increased average log loss by 0.000017 on the same 6,083 games used for [H02](history.md). The 95% interval runs from −0.000069 to +0.000112. The small advantage of keeping a fixed weight is also consistent with noise. The prior H02 results influenced the [design](protocol-v13.md), so this is another look at an exposed sample.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

## Results through August 17, 2023

| Rule | Log loss | Difference from market | Paired weekly 95% interval | Brier |
|---|---:|---:|---:|---:|
| Consensus at −60 min | 0.671257 | — | — | 0.239219 |
| Keep the 2018–20 weight | 0.671236 | −0.000022 | −0.000052 to +0.000010 | 0.239210 |
| Refit monthly with all prior games | 0.671241 | −0.000016 | −0.000135 to +0.000111 | 0.239214 |
| Refit monthly with recency weights | 0.671274 | +0.000017 | −0.000069 to +0.000112 | 0.239229 |

Use the [Retrosheet Elo](baseball.md) and [consensus](history.md) log odds for each game. Estimate one Elo share between zero and one, keeping the rest on the price. Penalize squared share by 50. Refits use results through two dates before each month's first day. For the recency fit, every 2,430 subsequent eligible games halve the influence of an older game. Games on one date receive identical weight. The last fit included 10,875 games with the same weight concentration as 6,408 equally weighted games. This calculation does not account for team or date dependence. Intervals use 2,000 resamples of 75 whole ISO weeks of paired errors with the realized forecasts held fixed.

The fixed Elo share was 1.03%. The recency rule used 0–5.31%. It reduced loss in 2021, then increased it in both 2022 and 2023. On 2,722 quotes older than an hour the recency forecast averaged 53.80% home probability, the market 53.79%, and the home team won 54.26%. For 2,347 games with a favorite at least 60%, the respective rates were 57.23%, 57.26% and 58.16%. The model barely changed the probabilities and missed the advance threshold of a 0.0002 pooled improvement with a negative upper interval endpoint and gains each year. No new weight search on this slice.

Rebuild with `.venv/bin/python -m sportsml.adaptation` after H02. [Frozen output](runs/adaptation.json) records the fits, splits and checksums. The command verifies every game ID, market probability and label against H02. Per-game probabilities are in `data/adaptation/forecasts.csv`. A local timing check reversed every label from May 2022 onward. Earlier forecasts and the entire May batch were unchanged. Consensus supplies a forecast benchmark only. There is no known book payout or accepted size.
