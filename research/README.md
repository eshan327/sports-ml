# Research log · December 13, 2026

**Current decision — keep the raw market probability as the benchmark. No strategy has earned deployment.** The question is whether repeatable net returns are attainable on a free, local system at realistically available prices and sizes. The strategy studies are retrospective. MLB is the only active research market. No price was submitted, no personal limit was observed, and no dollar capacity is known.

## Resume here

1. Run `.venv/bin/python -m sportsml --verify-only` from the repository root to compare local summaries. Run `.venv/bin/python -m sportsml --offline` to reproduce them with cached inputs. For a new checkout see the [project guide](../README.md).
2. Check `.venv/bin/python -m sportsml.capture status`. The [MLB collector](capture.md) is installed on this Mac. A private key file is configured. The last authenticated lookup reported the offseason. Check for actual receipts before assessing current coverage.
3. Consult the register below before proposing variants. Give the next study a new ID, date the design and record the data already examined. Save the outcome, including failures, in a new report. Keep old protocols and snapshots unchanged. The current checks compare against the original runs.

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

The [first protocol](protocol-v1.md) followed archive and schema inspection. [H04](protocol-v2.md) and [H05](protocol-v3.md) followed observed results. These are local records, not independent registrations. H01 and H04 use overlapping games. H02, H03 and H05 share historical data. Multiple sensitivity checks have already spent some of the evidence. Do not select the best variant as confirmation. The [settlement library](contracts.md) uses explicit fabricated rules. A dated, location-specific rule and accepted price would still be needed for any actual economic claim.

## What would change the decision?

* **First priority, new observations.** Measure scheduled slot coverage, age, unchanged timestamps, usable pairs and full boards on the active MLB feed. Keep spring training, regular season and postseason separate. Preserve original schedule versions. A repeated provider timestamp cannot establish offer availability.
* **Next research question, H12 proposed.** Do changes in a pitcher's historical start length predict strikeout outcomes above and beyond the market? First verify identities, role and push rules in the existing graded archive. Define eligible candidates using the contract itself and pregame records. Treat actual starts as settlement evidence only. Freeze the design before inspecting payoff results. Avoid tuning on the same player games already seen.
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

Keep raw data, per-game outputs and any future receipts local. Back up irreplaceable receipts separately using SQLite backup. Upstream sources can change. When a fingerprint differs, save a new vintage and reconcile it against the baseline before combining results.
