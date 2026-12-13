# MLB market research

Can a free local system find a repeatable advantage at prices someone could actually obtain? **No tested strategy has cleared that bar.** Start with the [research log](research/README.md) for the evidence, decisions, source archive and next studies.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

## Reproduce the work

Run from the repository root. The first command installs the locked environment. The second rebuilds the historical studies. It downloads missing public inputs, verifies the price files, checks the Retrosheet benchmark and compares each study with the frozen summaries. Allow about 2 GB for local data plus the environment. The tested setup uses Python 3.13, DuckDB, curl, system time zone data and Rscript with base R for the H10 import.

```sh
uv sync --locked --python 3.13
.venv/bin/python -m sportsml
```

On this machine the inputs and environment are already present. These commands require no network or credentials.

```sh
.venv/bin/python -m sportsml --offline
.venv/bin/python -m sportsml --verify-only
.venv/bin/python -m sportsml.capture status
```

The full run rebuilds derived files under `data/` and appends a verification record only on success. The quick comparison checks existing summary JSON only. For new vintages keep the original inputs and reports separate. The historical pipeline never requests live odds or submits wagers.

Experiment checks stay local and run separately. The optional `.venv/bin/python -m research.check_cases` audits the 28 fabricated cases from the supplied brief.

## What the studies found

| Study | Result |
|---|---|
| [Team strength](research/baseball.md) | Elo beat a constant home probability over 25,192 games. |
| [Forecasting against the market](research/history.md) | Raw consensus beat the Elo and price movement model on 6,083 held-out games by a small margin. |
| [Fading large moves](research/history.md) | 499 hypothetical positions at published closes lost 18.48 units. The weekly bootstrap interval for return spanned −15.06% to +6.66%. |
| [Price replay and free-feed coverage](research/replay.md) | Only five historical signals on three dates. None had a new selected-side record after one minute. |
| [Bullpen workload](research/workload.md) | Weak evidence of extra late runs. No improvement against raw prices. |
| [Reliever availability](research/deployment.md) | Outing length improved deployment forecasts in all three evaluation seasons. [Late scoring](research/depletion.md) showed no clear benefit. |
| [Lineup announcements](research/lineups.md) | Revisions clustered around posts. The [prop follow-up](research/props.md) found only 19 fresh paired prices and very few usable repeats. |
| [Delayed reversal](research/reversal.md) | A small positive paper return across 19 games had negative later price value. |
| [Run-line pricing](research/runline.md) | Joint pricing across moneylines, spreads and totals lost 8.55 simulated units in 124 closing-price cases. |

## Prospective observations

The [MLB-only collector](research/capture.md) is configured on this Mac. It checks The Odds API at 6:00, 6:05 and 6:50 PM Eastern while logged in and awake. When the MLB feed is active, it requests moneylines, run lines and totals together. The provider reported the offseason during setup. No in-season MLB receipt has been verified yet. Run `.venv/bin/python -m sportsml.coverage mlb` to inspect eligible scheduled observations.

## Sources

* [Retrosheet game logs and notice](https://www.retrosheet.org/notice.txt) supply game results, team statistics and inning scores.
* SmartStake (2026), [MLB Mainline Odds](https://huggingface.co/datasets/SmartStake/mlb-mainlines), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We filtered, paired, repriced, joined and summarized historical changes.
* Archangel0x01, [MLB Sportsbook Odds and Results v4](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4), listed as MIT by the publisher. We used consensus history and distinct named-book opening and closing fields. The archive does not establish individual trading availability.
* SmartStake (2026), [MLB Lineup Reactions](https://huggingface.co/datasets/SmartStake/mlb-lineup-reactions) and [MLB Player Prop Odds and Results](https://huggingface.co/datasets/SmartStake/mlb-player-props), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We matched posts and paired prices, calculated price revisions and checked grades against Retrosheet.
* [Pinnacle 2016](https://github.com/marcoblume/pinnacle.data) supplied the separate historical clock audit in H10.

See the [source manifest](research/price-inputs.json) and [synthetic settlement conventions](research/contracts.md). The project license applies to the code. Third-party datasets and the supplied research retain their own terms.
