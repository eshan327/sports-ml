# MLB receipt health and local recovery

**December 13, 2026 · [Hosted handoff](hosting.md).** The Mac LaunchAgents were removed. The private cloud job now runs the original collection logic. Local checks read the old snapshot. Do not start another writer. The local setup below records the earlier configuration.

**First audit, December 13, 2026.** Two MLB discovery attempts reported the offseason. The later check at 20:44:23 UTC indicated 498 credits remaining. No scheduled slot had elapsed, and there was no MLB odds payload to verify. Live coverage, quote freshness and market completeness remain unknown.

## Inspect the collector

```sh
.venv/bin/python -m sportsml.health
.venv/bin/python -m sportsml.capture status
```

Health opens the SQLite file in read-only mode. It makes no network calls and needs no credentials. In Python, `sportsml.health.report()` returns the same dictionary. Pass `--db PATH` on the command line to check a recovered copy. Integrity failures exit with code 2. A successful exit can still include warnings, missing data or no history.

| State | Interpretation and response |
|---|---|
| `error` | A structural, receipt, clock or replay inconsistency was detected. Preserve the file. Check the named receipt IDs and compare a prior copy and the previous parser version before using the data. |
| `review` | Inspect `issues` for missed or late slots, incomplete books, stale reservations, recent failed or empty reads, or conflicting update clocks. Distinguish absence from a quote that stayed available. |
| `offseason` | The latest MLB discovery indicated an inactive sport. A scheduled check may have succeeded without an odds request. |
| `no_history` | No MLB attempts are present, or the database does not exist. Confirm the [scheduler configuration](capture.md) and path. |
| `ok` | Recent checks passed. Still inspect market counts and the specific decision window before drawing conclusions. |

**Integrity and clocks.** The audit runs SQLite integrity and reference checks across the file. For MLB attempts it checks request order, receipt timing, expected quota metadata and retained body size and SHA-256. For successful odds reads it replays the current parser at the original receipt time, comparing rejected counts, accepted counts and every stored moneyline, spread and total. A legacy moneyline-only response is checked against that narrower request. A parser revision can therefore trigger a mismatch. Preserve the original data while investigating. The report excludes separate score requests and frozen decision records from odds metrics. `latest_credits_remaining` is the last observed MLB discovery or odds header and may predate other requests.

**Supplementary receipts.** Health replays every completed supplemental request against the exact planned path, parent receipt and raw digest. On successful reads it reproduces the accepted pairs and rejection counts and compares them to the append-only tables. A late response crossing the slot minute is excluded from supplemental pairs. The overall integrity flag also covers these comparisons. A failed replay blocks the scheduled backup. The standalone `sportsml.extra` command surfaces the same audit, and the scheduler reports it under `supplement`.

Scheduled status files include `indexed_this_run`, the number of newly indexed successful supplemental receipts, or `failed` on an indexing error. A failed transaction leaves earlier summaries intact. The scheduler preserves the original `tick` state and returns a failure exit on an integrity, indexing, forecast replay or backup error. Check `diagnostics_ok` separately from feed coverage.

The supplemental figures cover all retained receipts. `raw_outcome_counts` includes stale and unpaired sides under unique event, book and market keys. `pairs` counts accepted pairs before deduplicating successive receipts. `timeline` counts retained first sightings by panel. `suppressed_updates` measures repeated or backward timestamps for supplementary pairs only. Check `states`, `latest`, `by_book_market` and `rejected` alongside those counts. A state of `no_pairs` means the last successful response yielded zero usable pairs. `awaiting_first_tick` means no supplemental request was reserved. Inactivity, event selection, quota constraints and paused requests can all leave this series empty. A denied request, quota mismatch, credential echo or schema error halts further supplemental requests independently of the primary schedule.

**Version 2 player snapshots.** From December 14 the `supplement.v2` section separately reports draws, selected games, initial, delayed and late slot states, primary event checks, raw offer rejections and observer calls. Compare each follow-up with the entire initial set of valid 1.5 total-bases pairs in `transitions`. A fresh unchanged price, repeated timestamp, changed price on an unchanged clock, changed source ID, changed line, missing side, absent book and explicit suspension carry different meanings. Failed reads have no market state. A missed slot is counted after its minute elapses. Median delays use actual receipt times relative to the initial read. Health alerts cover the last seven days, with all retained snapshots in the aggregate counters. Offline sync repairs parse indices only. A valid receipt without an observer record stays unfrozen. A failed model leaves the receipt available. The scheduled `paper` report is separate from `prospective` for P01.

