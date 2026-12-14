# Hosted collection and handoff

**December 13, 2026 · Private deployment.** The scheduled writer is [hosted.py](../hosted.py) on Modal. Neither macOS LaunchAgent remains installed. The old Mac databases and model files are historical copies. Commands reading them will go stale. No public endpoint, dashboard feed, wallet or trading interface was enabled.

## What now runs without a laptop

One [scheduled function](https://modal.com/docs/guide/cron) wakes every five minutes from 08:00 through 22:55 Eastern. It invokes the original scheduler with Python 3.13 and the locked packages. The [same 500-credit odds budget and random game draw](markets.md) apply. Both paper bundles and all versioned modules are unchanged. The exchange child starts separately at noon, 16:00, 18:00, 18:05, 18:50 and 21:00, with sports API keys removed from its environment. The main scheduler still handles team and player prices, lineup observations, player history, next-day grading, internal recovery copies and checks. It will skip windows that have passed. The [P04 monitor](h23.md) runs at 10:05, 18:05 and 22:05 on the current database.

The function uses one container at a time, no application retries and a 228-second timeout. A [conditional dictionary write](https://modal.com/docs/reference/modal.Dict) reserves the UTC minute. The SQLite and file reservations still apply inside each process. A duplicate invocation at that minute exits. Crashes, long cold starts, unavailable providers or a deployment during a live write can still cost a sample. Do not run a second writer or install another timer.

Private [Modal Secrets](https://modal.com/docs/guide/secrets) supply four provider variables. The deployment includes Python code, locked dependencies and required protocols. The private [Volume](https://modal.com/docs/guide/volumes) holds the prospective data tree separately. It is reloaded before collection and committed on exit. No key belongs in a source file, shell argument, status report or uploaded project directory. The model bundles contain serialized Python objects. Keep write access restricted to the account owner.

## Verification and limits

The migration checked 177 files against SHA-256 and verified the original P02 and P03 signatures, loaded all three serialized models, exercised SQLite writes and integrity on the remote volume, verified all four secret values using a one-time challenge, and ran the Linux monitor subprocess. The zero-credit discovery check returned HTTP 200, inactive MLB, 498 remaining. Both previous jobs were unloaded and their startup files removed. The 19:05 Eastern scheduled run began 4.9 seconds into the minute, returned zero and persisted its idle status. This checks the control path. In-season coverage, timing, exchange connectivity and label speed still require observation.

The new no-card workspace showed **$1 per month of included usage and a $1 usage limit**. No payment method was added. The general [price list](https://modal.com/pricing) advertises higher free credits. Use the workspace's actual [limits](https://modal.com/docs/guide/budgets). Do not raise them. The schedule has at most 5,580 wakes per 31 days. At the published CPU and memory rates, an illustrative five billable seconds per wake at one core and one GiB totals about $0.43 before storage, egress and heavier jobs. This is a scenario, not measured billing. Volume storage costs $0.09 per GiB-month at handoff. Unbounded growth or longer runs can exhaust the allowance and interrupt collection. Keep the private archive, inspect usage, and arrange an independent verified export before any pruning. Recovery copies on the same volume share the host's failure risk.

## Operating the service

In the authenticated Modal dashboard, look under Apps for `sportsml-collector`, and Storage for `sportsml-observations`. The latest wake is in `host.json` and each wake in `host/YYYY-MM-DD/HHMM.json` with Eastern dates and UTC filenames. Check `status.json` for odds diagnostics, `p04.json` for the online analysis, and `exchanges/` for exchange-specific reports. A successful idle wake alone cannot show that the evening requests succeeded. Check missing slots, stale timestamps, model errors and remaining usage. The workspace has no dependency on a local token once deployed.

For a read-only check from a trusted admin environment with an authenticated Modal session, use the following commands from the project root. No background client is needed.

```sh
uvx --from modal==1.7.0 modal app logs sportsml-collector --tail 15
uvx --from modal==1.7.0 modal volume get sportsml-observations /host.json -
```

For recovery, stop the deployed app and confirm no task remains before copying any database. Preserve the original volume. A fresh empty deployment can be initialized once from a verified, quiescent copy using [seed_host.py](../seed_host.py) with a newly authenticated CLI and owner-only keys. It refuses to overwrite a populated volume. Run `uv run --locked --no-sync --with modal==1.7.0 python seed_host.py` only against an empty precreated v2 volume, then `uv run --locked --no-sync --with modal==1.7.0 modal run hosted.py::check` before first scheduling. For a verified handoff use `uv run --locked --no-sync --with modal==1.7.0 modal deploy hosted.py`. An existing deployment uses its current volume. Never reseed it with an earlier laptop snapshot. A Git push does not update the cloud job.
