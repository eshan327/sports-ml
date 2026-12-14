# Research log · December 13, 2026

**Current decision — keep the raw market probability as the benchmark. No strategy has earned deployment.** The question is whether repeatable net returns are attainable on a free, local system at realistically available prices and sizes. The strategy studies are retrospective. MLB is the only active research market. No price was submitted, no personal limit was observed, and no dollar capacity is known.

**December 13, 2026 · [Hosted handoff](hosting.md).** The only active writer is the private Modal job. The old Mac timers were unloaded and removed. Read new reports from the volume. The original SQL and status commands below refer to whichever snapshot is present locally.

**December 13, 2026 · [Four follow-up studies](h20.md).** H20 improved baseball forecasts, with little gain from hidden game states beyond separating turn probability and retention. [H21](h21.md) favored slow skill evolution over static ability. [H22](h22.md) found no gain from conditioning price weights on a lineup post. [H23](h23.md) tested delayed online updates. No change to P02 or P03. P04 begins anew on 2027 P02 observations.

**December 13, 2026 · [Review of 21 repositories](repository-review.md).** In [H19](h19.md), a control using only the presence of an eligible hit quote slightly beat the model that also used the price. No paper decision changed. Keep P02 and P03 fixed. The [D02 audit](slot-audit.md) found that 31,631 of 32,354 missing fifth appearances in the H18 risk set reflected a slot with no further turn. Test team opportunities before adding managerial detail.

**December 13, 2026 · Lineup update.** [H18](h18.md) integrated nine possible batting slots through the PA model. It improved on the original boosted PA control and tied the stronger ensemble. Across 2,434 graded quotes it failed to beat market controls. Keep P02 unchanged and measure whether [P03](p03.md) actually receives useful batting orders before the decision. The [performance review](performance.md) covers the same day's pipeline changes.

**Earlier December 13 update.** [H17](h17.md) makes plate appearances and continuation the first ML study of DraftKings 1.5 batter bases. The stack improved log loss by .000151 relative to direct logistic across 87,426 forward starts, with uncertainty spanning zero. In the price sample, [a probable vendor grade date error](h17-diagnostics.md) materially affected the result. Using same-game Retrosheet totals shrank the full model's gain over market controls to .000013. [P02](p02.md) is frozen and awaiting new observations. This motivated the subsequent H18 study.

## Resume here