**Scheduled gaps.** The report checks today and the six prior Eastern dates from the first observed MLB attempt. It allows two minutes before flagging a missed window. A manual request occupying a due minute appears as `manual_only`. The scheduled completion lag runs from the start of the minute, including any delay in waking the process. A successful but late response is still flagged. The collector cannot verify missed times before the first attempt, local clock accuracy against an external time source or why a laptop was asleep.

**Coverage.** Over the trailing seven days, `event_snapshots` counts valid future event occurrences in returned slates, including games without an eligible book. A game can appear many times. `events_with_pairs` counts distinct event IDs with any usable pair. `three_market_boards` counts complete moneyline, spread and total combinations within one book, event and receipt. Inspect per-market rejection reasons and book-level timestamp fallbacks. A new or changed price means the first sighting in this window or a change of payout or line at the same identity. Compare `same_update_time` with `repeat_checks`. Repeated timestamps cannot establish customer access. Team or scheduled start changes break continuity.

**Drift.** The last seven completed Eastern dates are paired with the previous week by weekday, scheduled minute and market set. Only slots with a valid odds response in both weeks enter. Compare per-book moneyline shares among returned eligible event occurrences, median update age, event volume and matched slot count alongside the missing-slot report. The universe can still change. A lost book or slower polling warrants investigating data access before changing a model. Zero matched slots leaves the comparison unresolved.

## Back up and verify recovery

```sh
.venv/bin/python -m sportsml.backup --drill
.venv/bin/python -m sportsml.backup
```

The first command uses a separate `data/restore-drills/` rotation. The second creates the first regular backup of the Eastern date in `data/backups/`. If relying on the evening job, use the drill option during the day. A second run checks and restores that day's existing snapshot and leaves newer live receipts for the next backup. Both directories stay local and ignored by Git.

The version 2 near-start slot also triggers a second verified rotation under `data/late-backups/` after the 6:50 PM backup. This preserves the earlier recovery point when the late read fails or the Mac sleeps. Check both directories when choosing the newest complete snapshot. Neither rotation includes separate player-feed databases or exchange archives.

The backup takes a consistent SQLite snapshot from a read-only connection, compares the source and staged database via a digest of the SQLite schema and ordered, length-prefixed typed row values, restores the snapshot into a separate temporary database, repeats the comparison and runs the health audit on the restored file. All tables are copied. The archive is published without replacing existing files. The utility retains seven verified daily snapshots per directory. Only managed filenames with matching SHA-256 digests qualify for rotation. A checksum mismatch stops rotation. Preserve the suspect copy separately before recovery. File hashes detect accidental changes and provide no external authenticity guarantee.

**Restore drill on December 13.** The 45,056-byte snapshot restored successfully. Its SHA-256 was `eb6c9fee919890dc4077dc9d212e503b90f4777555abf61f897f793d850af5ae`. The live file had the same SHA-256 before and after the drill. The restored audit reported the offseason. A second run reused the first archive. No live file was replaced.

For actual recovery, pause the scheduler, preserve the original database and any SQLite sidecars together, and work in a separate directory. Compare the chosen archive's SHA-256 with its filename, copy it to a fresh path and run the health command with `--db` against that copy. Read schedule gaps relative to the backup date. Reconcile any more recent retained receipts and budget reservations before resuming collection. The local copies share the laptop's disk and do not protect against device loss.

## Version 2 rehearsal · December 13, 2026

Synthetic temporary databases exercised frozen date-seeded draws, repeated and missing prices, rejected and explicitly suspended offers, delayed clock conflicts, changed starts, outage and maintenance handling, digest tampering, interrupted indexing and legacy replay. The spring clock fixture presented 32 possible late observations in a UTC month. The final attempt was capped. Both same-day backups restored successfully. This rehearsal made no live requests and provides no estimate of in-season coverage.
