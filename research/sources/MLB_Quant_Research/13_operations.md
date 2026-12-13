# 13. Keep the research running at zero cost

The most expensive failure is discovering in July that the collector stopped in April. Make it possible to answer four questions from a single local command. Did we collect what we intended? Which records were usable on time? Can we reproduce yesterday’s output? What can still be recovered?

I would run the research on the existing MacBook and start with one small scheduled process that can finish without an AI session. Collection should continue if a notebook crashes, and a new model should have no power to alter the data collection schedule. Python, a local database and ordinary files are sufficient. The specific tools below are replaceable.

## Pick a host by the cost of a missed observation

**A Mac that is usually awake.** A per-user [launchd agent](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html) can run a short task on a schedule while the user is logged in. Use absolute executable, working-directory and log paths. A scheduled process may have a different environment from the terminal. Test it from the actual scheduler. On macOS, [Apple's scheduling guide](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/ScheduledJobs.html) describes how a missed `StartCalendarInterval` job can fire on wake. A job missed while powered off waits for the next interval. A wake-up at 9 pm has no access to the 4 pm market.

If it fits the user's routine, [macOS Battery options](https://support.apple.com/guide/mac-help/set-sleep-and-wake-settings-mchle41a6ccd/mac) can prevent automatic sleep on an adapter with the display off. Leave system power preferences under the owner's control. Test sleep, logout, restart, a disconnected network and time-zone changes. A laptop that travels can run an Eastern-time slate from a Pacific-time desktop. Compute due times in UTC from an explicitly zoned calendar and record the host zone separately.

**An existing always-on machine.** A permitted home server can run the same collector and retain permitted files locally. One machine should own each stream. Two independent cron jobs racing against a shared quota can exhaust the allowance before the evening slate. Make host transfer explicit with an owner, expiry and handoff record. If coordination is unavailable, keep the second host read-only until the first is confirmed stopped. Avoid port forwarding or opening a public administrative service for this task.

**An optional free hosted collector.** Consider this only after observed gaps justify it and the user authorizes external hosting. Confirm that the source permits that host, geography, credential handling and storage. A hosted observation from a different region may not describe the user's access. Keep modeling local.

One possible design uses a single [Cloudflare Cron Trigger](https://developers.cloudflare.com/workers/configuration/cron-triggers/) in UTC. The scheduled function checks for a due batch, fetches it and records a compact permitted response for later download. Current [Workers Free limits](https://developers.cloudflare.com/workers/platform/limits/) list 10 ms of CPU per cron invocation. Profile parsing and hashing against a large response before committing to this design. [D1 free allowances](https://developers.cloudflare.com/d1/platform/pricing/) list 5 million rows read and 100,000 written daily, with 5 GB total storage. [D1 limits](https://developers.cloudflare.com/d1/platform/limits/) also cap a free database at 500 MB and a row at 2 MB. Index maintenance adds writes. Use measured bytes and counts. If payloads do not fit, keep the workload local or choose a smaller experiment.

[GitHub Actions](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows) is an option for tests and occasional reconciliation. Scheduled jobs can be delayed or dropped during high load. Check the [current included compute and storage](https://docs.github.com/en/billing/concepts/product-billing/github-actions) before using a private repository. Do not rely on caches or short-lived build artifacts as the archive. Avoid workflows that could bill an existing payment method. When no reliably enforced zero-spend option is available, skip the hosted job.

## A scheduler that tolerates failure

Use a lightweight recurring check. The scheduler merely wakes the application. The application decides what is due and what is still worth collecting. Waking every minute need not consume one API call per minute.

1. **Plan.** Generate due slots from known schedule versions, data freshness requirements and remaining credits. Store the next eligible time, latest useful time, requested scope, expected and maximum credit cost, priority and plan revision. Consider the number of markets and regions included in a request. Multiple games can share one batch.
2. **Claim.** In one short transaction, claim the slot, allocate a unique attempt ID, reserve worst-case credits and set a lease. Do not hold the database transaction open during a network call. A second worker should see the existing claim and stand down.
3. **Receive.** Set finite timeouts. Record status, elapsed time, response size, provider time, receipt time and permitted usage headers. Where retention is allowed, stage the payload in a temporary file, checksum it and atomically rename within the same filesystem. Then record its location and digest.
4. **Validate.** Check schema, key uniqueness, expected market and event scope, source freshness and time coherence. Commit an accepted version or quarantine it with a reason. Keep the last valid state with its original time. Polling a stale feed successfully should never turn it into a fresh one.
5. **Reconcile.** Compare the actual cost with the reservation. Recover expired leases and detect files that survived a crash before the database commit. A timeout after dispatch may have consumed credits. Keep the reservation until evidence reconciles it. Avoid promising exactly-once requests across a network boundary.

For example, suppose a batch is due at 4:00, expires at 4:05 and a wake-up occurs at 4:38. Record a missed batch. If a 4:40 slot is approaching, preserve its credits. An extra current observation can be useful under its own timestamp. Never issue eight redundant catch-up calls and backdate the results.

| Failure | Automated response | Evidence that restores service |
|---|---|---|
| Authentication, plan or permission failure | Stop the affected adapter. Continue independent work. | A permitted test succeeds and the plan still qualifies. |
| Rate limit or server error | Respect retry instructions, add jitter, bound retries by quota and expiry. | A valid response and reconciled credit balance. |
| New schema, suspiciously small payload or absent side | Isolate affected rows or the batch. Preserve raw evidence when allowed. | Updated parser passes both original and new fixtures. |
| Clock discontinuity or expired observation | Suppress time-sensitive output. Record the missed window. | Verified time and a new timely capture. |
| Disk pressure or database error | Pause bulk imports and derived rebuilds first. Never silently purge irreplaceable data. | Verified snapshot and sufficient headroom for the next batch. |

## Keep storage and recovery boring

Use one local SQLite file for jobs, manifests, request budgets and review notes. If using [SQLite WAL](https://sqlite.org/wal.html), keep the live file and sidecars on the same host, outside network and synchronization folders. Use a single writer for simplicity. Write complete, immutable analytical partitions such as Parquet files by source and date. [DuckDB's concurrency documentation](https://duckdb.org/docs/stable/connect/concurrency) explains the difference between several readers and competing writers to a native database. A collector writing new files and a reader querying a pinned list of finished files avoids that conflict.

Estimate actual storage during the first week. For illustration, 12 compressed batches per day at 200 KiB each over 180 days take about 422 MiB. That leaves little room in a 500 MB store for indexes, failed attempts or revision history. A tenfold change in response size can invalidate an otherwise sound design. Measure archive growth, free space, oldest unverified capture and days until capacity. Reserve room to compact and restore.

Classify bytes by recoverability. Preserve irreplaceable allowed observations, first-receipt logs and decisions before derived features. Redownload historical public archives only when you can identify the same vintage. If a license forbids retaining payloads, retain only permitted metadata or summaries and disclose any resulting replay gap. An irreversible digest can detect changes but cannot reconstruct a response.

Use the [SQLite online backup API](https://sqlite.org/backup.html) or a closed, consistent database copy. Copying the main file during active WAL writes can omit committed data. Pair the database snapshot with a manifest of the exact referenced files. Use a second already-owned device or approved encrypted storage when available. If the only copy is on the laptop, report that single point of failure. Periodically restore into an empty directory, verify file hashes and reproduce a prior slate offline. A completed copy job is weak evidence until a restore works.

## Avoid dependence on one person, provider or chat

Version the source code, configuration schema, parser fixtures, settlement rules and dependency lock. For a Python project, [uv's locking guide](https://docs.astral.sh/uv/concepts/projects/sync/) documents `uv sync --locked` and `uv run --locked`. Record Python and package versions. Keep a known-good environment until a candidate version can read old partitions, produce the same declared outputs on a fixed fixture and explain any changes. Never deploy a dependency upgrade automatically just before a slate.

Keep tokens in a local credential store or a protected file outside the repository. Use [hosted secret bindings](https://developers.cloudflare.com/workers/configuration/secrets/) only for authorized hosting. Strip credentials from request URLs, headers, exception traces and test fixtures. Test redaction with a harmless marker. If a real secret is exposed, [revoke or rotate it first](https://docs.github.com/en/code-security/tutorials/remediate-leaked-secrets/remediating-a-leaked-secret), then address the copies. Keep collection credentials separate from any account capable of placing a wager.

A replacement feed needs a short overlap comparison when possible. Compare event coverage, identifiers, start-time meaning, update lag, market definitions, price rounding and corrections on matched observations. Keep a source-version boundary in all downstream tables. If overlap is impossible, begin a separate cohort. For example, a new team-score feed can restore a team model while the player workload model remains unavailable. Filling missing reliever usage with zero would make the bullpen look fully rested.

## The operating routine

Expose equivalent commands for checking health, collecting due batches, reconciling outcomes, replaying a frozen run and restoring a backup. Document the actual commands after implementation. Keep the default mode read-only with respect to external accounts.

- **Before a slate**, verify clock, schedule coverage, last good capture, available credits, disk headroom and the next due slot. Report degraded sources separately.
- **After a slate**, reconcile planned, attempted, timely, quarantined and missed slots. Track unfinished games and corrections. Generate a short local exception report with paths to the evidence.
- **Weekly**, restore a sample, check cost and retention projections, review documentation changes and run failure fixtures. A dead collector cannot report its own failure. Use an independent check of the last successful timestamp if an existing permitted host is available.
- **At a season boundary**, freeze the manifest, reconcile retrospective data against prospective records and retest identities, schedule formats and rule changes before reusing the system.

Leave a small local status file with the current host, last successful run, next due work, active source versions, open incidents and recovery command. Link it to an append-only experiment ledger identifying the hypothesis, parent run, data snapshot, model, outcome and decision for each attempt. The next session should be able to recover from the repository and permitted data alone.
