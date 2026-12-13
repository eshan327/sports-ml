# H15 · Does consensus deteriorate before weekend day games?

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

**Decision on December 13, 2026 — keep the existing forecast benchmark.** TeamRankings consensus became slightly less accurate on average in the final 85 minutes studied. Weekend daytime games were difficult to distinguish from the rest. Both estimates reversed direction when we limited the age of the underlying records.

[Simon (2024)](https://pubsonline.informs.org/doi/10.1287/mnsc.2022.00456) reported deterioration in weekend daytime MLB forecasts between 90 minutes before start and game time. Our [chapter 11 follow-up](protocol-v16.md) uses a consensus feed, a five-minute pregame buffer and a different sample. We define weekend daytime as a Saturday or Sunday start from noon inclusive to 5 PM exclusive, Eastern time. All other retained games form the control. The [H02 and H03 study](history.md) and [H10](reversal.md) motivated this comparison. These historical games and seasons overlap earlier work.

## Forecast comparison

On the same games, compare squared error of the no-vig home probability at 90 and 5 minutes before scheduled start. Lower is better. Positive differences mean the later forecast performed worse. Whole ISO weeks are resampled jointly across groups 2,000 times. The intervals are descriptive and do not adjust for earlier hypothesis searches.

| Starts | Games | Brier T−90 | Brier T−5 | Change | 95% interval |
|---|---:|---:|---:|---:|---:|
| Weekend daytime | 2,394 | 0.237569 | 0.237628 | +0.000060 | −0.000252 to +0.000391 |
| All other | 8,931 | 0.238408 | 0.238436 | +0.000027 | −0.000121 to +0.000174 |
| Weekend change minus control change | | | | +0.000032 | −0.000313 to +0.000410 |

Log loss changed by +0.000133 on weekend days and +0.000053 on other starts. Weekend Brier loss rose in 2018, 2019, 2022 and the covered part of 2023, and fell in 2020 and 2021. The [frozen report](runs/weekends.json) includes each season and both metrics.

## What the clock reveals

A T−5 forecast can simply be an old price carried forward. Age is time from the last provider record to the cutoff. It cannot establish when the quote was last available to a customer.

| Starts | Median age T−90 / T−5 | Newer record | Unchanged probability | Moved toward / away from winner |
|---|---:|---:|---:|---:|
| Weekend daytime | 113 / 67 min | 1,289 | 1,163 | 629 / 602 |
| All other | 43 / 47 min | 6,090 | 3,190 | 2,954 / 2,787 |

Newer timestamps can have the same probability. The primary score retains unchanged games. Counting directions alone also omits move size. Among weekend changes, the mean absolute move was 0.78 percentage points.

Requiring **both records at most 120 minutes old** retained 964 weekend games and 6,141 controls. Brier changes were −0.000058 and −0.000049, respectively. The difference was −0.000009 (95% interval −0.000779 to +0.000706). The filter changes the game mix, so the reversal cannot be attributed to age alone. No forecast or price-timing rule advances. A stronger check would require a separate period with dense named-book observations, schedule revisions and reliable receipt times.

## Reproduce and inspect

The source is [Archangel0x01's archive v4](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4), matched to [Retrosheet game logs](https://www.retrosheet.org/gamelogs/index.html) with the H02 checks for identities, scores and completion. Of 13,052 regular-season source rows in 2018–23, 649 failed game checks, 969 lacked history, 75 lacked a T−90 record and 34 had conflicting latest pairs at one cutoff. The last scored date is August 17, 2023. There are no customer receipts, named payouts or simulated trades here.

After preparing the H02 archives and baseball benchmark, run offline from the project root.

```sh
.venv/bin/python -m sportsml.weekends
cmp data/weekends/weekends.json research/runs/weekends.json
grep '^25,' data/weekends/games.csv
```

Source game 25 started at a listed 1:10 PM Eastern on March 31, 2018. The two records were 57 and 2 minutes old. Home probability fell from 53.93% to 53.51% and the home team won. The later forecast added 0.003892 of squared error for that game.
