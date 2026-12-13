# Performance review · December 13, 2026

The changes target repeated archive reads, CPU work in historical simulations, and the five-minute observer. Keep existing Python 3.13 and the locked numerical stack. DuckDB, NumPy and scikit-learn already handle the large column scans and numerical kernels in native code. These measurements gave no reason to add a compiled extension or another build toolchain.

## Local measurements

| Work on this Apple silicon Mac | Before | After |
|---|---:|---:|
| Cached 22-report build including H16 | 125.9 s | 56.1 s in the paired run, 91.4 s in the final rebuild |
| Separate H17 verification including grades | 49.3 s | 35.1 s |
| Synthetic collector copy, logical verification and file hash | 857 ms | 425 ms |
| Synthetic health and P01 replay together | 1,105 ms | 950 ms |
| Duplicate gate with 3,000 extra reservations | 3.68 ms | 0.33 ms |

Build times are wall-clock observations on warm local files with varying concurrent work and thermal load. The first comparison timed subprocesses and the whole command. The last used the built-in rebuild timer. They are useful for sizing a run, not stable speedup estimates. H17 verification uses saved model fits. It verifies validation, prices, grades and diagnostics without training from scratch. Collector numbers are medians on synthetic receipts. The copy and replay fixture held 35 days, 105 receipts and 47,250 normalized rows in about 15 MB. Standalone health latency was essentially unchanged. No provider latency, live availability or quote-age advantage was measured.

## Changes and constraints

* The runner checks prerequisites before allowing dependent reports to read generated files. H01/H04 share a verified quote scan and collapsed streams. H06/H08 reuse checked pitching and game histories. Other independent studies use up to three worker processes by default. DuckDB can also use several threads inside each process. Use `--jobs 1` on a memory-constrained host or while training. `--verify-only` still compares existing reports without regenerating them.
* Buffered ZIP reads and season filters reduce work on historical pitching and batting. Sorted as-of moneylines use binary search. H10 retains the latest set of tied ticks in each relevant interval. H13's single-scan ranking keeps every tie. The catalog aggregates per game first and reuses these counts to avoid rereading the full price streams. Book-wide game counts still deduplicate across markets.
* H17 loads decisions in a single typed insert and scans each filtered grade source once for both later marks and provider outcomes. The separate grade-date audit avoids reading September outcomes. Neither grade nor later-mark fields enter the pre-decision feature builder. Keep the independent source checks and P02 code pins intact.
* The live scheduler queries the latest reservation directly. P01 can consume verified decoded primary receipts a day at a time from the same read transaction. Backup comparison hashes schema and typed rows directly, including binary values and embedded NULs. Standalone replay and recovery still check original receipts. No standing process or cross-run data cache is required.
* Dashboard pointer movement within the same date no longer rebuilds tooltip elements. New dates use one DOM update per tooltip and marker group. The public site's evidence window stays H01–H16. The existing exchange schedules, API budgets and numerical model settings were preserved. Network collection was deliberately left on its existing cadence.

## Checks

All 22 historical reports reproduced. The H17 validation, pricing and grade sensitivity snapshots matched. P02 retained the same version. The H18 full rebuild reproduced its aggregate report byte for byte. The isolated suite covered 213 checks including scheduler ordering, archive tampering, time cutoffs, tied ticks, role mixtures and the prospective deadline. The separate reference audit exercised 28 fabricated cases. The dashboard build reconciled 187 days and five source groups. Experiment tests and timings remain under ignored local data.

For comparable future timings use `.venv/bin/python -m sportsml --offline`, then the same command with `--jobs 1` on the same input vintage. Record hardware, load, per-worker times and total elapsed time. Worker times overlap. Every successful full build appends a local verification record.
