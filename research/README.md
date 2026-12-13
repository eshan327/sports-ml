# Research log · December 13, 2026

**Current decision — keep the raw market probability as the benchmark. No strategy has earned deployment.** The question is whether repeatable net returns are attainable on a free, local system at realistically available prices and sizes. All observations so far are retrospective. No price was submitted, no personal limit was observed, and no dollar capacity is known.

## Resume here

1. Run `.venv/bin/python -m sportsml --verify-only` from the repository root to compare local summaries. Run `.venv/bin/python -m sportsml --offline` to reproduce them with cached inputs. For a new checkout see the [project guide](../README.md).
2. Check `.venv/bin/python -m sportsml.capture status`. At handoff there was no key in the environment, no capture history and no scheduled job. [Collection and scheduler](capture.md) describes the optional private key file and how to pause. NBA is a separate test of collection only.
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

The [first protocol](protocol-v1.md) followed archive and schema inspection. [H04](protocol-v2.md) and [H05](protocol-v3.md) followed observed results. These are local records, not independent registrations. H01 and H04 use overlapping games. H02, H03 and H05 share historical data. Multiple sensitivity checks have already spent some of the evidence. Do not select the best variant as confirmation. The [settlement library](contracts.md) uses explicit fabricated rules. A dated, location-specific rule and accepted price would still be needed for any actual economic claim.

## What would change the decision?

* **First priority, new observations.** The free book list materially changes the reference panel. When a free credential is available, measure missing slots, age, unchanged timestamps, usable pairs, event revisions and latency in one isolated winter sport. Keep the same diagnostics for baseball. An unchanged provider timestamp cannot reconfirm an offer. If coverage is poor, revisit collection timing using coverage alone before opening labels.
* **Next independent historical study, H06 proposed.** Model relief deployment by pitcher using dated prior appearances. First predict whether high-use arms return in comparable situations. Require improvement over rest days alone in a subsequent season with the same score-state controls. If this fails, stop before attaching prices. Avoid conditioning a pregame decision on who actually threw. See the [original hypothesis library](sources/MLB_Quant_Research/08_hypotheses.md).
* **A different mechanism.** If H06 stalls, test lineup news using archived post timestamps, pre-event leads, matched placebo times and all unchanged books. Lineup timestamps are potentially late. Keep a separate record of prior public reports and avoid claiming first discovery. H01 cannot confirm another SmartStake sample independently.
* **Economic bar.** Require an untouched period, a better score than strong baselines, delayed available quotes, reconciliation of voids and missing grades, observed capacity and acceptable results after costs. Record the number of hypotheses tried. No inference here establishes attainable net income. A future challenger can run alongside the frozen baseline without altering collection or previous results.

## Source and run map

The [chapter index](sources/MLB_Quant_Research/START_HERE.md), [consolidated edition](sources/MLB_Quant_Research.md), [181-link bibliography](sources/MLB_Quant_Research/sources.csv) and [28 fabricated cases](sources/MLB_Quant_Research/cases.jsonl) preserve the supplied dossier. These are historical reference material, including the kickoff text. The working decisions are recorded here. The earlier discussion was [Sports Betting Edge Project](chatgpt-conversation://6b1ef50c-f65c-83e9-9626-b413573d1d54). This folder stands on its own.

The original ZIP was extracted intact and had SHA-256 `eadb84376f21a25e1f5b4a8d0e5c0645cf78d768965097cf1ce9edec90165906`. The Markdown edition had SHA-256 `02bcf5352a02037515665f6cb282b3e1a5578bd76d8d79cd034521f5abd6c672`.

| Evidence | Pinned or saved material | Local audit trail |
|---|---|---|
| Retrosheet, 2010–26 | [Archives, members, forecast digest and yearly benchmarks](runs/baseball.json) | `data/baseball/raw/`, `forecasts.csv` |
| [SmartStake](https://huggingface.co/datasets/SmartStake/mlb-mainlines) release and [Archangel0x01](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4) v4 | [Exact URLs and SHA-256](price-inputs.json) | `data/raw/`, including private extracted Parquet tables |
| Clocked replay and data quality | [H01](runs/replay.json) and [H04](runs/coverage.json) | `data/replay/universe.jsonl` and per-method observations, `data/coverage.json` |
| Annual forecasts and closing proxies | [H02–03](runs/history.json) and [H05](runs/workload.json) | `data/history/` and `data/workload/` row-level CSV files |
| Reproducibility | [First complete offline verification](runs/verification.json) | `data/verified-runs.jsonl` appends software versions and code, protocol and report digests after a complete match |

Keep raw data, per-game outputs and any future receipts local. Back up irreplaceable receipts separately using SQLite backup. Upstream sources can change. When a fingerprint differs, save a new vintage and reconcile it against the baseline before combining results.