[Diamond Ledger](https://eshan327.github.io/sports-ml/) displays the public snapshot of H01–H16. Its return chart covers H03 and H11 only. See the [build instructions](../README.md#update-the-website) before refreshing it.

The [chapter audit](brief-audit.md) maps every numbered section of the original brief to the work and gaps. Use the [sportsbook catalog](catalog.md) for FanDuel and DraftKings queries, the [archive extension](archive.md) for separate vintages, and [market collection guide](markets.md) for all three feeds.

1. Run `.venv/bin/python -m sportsml --verify-only` from the repository root to compare local summaries. Run `.venv/bin/python -m sportsml --offline` to reproduce them with cached inputs. For a new checkout see the [project guide](../README.md).
2. Run `.venv/bin/python -m sportsml.schedule report mlb` and `.venv/bin/python -m sportsml.exchanges status`. These local audits check [scheduled MLB prices](capture.md) and the public [Kalshi](kalshi.md) and [Polymarket](polymarket.md) archives. Sportsbook discovery reported the offseason. Exchange futures were available. Check actual receipts before assessing current coverage.
3. Run `.venv/bin/python -m sportsml.study verify` for the separate [H17 snapshot](runs/h17.json) and [grade diagnosis](runs/h17-diagnostics.json). Run `.venv/bin/python -m sportsml.study audit` for the P02 version and live replay. Neither command contacts providers.
4. Run `.venv/bin/python -m sportsml.lineup_study verify` for H18 and the exploratory price diagnostic. Check P03 with `.venv/bin/python -m sportsml.lineup_paper status`. Both are offline.
5. After H17 and H18, run `.venv/bin/python -m sportsml.hit_market verify` to check H19 and `.venv/bin/python -m sportsml.slot_audit` to check D02. Use the [build instructions](../README.md#plate-appearances-pricing-and-paper-research) if the local H19 models are absent.
6. Consult the register below before proposing variants. Give the next study a new ID, date the design and record the data already examined. Save the outcome, including failures, in a new report. Keep old protocols and snapshots unchanged. The current checks compare against the original runs.

## Experiment register

| ID | Question | Evidence and decision |
|---|---|---|
| B00 | Does a simple team rating capture skill? | [2016–26 baseline](baseball.md) improved over a constant home probability across 25,192 games. Keep as a baseball control. |
| H01 | Do other books anticipate target repricing? | [Historical replay](replay.md) yielded five signals, all carried at 60 s. Net −2.77 simulated units. Too sparse, with no observed size. |
| H02 | Does Elo plus price drift improve the market forecast? | [Annual holdouts](history.md) favored raw consensus on 6,083 common games. Retain the raw baseline. |
| H03 | Does fading large price moves pay? | [Closing price diagnostic](history.md) lost 18.48 units on 499 games. Close identified retrospectively. Retire this rule. |
| H04 | Can the free feed support H01? | [Schedule simulation](replay.md#h04--could-the-same-idea-survive-the-free-feed) produced 38 complete initial panels among 103 games, one qualifying signal. Use for coverage audits only. |
| H05 | Does relief workload predict late runs and prices? | [Mechanism study](workload.md) found weak late specificity and no gain against raw prices. Zero 2026 positions. Defer this proxy. |
| H06 | Can we forecast relief appearances? | [Individual workload](deployment.md) improved usage predictions across 99,900 opportunities. Keep for deployment studies. |
| H07 | Does repricing cluster around lineup posts? | [Price revisions](lineups.md) increased from 3.2% to 21.2% of games, but complete two-sided coverage was scarce. |
| H08 | Does predicted depletion affect late runs? | [Late-minus-early contrast](depletion.md) was inconclusive across 5,852 games. Defer the pricing feature. |
| H09 | Can we follow total-bases revisions? | [Verified prop grades](props.md) yielded 19 initial pairs and only two surviving follow orders. A positive initial fade does not survive as credible evidence. |
| H10 | Does an observed move reverse after delay? | [Pinnacle](reversal.md) yielded 19 graded 2026 cases and a clock mismatch in 2016. No independent replication. |
| H11 | Do moneylines and totals explain run-line errors? | [Run lines](runline.md) lost 8.55 simulated units on 124 selections. No stable gain over the sign baseline. |
| H12 | Can starter length help price strikeouts? | [Strikeouts](strikeouts.md) had higher loss than market on 163 verified tests. Delayed selections lost 2.74 units across 22 grades. |
| H13 | Does full-game pricing reflect relief fatigue relative to five innings? | [First five](firstfive.md) retained 17 games with all three pairs. Too few for an inference about depletion. |
| H14 | Do temperature revisions move totals? | [Weather](weather.md) recovered two NOAA vintages for 14 games. Just seven kept comparable totals. |
| H15 | Are weekend day prices less accurate near the start? | [Timing study](weekends.md) found no reliable difference across 2,394 weekend and 8,931 other games. |
| H16 | Do exchange prices improve on two sportsbooks? | [Kalshi comparison](crossvenue.md) uses the 191 games with both DraftKings and FanDuel prices. On 189 graded games the Brier difference was −0.000455, with uncertainty spanning zero. |
| H17 | Does modeling successive PAs improve total-bases prices? | [Results](h17.md) show little gain over price controls and zero verified delayed settlements. Retain as a baseline only. |
| H18 | Does uncertainty about the batting slot explain batter opportunity and price? | [Results](h18.md) show a small PA gain and no incremental economic evidence. [Hindsight response](h18-response.md) is exploratory. |
| H19 | Can other books’ hit prices improve the probability of two total bases? | [Results](h19.md) show a .000250 loss improvement over the baseline but .000252 from the presence-only control. No change in simulated net. |
| H20 | Does another turn depend on how the game unfolds? | [Return and retention](h20.md) improved pregame log loss by .000107 versus H18. No gain at the price. |
| H21 | Does updating correlated player abilities improve predictions? | [Empirical Bayes study](h21.md) favored slow evolution. Allowing correlation hurt and the stack still won. |
| H22 | Does a lineup announcement affect peer information? | [Conditional price test](h22.md) found no improvement and zero changes to decisions versus the pooled model. |
| H23 | Can delayed adaptive weights help? | [Historical replay](h23.md) had 17 adaptive dates. Both mixtures lost 1.0604 units after costs. |
| C01 | How much did overlapping positions risk? | [Portfolio audit](economics.md) found 26 games shared by H03 and H11. Net −27.03 units, maximum day-end drawdown 51.87. |
| A01 | Does fitting the Elo share more frequently help? | [Updating test](adaptation.md) on H02 data missed the threshold. Keep the raw benchmark. |
| D01 | Could a better probability scale close the gap? | [Cross-sport methods and diagnostic](outside-projects.md) reused H02. Even a hindsight calibration of Elo lost to consensus. Look for information that changes the ordering of games. |
| D02 | Did the slot return after four appearances, and who took the turn? | [Slot audit](slot-audit.md) reconstructed all 43,855 at-risk starts. The starter took 94.09% of returning turns. |
| P01 | Can we observe the original signal, later price and grade? | [Prospective record](prospective.md) is installed. The simulation passed. Waiting for real games. |
| P02 | Do those predictions and available prices survive prospectively? | [Paper version](p02.md) frozen. Both [player keys](playerfeed.md) checked. Synthetic season passed, no in-season record yet. |
| P03 | Does the order received before 18:00 improve the PA forecast? | [Frozen comparison](p03.md) uses P02 features and grades. Confirmed-slot timing and coverage remain open. |
| P04 | How much Brier loss does each forecaster save as grades arrive? | [Secondary monitor](h23.md) uses fixed deadlines and time-uniform paired bounds. No prospective evidence yet. |

The [first protocol](protocol-v1.md) followed archive and schema inspection. [H04](protocol-v2.md) and [H05](protocol-v3.md) followed observed results. These are local records, not independent registrations. H01 and H04 use overlapping games. H02, H03 and H05 share historical data. Multiple sensitivity checks have already spent some of the evidence. Do not select the best variant as confirmation. The [settlement library](contracts.md) uses explicit fabricated rules. A dated, location-specific rule and accepted price would still be needed for any actual economic claim.

## What would change the decision?

* **First priority, new observations.** Measure scheduled slot coverage, age, unchanged timestamps, usable pairs and full boards on the active MLB feed. Keep spring training, regular season and postseason separate. Preserve original schedule versions. A repeated provider timestamp cannot establish offer availability.
* **Next independent evidence.** The new September archive has 252 same-line closing strikeout pairs across both books. Their clocks differ. Do not use the better price after observing both outcomes. A separately frozen study could test whether a quote at one venue predicts a subsequent move elsewhere. Require an actual sequence and verify role and grade independently. Use the [batter panel](batters.md) for completed-game outcomes or lagged features only.
* **Evidence to revisit.** H07b's response is observable on one side. H09 shows why a second pair and independently verified grade matter. H10 needs independent clock evidence before its older archive is useful. Preserve all failures and record any corrections as new vintages.
* **Economic bar.** Require an untouched period, a better score than strong baselines, delayed available quotes, reconciliation of voids and missing grades, observed capacity and acceptable results after costs. Record the number of hypotheses tried. No inference here establishes attainable net income. A future challenger can run alongside the frozen baseline without altering collection or previous results.

## Source and run map

The [chapter index](sources/MLB_Quant_Research/START_HERE.md), [consolidated edition](sources/MLB_Quant_Research.md), [source bibliography](sources/MLB_Quant_Research/sources.csv) and [28 fabricated cases](sources/MLB_Quant_Research/cases.jsonl) form the curated project copy of the supplied dossier. These are historical reference material, including the kickoff text. The working decisions are recorded here. The earlier discussion was [Sports Betting Edge Project](chatgpt-conversation://6b1ef50c-f65c-83e9-9626-b413573d1d54). This folder stands on its own.

The original files remain in Downloads. The working copies have been narrowed to the current scope. The original ZIP had SHA-256 `eadb84376f21a25e1f5b4a8d0e5c0645cf78d768965097cf1ce9edec90165906`. The Markdown edition had SHA-256 `02bcf5352a02037515665f6cb282b3e1a5578bd76d8d79cd034521f5abd6c672`.

| Evidence | Pinned or saved material | Local audit trail |
|---|---|---|
| Retrosheet, 2010–26 | [Archives, members, forecast digest and yearly benchmarks](runs/baseball.json) | `data/baseball/raw/`, `forecasts.csv` |
| [SmartStake](https://huggingface.co/datasets/SmartStake/mlb-mainlines) release and [Archangel0x01](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4) v4 | [Exact URLs and SHA-256](price-inputs.json) | `data/raw/`, including private extracted Parquet tables |
| Clocked replay and data quality | [H01](runs/replay.json) and [H04](runs/coverage.json) | `data/replay/universe.jsonl` and per-method observations, `data/coverage.json` |
| Annual forecasts and closing proxies | [H02–03](runs/history.json) and [H05](runs/workload.json) | `data/history/` and `data/workload/` row-level CSV files |
| Pitching, lineup reactions and pricing | [H06](runs/deployment.json), [H07](runs/lineups.json), [H08](runs/depletion.json), [H09](runs/props.json), [H10](runs/reversal.json), [H11](runs/runline.json) | Corresponding directories under `data/` |
| Reproducibility | [First complete offline verification](runs/verification.json) | `data/verified-runs.jsonl` appends software versions and code, protocol and report digests after a complete match |
| New price and baseball inputs | [Catalog](runs/catalog.json), [archive inventory](runs/archive.json), [batters](runs/batters.json), [NOAA](runs/weather.json) | `data/catalog/mlb.duckdb`, `data/archive/`, `data/batters/`, `data/weather/` |
| PA models, prices and grading | [Input pins](h17-inputs.json), [quote audit](runs/tbquotes.json), [P02 manifest](runs/p02.json) | `data/study/`, `data/paper/P02/`, `data/playerfeed/`, paper tables in the odds database |
| Batting slots and related prices | [H18](runs/h18.json), [D02](runs/slot-audit.json), [H19](runs/h19.json) | `data/lineup_study/`, `data/hit_study/` |
| Pre-handoff copies and [hosted observations](hosting.md) | [Health and recovery](health.md), [market feeds](markets.md), [cross-venue results](runs/crossvenue.json) | `data/capture.sqlite3`, `data/kalshi/`, `data/polymarket/`, `data/exchanges/`, `data/exchange_history/` |

Keep raw data, per-game outputs and receipts private and outside Git. Back up irreplaceable receipts separately using SQLite backup. Upstream sources can change. When a fingerprint differs, save a new vintage and reconcile it against the baseline before combining results.
