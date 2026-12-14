# H17 prospective player results

**December 13, 2026 · [Hosted handoff](hosting.md).** The Mac LaunchAgents were removed. The private cloud job now runs the original collection logic. Local checks read the old snapshot. Do not start another writer. The local setup below records the earlier configuration.

December 13, 2026. This is an input to local MLB research and paper grading. Decisions use earlier completed games whose records the system already received. The next day's box only resolves participation and outcomes for that game. Keep prospective observations separate from historical reconstructions.

## Coverage audit

Provider documentation describes potential coverage. A separate authenticated check below reports what was observed in the offseason. In-season delays and 2027 completeness remain unknown.

| Source | Coverage and cadence reported by the provider | Free access and limitations |
|---|---|---|
| [Baseball Data API](https://baseballapi.net/) | The [US coverage table](https://baseballapi.net/data/usa) lists MLB from 1897–2026, with 220,476 games across the archive. The site reports 220,467 boxes and 210,201 games with plays. Its rounded 2020s box and play coverage is 100% on 15,782 games. The 2026 total of 2,469 includes 40 postseason line scores. In-season checks for finals run every five minutes. | [Free key](https://baseballapi.net/pricing) via Google, no card. Yesterday, today and ahead only. All endpoints, 50 calls per UTC day, 10 per minute. A score update tells us little about when individual batting lines and PAs are available. |
| [FastballAPI](https://fastballapi.com/data) | Reports 27,987 games with MLB pitch data in 2015–26, about 98% through 2017, all from 2018. [Daily update around 10 UTC](https://fastballapi.com/docs/timing-and-rights), rechecks for about 36 hours, overwrites corrections. Current-season run values can change. | [Free key](https://fastballapi.com/pricing) starts with 500 credits, no card. [Terms](https://fastballapi.com/terms) specify a refill up to 500 on verified free accounts within about three days of each monthly signup anniversary. 60 calls/minute, dropping to 10 below 100 credits. Historical lookups also cost credits. |

I tested the [Baseball Data API schedule example](https://baseballapi.net/documentation/games) dated December 13. It uses a historical Rays name and a null UTC start for a postseason game, which is ineligible. The public [boxscore](https://baseballapi.net/documentation/boxscore) and [plays](https://baseballapi.net/documentation/plays) pages list fields but say sample responses are still being collected. The parser expects an identifiable player in the box or in matching plays. Its interpretation of starter and order fields needs confirmation in season. A missing start or unknown team must remain visible as a gap.

I tested the [Fastball game example](https://fastballapi.com/docs/get-game) and the first three [PA examples](https://fastballapi.com/docs/get-plate-appearances) for Philadelphia at Baltimore, June 15, 2024. The examples give a game total of 73 PAs and only excerpts of the underlying arrays. The box lacks doubles, triples and PA per batter. Compute these from the play sequence and reconcile other totals against the box. The short example correctly fails completeness. Fastball contact includes a trajectory and chart coordinates. Baseball Data API documents a nullable batted-ball class. Neither serves as measured exit velocity or launch angle in these endpoints. Preserve the source records locally. The H17 contact features use prior-season Statcast only.

### Authenticated checks on December 13, 2026

Both free keys were configured and worked. The following comparisons replayed only the locally cached responses, verified by SHA-256. No new calls were needed to compare them to the pinned 2024 Retrosheet ZIP and H17 player histories.

- Baseball Data API accepted one date query for December 12 during the offseason. The valid empty slate left 49 daily calls. This verifies authentication, the schedule response format and daily quota reporting. There were no games to check starter flags, names, batting totals, PA completeness or delivery delays.
- Fastball charged two credits for a dashboard demonstration and 17 for the research queries, leaving 481. A weekly schedule cost two credits, the game five and the PA log ten. The June 10–16, 2024 schedule had 94 rows. All 93 finals agreed with the Retrosheet date and ordered teams after mapping the Athletics to their 2024 code. One additional row was a postponement. Two finals on a later date shared the same matchup. These last two illustrate why settlement excludes ambiguous doubleheaders.
- For Philadelphia at Baltimore on June 15, all 20 Fastball batters matched a unique Retrosheet team and normalized name. All 18 starters, lineup positions, PA counts, hits, doubles, triples, home runs, walks, strikeouts, total bases and individual PA sequences of bases agreed across the records. All 73 PAs were accounted for. Both teams' bullpen batters faced agreed with the pitching file and H17 history, 20 combined. Retrosheet included six additional pitching-only rows with no batting slot and zero PAs. An absent line alone cannot establish whether a market participant started.
- Exactly 51 of the 73 PAs contained a trajectory and both chart coordinates. This example supplies no measured exit velocity or launch angle. It establishes that a complete historical game can be retrieved within the free budget. A single game chosen from a documentation example cannot establish broad coverage, future reliability or live update speed.

Reproduce the cached comparison locally with `PYTHONPATH=. .venv/bin/python -B data/local_checks/cached_playerfeed_audit.py`. This reads the four existing receipts without credentials. Do not rerun the acquisition probe for verification.

## Operating the feed

Use a dedicated free account at each service with no paid subscription, wallet or automatic top-up. Set `BASEBALL_API_KEY` and `FASTBALL_API_KEY` in the environment or keep each value in its own regular file in the Git-ignored `.secrets/` directory. Use `.secrets/baseball-api-key` and `.secrets/fastball-api-key`, with mode 0700 on the directory and 0600 on each file. Environment variables take precedence. When a local file is absent, the same filename under `~/.config/sports-ml/` remains supported. An invalid or unsafe local key stops that provider's lookup. Symlinks and hard-linked files are rejected. Requests use headers, fixed HTTPS service hosts and disabled redirects. Missing or unsafe key files disable only that source. Error reporting omits request headers and error bodies.

- Starting in March 2027, call `sportsml.playerfeed.refresh(now, targets)` after 10 UTC, before UTC midnight. Process yesterday's venue date for regular-season MLB. One slate request plus two requests per eligible game costs 31 calls on a 15-game slate. Prioritize sampled games. A second run after three hours can check the slate and sampled fixture for changes inside the narrow history window. A missed date cannot be freely backfilled at this provider.
- For still-unresolved sampled fixtures in the last 14 days, reuse a [Fastball weekly schedule](https://fastballapi.com/docs/get-games) for two credits. Revalidate the fixture and final in a five-credit game call, plus ten credits for PAs. One sampled game a day over 31 days and five schedule calls costs 475 credits. Failed calls, a sixth calendar week, retries, other users of the same key or a late refill reduce the margin. Fastball alone leaves major gaps in league-wide feature history.
- The local SQLite journal reserves costs before sending, counts even failed calls, paces both services at ten calls per 61 seconds, caps Baseball at 50 per UTC day and Fastball at 500 per rolling 31 days. It observes the [daily quota header](https://baseballapi.net/documentation/plans-and-limits) separately from the per-minute limit, respects lower reported credit balances and pauses on auth, transport or throttle failures. A 220-second request scheduling window and per-call socket timeouts protect later tasks. Avoid concurrent copies and keep the journal across restarts. External account activity and provider billing periods can still cause denials.
- Record successful and malformed response vintages in ignored `data/playerfeed/receipts.sqlite3` with local receipt times, request parameters, checksums, raw compressed bodies and links from normalized revisions. HTTP errors use fixed status codes. `games(as_of=...)` reads the latest valid revision available by that UTC instant per date and ordered team matchup. New revisions never change older reads. No retroactive publication times are inferred.
- Reject duplicate fixtures, explicit suspensions or resumptions, nonregular games, disputes, ties, short games, unknown or ambiguous identities, incomplete lineups, partial pages and inconsistent batting, pitching, out or PA totals. Keep missing bullpen BF masked. Match the paper schedule to the actual fixture and start before settlement. A final-only feed may hide prior interruptions or added doubleheaders. Keep unresolved records pending and revisit them against subsequent Retrosheet data. Conflicting validated grades from two providers are quarantined.

The returned status includes per-source spend reserved in this invocation, coverage counts, pending and quarantined sampled fixtures. A completed check does not establish a complete slate. On the first in-season run inspect the observed request statuses, missing fields and validated fraction against an independent schedule. Compare full batting lines, starter flags, order, walks, total bases and bullpen BF with the next Retrosheet release. Track selection effects separately if fallback games overrepresent certain teams or dates.

## Reuse and local checks

[Baseball Data API terms](https://baseballapi.net/terms) allow use in one's own projects and restrict bulk reproduction and redistribution. [Fastball terms](https://fastballapi.com/terms) permit storage, research and modeling with restrictions on standalone datasets and competing feeds. Keep raw records, keys and game-level outputs private. Publish aggregate research only. The services may share upstream data, so agreement alone cannot independently validate the source.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

Baseball Data API also credits the Chadwick Baseball Bureau Persons Register under ODC-By and Lahman season figures under CC BY-SA 3.0.

The local test suite uses synthetic full games, public example fields and mocked transport and clocks. Run it separately from the default reports.

```sh
.venv/bin/python -B -m unittest discover -s data/local_checks -p test_playerfeed.py
```

## Reconcile paper grades with a later Retrosheet vintage

After Retrosheet publishes its 2027 season CSV ZIP, retain the original ZIP in a private, versioned location. Record its source, retrieval time and SHA-256 at acquisition. Supply that previously recorded digest for this offline check. The hash establishes byte identity with the recorded file. It cannot authenticate its publisher on its own.

```sh
.venv/bin/python -m sportsml.study reconcile --archive data/study/raw/2027csvs.zip --sha256 "$RETRO_2027_SHA256"
```

The reader requires one copy each of `2027gameinfo.csv`, `2027teamstats.csv`, `2027batting.csv`, `2027allplayers.csv` and `2027plays.csv` at the root of the ZIP. It reads those members in place and makes no network calls. Restrict matching to regular-season games numbered zero with exactly one fixture per club on the date. Retrosheet's start time is local, so the reader leaves UTC start unset. Match to the prior paper decision by date, ordered teams and player ID. Missing, interrupted or ambiguous observations cannot certify a grade.

Check the winner, final score, pitching outs, nine starter slots and team batting totals against opposing pitching totals. Recount each batter's PA and hit types directly from the play log. Exclude any fixture with conflicting records. Each verified game digest incorporates the archive hash. Its receipt time is the UTC verification time. A later archive may supply corrected outcomes but must never alter an earlier forecast's inputs.

December 13, 2026. A local test substituted the pinned 2022 archive and season for the unreleased 2027 data. It accepted 2,281 of 2,430 regular games after excluding 138 doubleheader games, one suspension and ten games with fewer than 27 outs recorded by the home pitching staff. This is a format and eligibility check only. Run the checks independently with `.venv/bin/python -B -m unittest discover -s data/local_checks -p test_reconcile.py`.
