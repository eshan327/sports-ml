# MLB market research

[Diamond Ledger](https://eshan327.github.io/sports-ml/) shows the historical results, cost scenarios, study register and data coverage. The public site is a snapshot. New observations stay on a [private cloud volume](research/hosting.md). The Mac has no scheduled collection jobs.

Can a free local system find a repeatable advantage at prices someone could actually obtain? **No tested strategy has cleared that bar.** Start with the [research log](research/README.md) for the evidence, decisions, source archive and next studies.

See the [chapter audit](research/brief-audit.md), [FanDuel and DraftKings catalog](research/catalog.md), [additional archive](research/archive.md) and [live data guide](research/markets.md). [Kalshi vs sportsbooks](research/crossvenue.md) covers 189 graded games. [Polymarket](research/polymarket.md) and [Kalshi](research/kalshi.md) have also returned public MLB futures and displayed depth.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

## Reproduce the work

Run from the repository root. The first command installs the locked environment. The second rebuilds 21 historical reports, downloading missing public inputs and comparing results with the frozen summaries. It also checks [H16](research/crossvenue.md) when the exchange archive is present, for 22 reports on this Mac. Allow at least 3 GB plus the environment and ongoing captures. The tested setup uses Python 3.13, DuckDB, curl, system time zone data, Rscript with base R for H10 and c-blosc for the H14 weather archive. On a new Mac with Homebrew, install the latter with `brew install c-blosc`.

```sh
uv sync --locked --python 3.13
.venv/bin/python -m sportsml
```

On this machine the inputs and environment are already present. These commands require no network or credentials.

```sh
.venv/bin/python -m sportsml --offline
.venv/bin/python -m sportsml --verify-only
.venv/bin/python -m sportsml.schedule report mlb
.venv/bin/python -m sportsml.exchanges status
```

The full run uses up to three independent report workers. Add `--jobs 1` for a lower memory footprint. It rebuilds derived files under `data/` and appends a verification record only on success. The quick comparison checks existing summary JSON only. For new vintages keep the original inputs and reports separate. The historical pipeline never requests live odds or submits wagers.

Experiment checks stay local and run separately. The optional `.venv/bin/python -m research.check_cases` audits the 28 fabricated cases from the supplied brief.

## Plate appearances, pricing and paper research

[H17](research/h17.md) learns the distribution of batter total bases from 1.54 million plate appearances. The [outcome audit](research/h17-diagnostics.md) found a likely one-day error that changed the apparent value of the model. Keep the raw price and recalibration controls. No paper result justifies deployment.

These studies run separately from the earlier reports. After the historical build, run the following from the root. Drop `--offline` only to acquire missing [pinned research sources](research/h17-inputs.json) on a fresh checkout. [P02](research/p02.md) documents intermediate files, stages, the one-time version freeze and the offline settlement audit.

```sh
.venv/bin/python -m sportsml.study run --offline
.venv/bin/python -m sportsml.study verify
.venv/bin/python -m sportsml.study status
.venv/bin/python -m sportsml.study audit
```

[H18](research/h18.md) estimates the batting order before simulating subsequent plate appearances. Its modest gain over a PA-only control did not translate into an advantage at market prices. [P03](research/p03.md) records the value of confirmed batting orders separately. These commands follow H17 and use local data only.

```sh
.venv/bin/python -m sportsml.lineup_study run
.venv/bin/python -m sportsml.lineup_study verify
.venv/bin/python -m sportsml.lineupfeed
.venv/bin/python -m sportsml.lineup_paper status
```

The [review of 21 open-source projects](research/repository-review.md) led to two optional offline studies. [H19](research/h19.md) checks whether hits at other books help forecast total bases. The availability of a paired quote accounted for the apparent gain. [D02](research/slot-audit.md) separates fifth turns in the batting order from substitutions. After building H17 and H18, run the following commands. Only the first refits models.

```sh
.venv/bin/python -m sportsml.hit_market run
.venv/bin/python -m sportsml.hit_market verify
.venv/bin/python -m sportsml.slot_audit
```

The next [opportunity model](research/h20.md) improved baseball forecasts. [Bayesian hitter skills](research/h21.md), [conditional market pricing](research/h22.md), and [delayed ensemble learning and sequential inference](research/h23.md) produced no new case for deployment. These offline checks follow H19. H20 also needs the D02 inputs.

```sh
.venv/bin/python -m sportsml.turn_study run
.venv/bin/python -m sportsml.turn_study verify
.venv/bin/python -m sportsml.skill_study --verify
.venv/bin/python -m sportsml.conditional_study run
.venv/bin/python -m sportsml.conditional_study verify
.venv/bin/python -m sportsml.online run
.venv/bin/python -m sportsml.online verify
```

See the [performance review](research/performance.md) for rebuild timings, resource tradeoffs and checks.

## Update the website

Run `.venv/bin/python -m sportsml.site` after the offline rebuild. This checks C01 input hashes and reconciles the individual and combined results before writing daily totals. Review the study text in `site/app.js` and the snapshot date and credits in `site/index.html` when updating the evidence. Publish only `index.html`, `style.css`, `app.js` and `summary.json` from `data/site/` at the root of the existing `gh-pages` branch. Keep the research files, raw data and credentials local.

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
| [Strikeouts](research/strikeouts.md) | Starter workload failed to improve the forecast and lost 2.74 simulated units on 22 graded delayed selections. |
| [First five](research/firstfive.md) and [outdoor totals](research/weather.md) | Complete comparable markets existed for 17 and seven games respectively. |
| [Weekend timing](research/weekends.md) and [adaptation](research/adaptation.md) | Neither supported changing the baseline. |
| [Economic audit](research/economics.md) | Two overlapping strategies lost 27.03 units on 623 simulated stakes before extra costs. |
| [Kalshi comparison](research/crossvenue.md) | Midpoint forecasts scored slightly better than the two-book mean, with the interval spanning zero. |
| [Calibration and ranking](research/outside-projects.md) | Even an optimistic rescaling of Elo with all 6,083 outcomes known trailed raw consensus. |

## Prospective observations

The [sportsbook collector](research/capture.md) checks The Odds API at 6:00, 6:05 and 6:50 PM Eastern on a [private hosted schedule](research/hosting.md). The [prospective study](research/prospective.md) freezes the original four-book comparison. Additional price panels and selected player props stay separate. The provider reported the offseason. A separate [exchange sampler](research/markets.md) requests six sets of public MLB observations daily. No in-season live comparison has been verified. The old local status commands describe the pre-handoff snapshot only.

[P02](research/p02.md) freezes a separate 2027 paper forecast at the initial observation, checks the same total-bases contract five minutes later and samples it again shortly before the game. It runs on the existing MLB scheduler. The [player feed](research/playerfeed.md) collects regular-season results and PA logs, advances available player histories and reconciles grades. Four credentials live in private Modal Secrets. No payment method or on-device timer is required. Keep secrets out of source and deployments. The verified no-card usage limit can interrupt collection if the allowance is exhausted. There is no real-money execution.

## Sources

* [Retrosheet game logs and notice](https://www.retrosheet.org/notice.txt) supply game results, team statistics and inning scores.
* SmartStake (2026), [MLB Mainline Odds](https://huggingface.co/datasets/SmartStake/mlb-mainlines), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We filtered, paired, repriced, joined and summarized historical changes.
* Archangel0x01, [MLB Sportsbook Odds and Results v4](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4), listed as MIT by the publisher. We used consensus history and distinct named-book opening and closing fields. The archive does not establish individual trading availability.
* SmartStake (2026), [MLB Lineup Reactions](https://huggingface.co/datasets/SmartStake/mlb-lineup-reactions) and [MLB Player Prop Odds and Results](https://huggingface.co/datasets/SmartStake/mlb-player-props), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We matched posts and paired prices, calculated price revisions and checked grades against Retrosheet.
* [Pinnacle 2016](https://github.com/marcoblume/pinnacle.data) supplied the separate historical clock audit in H10.

See the [source manifest](research/price-inputs.json) and [synthetic settlement conventions](research/contracts.md). The project license applies to the code. Third-party datasets and the supplied research retain their own terms.
