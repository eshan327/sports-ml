# Prospective price collection

**Pilot status on 2026-12-13** — Tested with fabricated responses and a temporary database. No key was configured, no live observation was obtained, and no scheduler was installed. A prospective sample starts at first receipt. Earlier prices remain unknown.

## First run

From the repository root use Python 3.11+ with a system time zone database. The collector needs only the standard library.

```sh
python3 -m sportsml.capture status
python3 -m unittest tests.test_capture
```

For a live run, set `ODDS_API_KEY` in the process environment from a private local secret store. Keep it out of command arguments, the repository, chat, logs and scheduler configuration. Use one machine and one database for all captures. The following commands send authenticated reads. Select one sport at a time for the pilot.

```sh
python3 -m sportsml.capture once nba
python3 -m sportsml.capture once mlb
```

NBA tests transport, coverage, timing and data quality during the baseball offseason. Keep its observations separate. The `sport` column is required in every analysis filter.

## Operating without a chat

An optional scheduler can wake the command below once a minute. Use absolute paths to Python and the working directory and inject the credential at runtime. The collector computes due times in America/New_York regardless of host zone. Replace `nba` with `mlb` for baseball.

```sh
python3 -m sportsml.capture tick nba
```

The three daily windows begin at **18:00, 18:05 and 18:50 Eastern**, each open for one minute. For starts near 19:00 this permits a preliminary signal, a delayed comparison and a later reference. Measure elapsed time from actual receipts. Other start times have different horizons. A wake outside these minutes produces `not_due` without a request. Neither a missed slot nor a failed attempt is retried. Manual `once` and scheduled `tick` share the same slot per sport and UTC minute.

The offline `status` command reports the latest attempt, last usable receipt, counts by state, remaining slots and next planned time. After the first scheduled attempt it also lists absent slots over the last 24 hours. Check it independently of the scheduler. A missing key or dead scheduler can leave no row. An `unfinished` row indicates a running worker or interrupted capture. Treat its cost as spent. Inspect HTTP status and quota metadata after errors. Pause the scheduler on repeated failures, verify authentication and the provider's schema and plan, then try a single manual read. An empty or unusable slate returns `no_pairs` and a nonzero exit. Check the rejection counts before treating it as a service outage.

## Access and budget

Reviewed 2026-12-13. [The Odds API Starter](https://the-odds-api.com/) lists 500 monthly credits and excludes historical odds. [V4 documentation](https://the-odds-api.com/liveapi/guides/v4/) describes header authentication, free sport discovery, the price endpoint and usage headers. The [FAQ](https://the-odds-api.com/manage/faqs.html) says balances reset on the first day of the month. [Provider terms](https://the-odds-api.com/terms-and-conditions.html) permit storage and research and restrict standalone redistribution. Keep the database private.

- Each attempt reserves one slot durably **before** network access. A free sports lookup checks the active sport, zero discovery cost, 500-credit plan total and more than 25 remaining credits. Unexpected usage headers block the odds read or quarantine the response. The reserve reflects the latest provider reading. Concurrent consumers of the same key can change it.
- One US region and one decimal `h2h` market cost at most one credit under published pricing. Each sport has 100 attempts per UTC calendar month including failures, empty responses and manual runs. Three scheduled reads per day use at most 93 per sport. This leaves room for seven manual attempts even in a 31-day month. The cap depends on preserving this database. Never delete it to recover from a missed slot.
- Requests go directly over HTTPS with the key in the header. No redirects or retries. Only status and numeric usage headers are retained from errors. A detected literal credential echo disqualifies the body from storage. No personal wagering access, settlement rules, size, acceptance or profitability can be inferred from these observations.

## Audit a receipt

`data/capture.sqlite3` holds reservations in `attempts`, HTTP metadata and append-only raw odds responses in `receipts`, and accepted pairs in `pairs`. A SHA-256 digest covers the exact retained body. Back up the whole database using SQLite's backup facility. Use the read-only view query below to inspect normalized rows.

```sh
sqlite3 -readonly -header -column data/capture.sqlite3 \
  "SELECT received, event, scheduled, book, home, home_decimal, away, away_decimal, age_seconds
   FROM quotes WHERE sport='mlb' ORDER BY received DESC LIMIT 8"
```

The receipt time is local UTC at completion of the response. The provider's update time may be market-level or book-level. Check `update_level` before interpreting `age_seconds`. These are distinct from a customer's observation or a last tradable price. The parser allows DraftKings, FanDuel, BetMGM and BetRivers, requires both named outcomes at once, rejects duplicate identities and ignores unrelated markets. It excludes quotes older than 300 seconds, updates from the future and scheduled starts at most two minutes away. These are pilot filters. Scheduled starts can change and do not prove actual pregame status. Raw data allows later sensitivity checks. A missing pair has unknown availability until the next observed pair. Never forward-fill through an outage.

## Optional scheduler for this Mac

The scheduler wraps `capture tick` with silent idle checks and a per-sport pause after HTTP 400–403, unexpected quota headers, a credential echo or a schema error. A depleted reserve pauses the sport through the current UTC month. Inspect `python3 -m sportsml.capture status`, resolve the cause, and use a manual `capture once` in a new minute to establish a healthy latest attempt. A timeout leaves the next distinct slot eligible.

For a foreground run with `ODDS_API_KEY` in the environment, use the command below. Stop with Control-C.

```sh
python3 -m sportsml.schedule run nba
```

For unattended use, the scheduler can load the key from `~/.config/sports-ml/odds-api-key` when the environment variable is absent. Store only the alphanumeric key in this user-owned regular file outside the repository, with permissions exactly `0600` in a private directory. The helper opens the file only during a due minute, refuses symlinks, and clears its environment override after capture. The offline status field `key_set` checks only the caller's environment.

Generate and lint a launchd configuration **without loading it**. Substitute `mlb` throughout for baseball. The generated configuration pins the current Python executable and repository path. Render it again after moving either.

```sh
python3 -m sportsml.schedule plist nba | plutil -lint -
```

The following optional commands activate a per-user job. Run them only after configuring the private file and deciding to collect. The launchd job checks every five minutes and never writes an idle log. A [user agent](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html) runs while logged in. A [delayed wake](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/ScheduledJobs.html) outside the collection minute cannot recover missed prices.

```sh
mkdir -p "$HOME/Library/LaunchAgents"
job="$HOME/Library/LaunchAgents/local.sports-ml.nba.plist"
python3 -m sportsml.schedule plist nba > "$job" && plutil -lint "$job" && launchctl bootstrap "gui/$(id -u)" "$job"
launchctl print "gui/$(id -u)/local.sports-ml.nba"
```

To stop the job, run `launchctl bootout "gui/$(id -u)/local.sports-ml.nba"` and move the generated plist out of `~/Library/LaunchAgents` before the next login. Inspect the capture status after a due time. An absent or unsafe key file fails before a database reservation and leaves no attempt. Both sport configurations passed `plutil -lint` here. Loading, wake behavior and live credentials remain untested.
