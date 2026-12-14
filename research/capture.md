# MLB collection before the cloud handoff

**December 13, 2026 · [Hosted handoff](hosting.md).** The Mac LaunchAgents were removed. The private cloud job now runs the original collection logic. Local checks read the old snapshot. Do not start another writer. The local setup below records the earlier configuration.

**Configured December 13, 2026.** The Odds API Starter signup succeeded. The authenticated sports check returned HTTP 200, reported MLB inactive, and showed 498 of 500 credits remaining after the two initial feed checks. There is no live MLB board yet. The MLB-only user LaunchAgent was loaded, manually started and exited successfully outside a collection window. The first in-season response and behavior through sleep remain unverified.

## Check status

```sh
.venv/bin/python -m sportsml.capture status
launchctl print "gui/$(id -u)/local.sports-ml.mlb" | grep -E 'runs =|last exit code|state ='
.venv/bin/python -m sportsml.coverage mlb
.venv/bin/python -m sportsml.schedule report mlb
.venv/bin/python -m sportsml.shadow
```

A waiting LaunchAgent normally shows “not running” between wakeups. Check its last exit and the latest receipt. The job wakes on five-minute boundaries while the user is logged in and checks the time in America/New_York. The primary windows are **6:00, 6:05 and 6:50 PM Eastern**. Beginning December 14, a version 2 draw can also schedule one total-bases check from 6:55 through 7:55 PM Eastern on the existing five-minute wakeups. No new LaunchAgent or plist edit is needed. See the [draw and timing rules](markets.md#sportsbook-coverage). Each window lasts one minute. The job never backdates a missed observation. A sleeping or powered-off laptop can miss windows. The status check reports missed slots over the preceding 24 hours after the first scheduled attempt. The [coverage diagnostic](replay.md) uses actual scheduled receipts for games starting between 7 and 8 PM Eastern. The collector keeps all returned future games.

`key_file_present` checks file metadata without reading the key. `key_set` checks only the environment. On a due slot or manual read the scheduler uses `ODDS_API_KEY` if present, then `.secrets/odds-api-key` in this checkout. If the local file is absent it checks `~/.config/sports-ml/odds-api-key`. Invalid or unsafe local entries stop lookup. Keep the Git-ignored `.secrets/` directory owner-only (mode 0700), with one key per regular file (mode 0600). Symlinks and hard-linked files are rejected. Nothing in the plist contains the key. Environment files are ignored by Git and never loaded automatically.

To request one immediate MLB read outside the normal cadence, use `.venv/bin/python -m sportsml.schedule once mlb`. Manual reads count toward the monthly cap and share the same one-attempt-per-minute limit. An inactive sport returns `offseason` after the free status check. A missing or unsafe key file fails before reservation. HTTP 400–403, unexpected quota, credential echo or schema errors pause scheduling. Resolve the issue and run a successful manual read in a new minute to resume. An interrupted reservation remains spent. A depleted reserve pauses until the next UTC month.

The [prospective forecast comparison](prospective.md) starts at the 6 PM scheduled observation. The 6:50 PM job can retrieve subsequent final scores for the preceding three dates. It also runs a [backup and restore check](health.md). A separate late backup follows a scheduled near-start check. Scheduled reports update `data/status.json`. The first five-minute wakeup between 10:00 AM and 4:55 PM Eastern reserves that day's independent player-data maintenance in `data/paper-maintenance/`. A missed morning can catch up that afternoon. A crash leaves the dated reservation in place. Maintenance never repeats an odds read. A failed paper-model call is reported separately from odds health. The earlier coverage command reconstructs panels from stored quotes and can include observations that never produced a timely frozen forecast. Use the shadow command for the prospective study.

## Budget and interpretation

[The Odds API Starter](https://the-odds-api.com/) lists 500 monthly credits. [V4 documentation](https://the-odds-api.com/liveapi/guides/v4/) describes authentication, free sport discovery and billing. The discovery response must show a 500-credit plan with at least 28 credits left for a primary request. The separate near-start probe requires at least 26 credits and the remaining protected schedule before requesting prices. The primary ten-book snapshot requests moneylines, spreads and totals in one call. This part costs up to 279 credits per 31 days. Including extra books, player props and scores, the [full schedule](markets.md) costs at most 465 credits per 31 days. Other consumers of the same key can affect the balance. Keep the database in place to preserve reservations. No paid fallback, redirects or retries.

The [provider terms](https://the-odds-api.com/terms-and-conditions.html) and [privacy policy](https://the-odds-api.com/privacy.html) apply. Keep receipts private. The append-only raw response and SHA-256 digest reside in `receipts`, requests in `attempts`, moneylines in `pairs`, and two-sided spreads and totals in `lines`. Back up `data/capture.sqlite3` using SQLite backup. Use the MLB filter on any query of the original tables. A separate historical connectivity receipt is excluded from MLB views and metrics.

The `boards` view joins all three pairs on the same receipt, event, teams, schedule and book. The spread is signed from the home perspective. Totals pair over and under at the same line. Each market can have a different update time. The parser requires both outcomes, a book on the primary ten-book panel, and provider timestamps within 300 seconds of receipt. It rejects future timestamps and starts within two minutes. Market updates can fall back to book-level times. The actual time a customer could have acted is unobserved. The collector never submits wagers.

```sh
sqlite3 -readonly -header -column data/capture.sqlite3 \
  "SELECT received,book,home,away,home_decimal,away_decimal,home_handicap,home_cover,away_cover,total,over_price,under_price FROM boards ORDER BY received DESC LIMIT 8"
```

## Supplemental observations

For version 2 player quotes, `prop_reads` reserves each scheduled role before any supplementary request. `prop_receipts` keeps response bytes and metadata, `prop_index` stores the replayable parse including availability and `prop_observer` records calls to the prospective model. The collector hands valid, timely snapshots to the model immediately, including a valid empty response. It never recreates a missing prospective forecast during recovery. Read `prop_quotes` for paired prices. The new tables are append-only and reference the original draw. Earlier tables remain in place.

After each due minute's collection, the scheduler runs an offline transaction that adds only missing successful supplemental receipts. It catches up after interrupted indexing without repeating the network call. `extra_reads` and `extra_receipts` hold the request and response, `extra_index` records parser counts even for an empty result and `extra_pairs` stores each accepted contract once per receipt. The [MLB timeline](markets.md#reading-the-mlb-timeline) combines these with the original primary pairs and lines. The [health report](health.md) replays both panels and surfaces discrepancies. No extra API quota is needed for normalization.

Use `.venv/bin/python -m sportsml.extra` for read-only inspection. After restoring an older database or an interrupted parse, `.venv/bin/python -m sportsml.extra --sync` installs missing tables and views and indexes pending receipts offline. It never replaces a previous parse. Preserve a copy first when investigating an integrity failure. On December 13 the migration ran on a trial copy and then the local database, preserving every original attempt, receipt, moneyline and line row. There were no eligible MLB pairs to backfill.

## Pause and resume

Use `launchctl bootout "gui/$(id -u)/local.sports-ml.mlb"` to unload. Move the plist out of `~/Library/LaunchAgents` to keep it from loading on the next login. To resume after restoring the plist, run `launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/local.sports-ml.mlb.plist"`. If the project or interpreter moves, regenerate the file with `.venv/bin/python -m sportsml.schedule plist mlb` and lint it with `plutil` before loading. See Apple's [agent documentation](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html) and [scheduling behavior](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/ScheduledJobs.html).
