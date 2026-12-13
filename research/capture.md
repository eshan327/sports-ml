# MLB collection on this Mac

**Configured December 13, 2026.** The Odds API Starter signup succeeded. The authenticated sports check returned HTTP 200, reported MLB inactive, and showed 498 of 500 credits remaining after the two initial feed checks. There is no live MLB board yet. The MLB-only user LaunchAgent was loaded, manually started and exited successfully outside a collection window. The first in-season response and behavior through sleep remain unverified.

## Check status

```sh
.venv/bin/python -m sportsml.capture status
launchctl print "gui/$(id -u)/local.sports-ml.mlb" | grep -E 'runs =|last exit code|state ='
.venv/bin/python -m sportsml.coverage mlb
```

A waiting LaunchAgent normally shows “not running” between wakeups. Check its last exit and the latest receipt. The job wakes on five-minute boundaries while the user is logged in and checks the time in America/New_York. Only **6:00, 6:05 and 6:50 PM Eastern** trigger requests. Each window lasts one minute. The job never backdates a missed observation. A sleeping or powered-off laptop can miss windows. The status check reports missed slots over the preceding 24 hours after the first scheduled attempt. The [coverage diagnostic](replay.md) uses actual scheduled receipts for games starting between 7 and 8 PM Eastern. The collector keeps all returned future games.

`key_file_present` checks for a private file. `key_set` checks only the environment, so false is expected with file-based setup. The scheduler reads `~/.config/sports-ml/odds-api-key` only at a due slot or when manually invoked. This user-owned regular file must have mode 0600 and stay outside the repository. The process variable `ODDS_API_KEY` takes priority. Nothing in the plist contains the key.

To request one immediate MLB read outside the normal cadence, use `.venv/bin/python -m sportsml.schedule once mlb`. Manual reads count toward the monthly cap and share the same one-attempt-per-minute limit. An inactive sport returns `offseason` after the free status check. A missing or unsafe key file fails before reservation. HTTP 400–403, unexpected quota, credential echo or schema errors pause scheduling. Resolve the issue and run a successful manual read in a new minute to resume. An interrupted reservation remains spent. A depleted reserve pauses until the next UTC month.

## Budget and interpretation

[The Odds API Starter](https://the-odds-api.com/) lists 500 monthly credits. [V4 documentation](https://the-odds-api.com/liveapi/guides/v4/) describes authentication, free sport discovery and billing. The discovery response must show a 500-credit plan with at least 28 credits left. A US snapshot requests moneylines, spreads and totals in one call. At most three credits per slot means 279 for 31 days, or 300 at the local 100-attempt cap including manual reads. Other consumers of the same key can affect the balance. Keep the database in place to preserve reservations. No paid fallback, redirects or retries.

The [provider terms](https://the-odds-api.com/terms-and-conditions.html) and [privacy policy](https://the-odds-api.com/privacy.html) apply. Keep receipts private. The append-only raw response and SHA-256 digest reside in `receipts`, requests in `attempts`, moneylines in `pairs`, and two-sided spreads and totals in `lines`. Back up `data/capture.sqlite3` using SQLite backup. Use the MLB filter on any query of the original tables. A separate historical connectivity receipt is excluded from MLB views and metrics.

The `boards` view joins all three pairs on the same receipt, event, teams, schedule and book. The spread is signed from the home perspective. Totals pair over and under at the same line. Each market can have a different update time. The parser requires both outcomes, one of DraftKings, FanDuel, BetMGM and BetRivers, and provider timestamps within 300 seconds of receipt. It rejects future timestamps and starts within two minutes. Market updates can fall back to book-level times. The actual time a customer could have acted is unobserved. The collector never submits wagers.

```sh
sqlite3 -readonly -header -column data/capture.sqlite3 \
  "SELECT received,book,home,away,home_decimal,away_decimal,home_handicap,home_cover,away_cover,total,over_price,under_price FROM boards ORDER BY received DESC LIMIT 8"
```

## Pause and resume

Use `launchctl bootout "gui/$(id -u)/local.sports-ml.mlb"` to unload. Move the plist out of `~/Library/LaunchAgents` to keep it from loading on the next login. To resume after restoring the plist, run `launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/local.sports-ml.mlb.plist"`. If the project or interpreter moves, regenerate the file with `.venv/bin/python -m sportsml.schedule plist mlb` and lint it with `plutil` before loading. See Apple's [agent documentation](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html) and [scheduling behavior](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/ScheduledJobs.html).
