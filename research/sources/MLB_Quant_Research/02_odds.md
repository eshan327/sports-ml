# 02 · Free sportsbook price histories and forward collection

*Source review, December 13, 2026. The evidence here comes from data dictionaries, file listings, public previews, archive releases and API documentation. I did not run authenticated calls, audit entire archives or test whether a price could be accepted.*

## Which evidence fits the question?

Two particularly useful MLB sources are the **SmartStake mainline and lineup files**. The former tests how book prices change around each other. The latter lets you study a specific information event with a recorded publication time. A larger historical benchmark is available through the Kaggle collection below. Use the free OddsPapi archive to investigate additional dates, and record live observations through The Odds API when the season resumes. During the MLB offseason the historical work can proceed immediately. If a forward collector needs testing now, use a currently covered sport in an isolated trial and keep it out of the baseball sample.

One test is whether a move at several other books predicts a change at the target book, after accounting for its price and time until first pitch. The harder question is whether a price that survives a delay still compensates for the sportsbook margin. The target can move exactly as predicted while offering negative expected return both before and after.

| Research question | First source at $0 | Boundary on the claim |
|---|---|---|
| Can a stale price be distinguished from a removed quote? | SmartStake MLB mainlines | Deletion and inferred suspension flags, no customer acceptance records |
| What happens to props around a lineup post? | SmartStake MLB lineup reactions | Time of a particular post, potentially later than first public news |
| Can I compare the forecast with many years of market prices? | Archangel0x01 and the older Pinnacle archive | Different coverage and quote definitions |
| Can I reconstruct pregame changes across additional books and dates? | OddsPapi settled history | Provider time, missing markets and book availability require auditing |
| Can I reproduce the observation in a forward feed? | The Odds API | A slowly refreshed aggregate cannot validate a seconds-long discrepancy |
| Could someone actually transact? | Separate availability audit | Historical data cannot prove account-specific acceptance or size |

## Free downloadable MLB histories

### SmartStake’s three overlapping samples

