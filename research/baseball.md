# MLB team strength benchmark

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

On December 13, 2026 we downloaded 39,772 [Retrosheet regular-season game logs](https://www.retrosheet.org/gamelogs/index.html) for 2010–26. The [field guide](https://www.retrosheet.org/gamelogs/glfields.txt) defines scores, doubleheaders and completion dates. Retrosheet's [use notice](https://www.retrosheet.org/notice.txt) permits reuse with the credit above and cautions that records can change. The index labels the 2020–25 archive through 2026, but its six members stop in 2025. The 2026 individual archive supplied the remaining 2,429 games.

## Result

**Simple team strength improves on a fixed home forecast.** Across 25,192 decisive games in 2016–26, Elo had log loss 0.67872 versus 0.69108 for a constant home probability of 0.535. Brier scores were 0.24289 and 0.24897 respectively. These are historical forecast errors. Market comparisons must use the exact subset with eligible prices. No profitability follows from beating a home-only baseline.

The paired mean log-loss difference was −0.01235 per game with an approximate standard error of 0.00095 across 285 ISO weeks. For each week, sum the game differences after subtracting the overall mean. Square these sums, add them, multiply by weeks/(weeks−1), then take the square root and divide by the number of games. This allows arbitrary within-week correlation. Cross-week team dependence and hindsight in researching a familiar sport remain sources of uncertainty.

| Season | Decisive | Home rate | Elo log loss | Constant log loss | Elo Brier |
|---|---:|---:|---:|---:|---:|
| 2016 | 2427 | 0.5303 | 0.68619 | 0.69136 | 0.24651 |
| 2017 | 2430 | 0.5399 | 0.68314 | 0.69001 | 0.24505 |
| 2018 | 2431 | 0.5278 | 0.67459 | 0.69171 | 0.24086 |
| 2019 | 2429 | 0.5294 | 0.66845 | 0.69148 | 0.23790 |
| 2020 | 898 | 0.5568 | 0.68036 | 0.68764 | 0.24366 |
| 2021 | 2429 | 0.5389 | 0.67384 | 0.69015 | 0.24053 |
| 2022 | 2430 | 0.5333 | 0.67397 | 0.69093 | 0.24051 |
| 2023 | 2430 | 0.5210 | 0.68084 | 0.69266 | 0.24393 |
| 2024 | 2429 | 0.5216 | 0.68096 | 0.69257 | 0.24400 |
| 2025 | 2430 | 0.5428 | 0.68033 | 0.68960 | 0.24373 |
| 2026 | 2429 | 0.5286 | 0.68433 | 0.69159 | 0.24563 |

## Reproduction

Run from the project root with Python 3.11 or newer. The first command downloads only missing archives. The second rebuilds solely from the local cache. A cold download into a second directory reproduced the three archive hashes and the complete forecast hash on the run date.

```sh
python3 -m sportsml.baseball
python3 -m sportsml.baseball --offline
python3 -m unittest discover -s tests -p 'test_baseball.py'
shasum -a 256 data/baseball/forecasts.csv
```

Compare the hash with [the original report](runs/baseball.json), which includes all years, raw URLs, member counts, SHA-256 hashes and model settings. Data under `data/baseball/` stays local. To test upstream corrections, use `--root data/baseball/revision-YYYY-MM-DD` and compare its `benchmark.json` with the saved version. Retain the original ZIPs. For a future season, verify the season's final log, add its filename and year range to `FILES` in [baseball.py](../sportsml/baseball.py), and preserve the previous run before reviewing any differences. Season extension should leave older probabilities unchanged on unchanged inputs.

## Replay rules

Start each franchise at zero in 2010 and use the first six seasons for warm-up. Multiply the home prior odds by `10 ** ((home_rating - away_rating) / 400)` and convert the result to probability. The home team gains `5.5 * (home_win - p_home)` rating points and the visitor loses the same amount. Carry 55% of each rating into the next season. The parameters were chosen once for a modest update and winter shrinkage. No hyperparameter search was performed. OAK/ATH and FLO/MIA share rating histories. Designated home is used even at neutral parks. This simple benchmark has no starters, roster changes, park indicators, pitch data or prices.

Forecasts for date D use only games completed through D−2. This buffers late finishes and avoids same-day order assumptions. Retrosheet's final records include corrections and lack publication timestamps, so this is a historical approximation. Do not attach the probability to an earlier quote if its cutoff would precede eligible results. Of the 39,772 logs, 46 report later completion. Ties and forfeits receive forecasts but do not update ratings or enter scoring. The sole excluded game was the 1–1 CHN at PIT tie on September 29, 2016.

## Audit examples

The CSV uses ISO start dates, original team abbreviations, and Retrosheet game IDs. Game numbers are text. A date and team pair can match twice. Require independent identification of game order or quarantine both. Home and away scores, completion date, outs and forfeit flags are retrospective labels. Assess contract eligibility separately, particularly on shortened and suspended games.

```csv
date,home,away,game_number,home_score,away_score,p_home,p_baseline,completed,outs,forfeit,game_id
2026-06-16,ATL,SFN,0,2,7,0.6331647311888974,0.535,2026-06-17,54,,ATL202606160
2026-07-07,SLN,MIL,1,3,4,0.46124423998569286,0.535,2026-07-07,54,,SLN202607071
2026-07-07,SLN,MIL,2,2,10,0.46124423998569286,0.535,2026-07-07,54,,SLN202607072
```

The Atlanta result first informs forecasts on June 19. The two St. Louis games deliberately have identical pre-day probabilities. A future challenger could use documented pregame starter announcements to separate them. A starter listed only in a completed game log cannot establish what a bettor knew.