These releases are labeled [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit SmartStake, link the exact dataset and license, record the revision and identify transformations. Save a local manifest with row counts, schema and checksums. Each release mixes product types. Explicitly allowlist conventional sportsbooks for this analysis. A price on a pick’em product with bundled payout rules cannot be evaluated as a single two-sided wager.

**[MLB Mainline Odds](https://huggingface.co/datasets/SmartStake/mlb-mainlines)** covers 565 game IDs scheduled June 30 through August 7, 2026, including the All-Star Game. The publisher reports about 150 million pregame rows across 67 sources. The [publisher profile](https://huggingface.co/SmartStake) lists the files alongside the other sports. A prior outage extended into June 30, so early observations are truncated. Begin with one date partition such as `game_date=2026-07-10`. The partition uses US Eastern game dates, while `ts` and `start_time` are UTC.

- Start with `market=moneyline`, home and away sides, full game, no alternate lines. Keep first-inning and first-five-inning products separate. Full-game totals and run lines can follow once the time logic is reliable.
- Reconstruct each book and side in order of `ts`. Carry a valid quote until a later change, suspension, deletion or a declared staleness cutoff. Preserve `is_deleted` rows even when price is null. Preserve `is_suspended` as a state change. The publisher infers it from odds of 1.02 or below, so test extreme favorites separately. An inferred suspension does not establish all actual outages.
- Require both sides active at a common instant to estimate fair probabilities. Treat `max_bet_size` as optional feed metadata. No missing limit should imply unlimited size. The millisecond timestamp refers to recording precision. Polling intervals, batching and provider delays can still distort the order of observations.
- Count unique games, game days and independent price moves. Sampling every second can turn one frozen offer into dozens of statistically dependent rows. For an initial audit, allow one signal in each direction per game and target book, then check a stricter one-per-game sample.

**[MLB Lineup Reactions](https://huggingface.co/datasets/SmartStake/mlb-lineup-reactions)** contains roughly 85 million rows covering 2,456 Underdog MLB lineup posts with prices between March 25 and July 17, 2026. The window runs from five minutes before to twenty minutes after each post. May 26 and June 20–29 are missing due to collection outages. The [file listing](https://huggingface.co/datasets/SmartStake/mlb-lineup-reactions/tree/main) partitions by month. The card describes 73 sources, player ID, `tweet_ts`, `offset_sec`, `engine`, alternative-line and suspension flags. This release includes both teams’ props in each event window.

A defensible initial replication uses only one statistic, such as batter total bases, and one main threshold. Group by lineup post and player. Compute the change in a no-vig reference price between the last eligible paired observation before the post and fixed times afterward. Treat the post as an observation timestamp. If a book moved beforehand, include that fact in the results. Earlier reports or direct team announcements may explain it. The [publisher’s study](https://www.smartstake.app/learn/mlb-lineup-drops) is a source of hypotheses. Exposure to those published findings makes an independent later sample especially important.

Retain windows without any moves in the denominator. A median reaction time conditional on repricing can conceal a large unresponsive group. Reconstruct status per book before grouping brands by `engine`. If two lineup posts overlap, mark the second event, censor the first window there or exclude overlaps in a sensitivity test. The same quote can occur in both windows. Split and resample by game or date. The schema identifies the team announcing a lineup. To test the surprise from moving a hitter up two batting slots, you also need a pre-post expected order and the actual announced order. The price file alone does not supply those facts.

**[MLB Player Prop Odds and Results](https://huggingface.co/datasets/SmartStake/mlb-player-props)** provides about 621 million rows across [March–July partitions](https://huggingface.co/datasets/SmartStake/mlb-player-props/tree/main). The [README](https://huggingface.co/datasets/SmartStake/mlb-player-props/blob/main/README.md) dates the odds from late March to early July 2026. March through June include grading where available. July lacks grades. Quotes are minute-level and may skip minutes. The preview shows repeated identical prices at distinct times. Deduplicate according to the research question and preserve elapsed time. The card lists total bases, hits, RBIs, home runs, strikeouts and batting walks. Verify whether a strikeout market concerns the batter or pitcher using player role and observed statistics before linking it to a pitching model.

Use the actual statistic in `result` to grade at the entry threshold. A null `won` can indicate a push or an ungraded or void selection. A null `result` cannot safely be replaced with zero. The two prop archives overlap for several months, but the player-props file’s published grading window overlaps the mainline archive for at most June 30. Obtain an independent outcome source for July and August. Verify that provider IDs match empirically between files by matching players, games and start times. Never infer sample size from record count.

### Longer history and independent cross-checks

| Source | What the publisher provides | Recommended use and important limitation |
|---|---|---|
| [Archangel0x01, MLB Sportsbook Odds and Results](https://www.kaggle.com/archangel0x01/mlb-sportsbook-odds-and-results) | The indexed data card describes 20,708 games from March 2018 through October 2026, 551,771 book-price rows and 361,155 pregame updates. It lists MIT and CSV/Parquet files. | Join `games`, `bookmaker_odds` and `line_history` through `game_id`. History describes a **consensus** path. Distinguish opening, closing and last-listed by `price_type`. Exclude `home_record_after`, `away_record_after`, attendance and final scores from predictors. Confirm current files and permissions after download. I could read the indexed card, without inspecting the raw archive. |
| [Arnav Saraogi’s GitHub release](https://github.com/ArnavSaraogi/mlb-odds-scraper/releases/tag/dataset) | The release describes a 76 MB JSON archive covering April 1, 2021 through August 16, 2025 and six books. The [README](https://github.com/ArnavSaraogi/mlb-odds-scraper) starts coverage in March and shows `openingLine` and `currentLine`. | Inspect the available release and verify permissions. No new scraping is necessary. The example has a game time but lacks a per-price timestamp. Treat `currentLine` as an unverified closing proxy. Check the first actual date and filter spring training. |
| [Pinnacle’s 2016 sample on CRAN](https://cran.r-project.org/web/packages/pinnacle.data/index.html) | The GPL-3 package includes `MLB2016`. The [field guide](https://cran.r-project.org/web/packages/pinnacle.data/pinnacle.data.pdf) and [worked examples](https://github.com/marcoblume/pinnacle.data) describe UTC event and quote times, starters, doubleheaders and nested `Lines`, with American prices for moneylines, spreads and totals. | Separate `EnteredDateTimeUTC` from `EventDateTimeUTC`. Validate the cutoff within each game. Useful for a one-book historical replication. A decade-old market cannot establish current cross-book execution. |
| [Minmaxxxer, MLB 2025](https://huggingface.co/datasets/minmaxxxer/mlb-closing-odds-2025) | CC BY 4.0 with 2,477 reported games, including 47 postseason games. The preview includes opening and closing home win probabilities and run-line and total outcomes. | Use as a calibration benchmark. A fair price derived by removing margin is unsuitable as a simulated sportsbook payout. |
| [PropLine graded sample](https://huggingface.co/datasets/propline/graded-player-props-sample/blob/main/README.md) | CC BY 4.0 with 14 days of pitcher strikeouts, batter hits and total bases, opening and closing price/time fields, and result fields. | Filter conventional books and paired thresholds. Audit changes in line between first and last observation. This sample is short but explicitly labels pitcher strikeouts. |
| [SharpAPI snapshots](https://sharpapi.io/datasets) | CC BY 4.0 with 3,673 same-day MLB rows. Includes `event_start_time`, `timestamp`, `is_live`, selection and price columns. | Test conversions, market keys and matching. No evidence of a price trajectory, repeated profitability or prospective availability. |

### Multi-sport alternatives

[The Odds Gap’s free week](https://theoddsgap.com/data/answers/free-historical-odds-data) includes multiple sports for October 19–25, 2026. Its [file list](https://huggingface.co/datasets/theoddsgap/us-sports-betting-odds-sample-week/tree/main) and [dictionary](https://huggingface.co/datasets/theoddsgap/us-sports-betting-odds-sample-week/blob/main/data_dictionary.md) document UTC scans, American prices and summary fields. Choose available leagues after inventorying actual rows. The [card](https://huggingface.co/datasets/theoddsgap/us-sports-betting-odds-sample-week) specifies CC BY-NC 4.0. The summary’s best initial price conditional on the eventual closing line leaks future information if used for entry selection.


For an American football replication, [SmartStake NFL mainlines](https://huggingface.co/datasets/SmartStake/nfl-mainlines) reports 120 games. The [larger update archive](https://huggingface.co/datasets/SmartStake/nfl-odds-ticks-2026) includes prices on games still ahead at the time of collection. Count settled events separately. Choose one primary sport and horizon before model selection. Use untouched dates for replication.

## Extending the pregame sample

### OddsPapi

The [historical endpoint](https://oddspapi.io/docs/get-historical-odds) documents coverage from January 2026, a maximum of three bookmaker slugs per call, and free access for settled fixtures with `statusId=2`. The [free plan](https://oddspapi.io/us/pricing) has 250 metered requests per month. The endpoint documentation and [FAQ](https://oddspapi.io/us/faq) say historical requests do **not** consume that allowance. [Fixture discovery](https://oddspapi.io/docs/get-fixtures) costs one per call. The FAQ places live odds and player props on custom plans. A historical schema with a player field gives no assurance of free access to props. Verify key entitlements before expanding.

The provider’s [MLB page](https://oddspapi.io/sports/baseball/mlb) uses sport 13 and tournament 109. A [worked example](https://oddspapi.io/blog/mlb-first-five-innings-odds-api/) identifies Reds–Dodgers fixture `id1300010963303281`. Confirm the status and identifiers using the live catalog. Market 131 covers a full-game winner with extra innings. In the [market comparison](https://oddspapi.io/blog/moneyline-odds-api/), 133 has a regulation draw outcome. Two-way first five innings (131256) and three-way first five (131258) differ at ties. Resolve outcomes by meaning and period. Two exposed outcomes on an incomplete three-way board can resemble a low-margin two-way quote. Treat them as missing.

A proposed backfill proceeds as follows.

1. Discover finished fixtures in weekly windows using `/v4/fixtures`, with a tournament filter and explicit date bounds. Verify coverage against a schedule before filtering on price availability. Keep the scheduled start, any recorded actual start, participants and status. Save cancelled and moved games in the coverage audit. A latest schedule can hide an earlier rescheduling.
2. Start with ten finished games across several dates. Request `/v4/historical-odds` by fixture ID with one group of three books. Preserve inactive entries. Check both sides, the count of distinct changes, first and last times, apparent delays, suspended periods and missing books. Reconcile one game by hand. The [provider’s historical guide](https://oddspapi.io/blog/historical-odds-api/) describes an optional single-outcome filter. Using it for both sides takes two calls. Requesting the full fixture can be more convenient if bandwidth permits.
3. The documented response nests `bookmakers → markets → outcomes → players → array of changes`. The non-player key is commonly `"0"`. Keep the original path, `createdAt`, `price`, `active`, and any `limit`. The sample payload shows changes in reverse chronological order. Sort by parsed UTC time and preserve the original order for auditing tied timestamps. If the ordering of conflicting updates cannot be established, mark the state ambiguous until a later unambiguous update.
4. At a decision time, take the latest event **including deactivations** for each side before the cutoff. If that event is inactive, the side is unavailable. Filtering out inactive rows before the lookup can resurrect a suspended quote. The same principle applies when constructing the final pregame mark. Align both sides at one time and check that their market definitions agree.
5. Exclude any in-play state. In the historical pilot use an explicit margin before the earlier of scheduled and observed start when both are known. Treat actual start as a retrospective contamination check. Forward decisions should use the schedule and status known at that time. If status or schedule revisions are ambiguous, report the case separately.

The endpoint page currently specifies a three-second wait, including conditional requests. The [worked guide](https://oddspapi.io/blog/historical-odds-api/) mentions five seconds. A conservative collector can leave at least five seconds, honor any longer server delay, and distinguish cooldowns from quota errors using the [error reference](https://oddspapi.io/docs/errors). For example, 1,000 games and six books require 2,000 calls without outcome filters, about 2 hours 47 minutes of spacing alone at five seconds. Start much smaller. Cache permitted responses and record failures. A complete one-year history for any given book remains an empirical question.

The [service terms](https://oddspapi.io/us/legal/terms) restrict standalone redistribution and key sharing. Keep raw data private. `createdAt` dates the provider record. No observed historical field measures the time a prospective client would have received it. Book-level timestamps, a displayed limit and recorded prices cannot establish personal capacity.

## A free forward sample with a hard monthly ceiling

### The Odds API

The [Starter plan](https://the-odds-api.com/) currently provides 500 credits per month. The [FAQ](https://the-odds-api.com/manage/faqs.html) describes a first-of-month reset. [MLB documentation](https://the-odds-api.com/sports/mlb-odds.html) confirms current odds and scores are available on the free plan. Its [historical snapshots](https://the-odds-api.com/historical-odds-data/) require a paid plan. Accumulating your own observations is viable because the [terms](https://the-odds-api.com/terms-and-conditions.html) expressly permit long-term retention, research and model training, while disallowing standalone data redistribution.

Use the [v4 reference](https://the-odds-api.com/liveapi/guides/v4/index.html) for requests and charging. The parameters below omit credentials. Keep keys out of logs, notebooks, URLs shown in reports and version control.

| Resource within v4 | Parameters for this pilot | Cost to budget |
|---|---|---|
| `/sports/baseball_mlb/events` | Optionally bound the schedule with `commenceTimeFrom` and `commenceTimeTo` | Zero credits for event discovery |
| `/sports/baseball_mlb/odds` | `regions=us&markets=h2h&oddsFormat=decimal` | One credit across the slate per nonempty response. Adding both spreads and totals raises this to three. |
| `/sports/baseball_mlb/events/{eventId}/odds` | `regions=us&markets=pitcher_strikeouts&oddsFormat=decimal` | One game per request. Unique markets returned times regions requested. One market covers all returned players. |
| `/sports/baseball_mlb/scores` | `daysFrom=1` to include recent completions | Two credits per call including completed games. This returns team scores. A separate source is needed for player results. |

The [market list](https://the-odds-api.com/sports-odds-data/betting-markets.html) distinguishes pitcher strikeouts from batter statistics and alternate markets. The [book directory](https://the-odds-api.com/sports-odds-data/bookmaker-apis.html) marks paid-only books. DraftKings and FanDuel are listed in `us`, while Circa and Caesars are marked paid-only. Check actual coverage on each response. If using an explicit `bookmakers` list it takes precedence over regions and each started group of ten counts as a region. Do not assume a US aggregate matches the contract or price in a specific state.

**Proposed allocation for a 31-day month**

| Capture | Calculation | Maximum planned credits |
|---|---|---:|
| Current moneylines | 8 slate reads × 31 days | 248 |
| Strikeout props | 60 selected games × 3 reads × 1 market | 180 |
| Reserve | Unplanned retries, audits and optional score calls | 72 |
| Total | | 500 |

Eight possible Eastern times are 3 p.m., 5 p.m., 6 p.m., 6:05 p.m., 6:50 p.m., 7:20 p.m., 9 p.m. and 9:50 p.m. Apply each observation only to games still pregame. For a coherent initial test select scheduled starts around 7 p.m., use 6 p.m. for the signal, 6:05 for the delayed quote and 6:50 for the later benchmark. That benchmark is a fixed mark. A 10 p.m. game would require a different schedule to represent the same horizon. If the hypothesis needs tighter event time, allocate the eight pulls around a small set of preselected start windows instead. Account for daylight-saving changes with `America/New_York`.

For props, select games in advance from the schedule, such as a seeded draw of up to two games per day capped at 60 per month. Log the universe before checking which players or books have quotes. Try 90, 75 and 10 minutes before scheduled start to assess whether an apparent advantage persists. This supports a slower repricing study. If the chosen game has no prop prices, record it. Replacing it with a game chosen after observing the board changes the sample.

A daily completed-score request would use another 62 credits in a 31-day month, leaving ten for retries. If exact team scores are already covered elsewhere, keep the larger reserve. Record `x-requests-last`, `x-requests-used` and `x-requests-remaining` for every response. Budget worst-case costs before requests, including concurrent jobs. A timeout may have consumed quota. Stop when the unreserved balance is insufficient. Never silently substitute paid history, start a paid trial or use additional accounts to evade limits.

### SportsGameOdds as an optional second feed

The [Amateur plan](https://sportsgameodds.com/pricing) lists MLB, 2,500 objects monthly, ten requests per minute and ten-minute updates. Its [player props page](https://sportsgameodds.com/player-props-odds-api) advertises props on the free tier. The [event endpoint](https://sportsgameodds.com/docs/endpoints/getEvents) supports `leagueID=MLB`, date windows, book and market filters and opposing odds. Inspect the actual `byBookmaker` payload. The [rate-limit guide](https://sportsgameodds.com/docs/info/rate-limiting) states that even an empty response counts at least one object and that a `notice` can flag restricted coverage. If there are 420 games in a month, five observations per game cost 2,100 event objects before repeats, pagination, metadata and other calls. Re-fetching an entire unbounded future schedule can exhaust this budget quickly.

I would keep this source optional. Its [terms](https://sportsgameodds.com/terms) impose restrictions on derivative works, competing models and redistribution. They also require stopping data use when the license ends and generally deleting copies within 30 days, subject to stated exceptions including qualifying transformed outputs. Check intended use before incorporating it into a permanent training archive. The Odds API has clearer express permission for this project. Trials do not satisfy the ongoing zero-cost constraint.

## Receiving, matching and grading the prices

Record three times separately for an ordinary API observation. Preserve the source’s update time where available, the time the request left and the time the complete response arrived. Use the last of those as the earliest decision time for that payload. A market refresh can leave the price unchanged. According to the [event odds schema](https://the-odds-api.com/liveapi/guides/v4/index.html), `last_update` for event requests is at market level. Use the outcome’s `description` for the raw player name, `name` for side, `point` for threshold and `price` for payout. Record odds format explicitly.

Keep enough information to reproduce each number.

- **Observation.** Source, request identifier, sanitized query, response status, timestamps, quota headers, payload fingerprint and any missing-coverage reason. Keep raw records only under applicable terms.
- **Event.** Provider ID, internal game ID, teams, scheduled start as observed, game phase and a history of schedule changes. Match team identities and date together. Flag reschedules, duplicate assignments and neutral sites.
- **Contract.** Book and jurisdiction where known, market, period, extra innings, pitcher conditions, player identity if applicable, side, line, decimal payout, status, and a rule version or unresolved flag. Resolve aliases with the player’s team on the event date. Quarantine ambiguous names.
- **Decision and evaluation.** Store prediction and available quotes when generated, then append delayed price, whether the opportunity survived, later independent benchmark, result source, settlement and any corrections. Preserve a row for each skipped case.

For a pair of decimal prices at the same bookmaker and threshold, divide the reciprocal of each price by the sum of reciprocals as a first no-vig estimate. Pair Over 5.5 only with Under 5.5 on the same statistic, period and settlement basis. A missing side is missing data. For integer thresholds, a pair with standard refunds on ties estimates the conditional fraction among non-push outcomes. A model predicting unconditional wins must account for push probability before comparison. When the line moves to 6.5 strikeouts, valuing the original 5.5 requires the probability of exactly six or a later two-sided quote at 5.5. Report missing comparisons rather than interpolating silently.

### Baseball-specific matching and settlement

Distinguish doubleheaders with game number and scheduled time. Preserve the original identity of a suspended game played over two dates. [Retrosheet’s CSV files](https://www.retrosheet.org/downloads/csvdownloads.html) and [event documentation](https://www.retrosheet.org/eventfile.htm) support historical checks of runs, starters and game number. Confirm the actual seasons in each downloaded file. Follow its [required attribution notice](https://www.retrosheet.org/notice.txt). [Baseball Savant’s CSV reference](https://baseballsavant.mlb.com/csv-docs) describes the unique game identifier `game_pk`, at-bat number and pitch sequence. Use authorized downloads under the [MLB terms](https://www.mlb.com/official-information/terms-of-use).

[Probable pitchers](https://www.mlb.com/probable-pitchers/) can change. Keep separate fields for projected starter, confirmed starter, actual first pitcher and expected bulk pitcher behind an opener. A final box score cannot establish when a pitching change became known. Identify action versus listed-pitcher provisions, required innings, ties, postponements and relisted prices at the relevant book. If material conditions are missing, put the observation in a distinct unresolved group. The [DraftKings baseball rules](https://sportsbook.draftkings.com/help/sport-rules/baseball) illustrate that some starting-pitcher props can be voided on very early exits with exceptions for Unders and other cases. Verify the dated local rules. When refunds differ by side, a standard two-way normalization can misrepresent both contracts.

### Timing limits and the first audit

[The Odds API refresh guide](https://the-odds-api.com/sports-odds-data/update-intervals.html) gives 60 seconds pregame and 40 seconds in play for featured markets, and 60 seconds for additional markets. A free aggregate feed cannot reliably validate a two-second reaction to news or support a pitch-by-pitch execution study. A live replay requires independently timed first receipt of the play, quote updates, suspension and reopening evidence.

Before fitting a model, produce a coverage table by date, book, market and horizon. Hand-check one normal timeline, one suspension, one pitcher change and one doubleheader. Report paired-price coverage, the fraction surviving the chosen delay, and availability of an independent later mark. Keep skipped and unresolved cases in the relevant denominators. Reconcile forward observations with historical records after settlement. If all promising cases disappear after matching contracts and applying delays, document that result before trying another market.

