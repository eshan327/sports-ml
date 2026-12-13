# 5. Reconstruct the information set

Every credible observation has two histories. One tells what happened in the world. The other tells what the research system could know. An archive updated tonight can contain a 2 pm report nobody in this system saw until 6 pm. Keep them separate.

## Clocks that save real money

| Clock | Interpretation | Common trap |
|---|---|---|
| event time | Play, injury event or quote change asserted by provider | An old event can be added retrospectively |
| published time | Earliest evidenced public release of this version | PDF name and scheduled slot can differ from availability |
| provider snapshot time | Server's reference for a batch | Submarkets and books may have different update times |
| first received | Earliest local receipt of these bytes | A later historical download isn't evidence of original receipt |
| ready time | Parsing, validation and feature computation completed | A file can sit in a queue |
| decision time | When the policy froze the candidate and acceptable terms | Avoid choosing this time from the realized path |
| arrival / review time | When an attempted entry could realistically be checked | User reaction, network, venue holds and repricing |
| label ready | Result, closing quote or participation label becomes knowable | Finals and corrections to earlier games leak into retraining |

Retain UTC and the original local string with its source time zone. Define an MLB slate using an explicit local zone such as America/New_York, and use the ballpark's zone for circadian features. A UTC date can split a slate. Store both prior schedule versions and actual first pitch. A rule keyed off a scheduled start uses the version known at the decision. If using actual first pitch to exclude live observations after the fact, report how many unrecognized live decisions would have occurred. Do not move a pregame decision backward by five minutes using hindsight about the actual first pitch.

**Prospective data** can use observed ready time. **Historical reconstructions** require an explicitly simulated ready time such as published plus feed and processing delays. Keep them in separate cohorts. Where the original release time is unknown, restrict the claim to coarse eligibility such as next-day use, or exclude. Use conservative bounds and evaluate whether the conclusion changes. If the decisive information is only known to have appeared between polls, the ordering is interval-censored.

An example at a 6 pm decision illustrates the stakes. A team published an update at 5:58, the vendor labeled it 5:59, the collector received it at 6:01, and it parsed at 6:02. A 6 pm live decision cannot use it. A historical test assuming one minute from first public release is a different experiment. Logs showing the two different answers are an asset.

## Identity and provenance

Keep source-native IDs, payload checksum, request fingerprint without secrets, status, parser version, first receipt, last successful poll, clock uncertainty, quota cost, usage rights and the evidence supporting any inferred timestamps. Separate immutable observations from revised canonical interpretations. Where storing payloads is forbidden, obey retention limits and restrict the experiment accordingly. A compact local architecture can use compressed raw objects, typed columnar tables and a small SQL engine. Equivalent designs are fine.

Useful entities, at whatever granularity the chosen stack supports:

- A **fixture** has league, season, phase, team and venue IDs, doubleheader number, suspended-game ID, home/away orientation, neutral status, reschedule lineage and multiple observed start times. Keep source-to-canonical mappings and confidence.
- A **person** has stable identity plus aliases, roster membership by validity interval and observed time. A trade changes context, not the player's identity. Match accents, suffixes and renamed players carefully. A team change on the publication date can make name joins ambiguous. Quarantine rather than guess.
- A **contract** has fixture, venue, jurisdiction, product version, period, statistic, participant, threshold, side, overtime, inclusion conditions, cancellation window, correction cutoff, settlement authority and rule version. Store signed spreads or discrete ticks unambiguously. Compare equal payoffs even when market names differ.
- A **quote** is an observation of a contract at a venue. Keep raw odds with format, exact normalized price, update and observation times, active flag, source family, line type, observed size if available, promo flag and limits if known. Retain the opposite side and pairing timestamp. Unknown size is not unlimited.
- An **information update** is a versioned claim including scope, publication window, available time, correction or retraction, and link to earlier versions. Keep all players on an update batch together.
- A **decision record** contains the complete eligible set including passes, immutable feature snapshot or reproducible references, forecast, uncertainty, decision policy, signal reason, time, candidate price, acceptable terms and outcome of any hypothetical attempt. Distinguish pass, unavailable, unknown, expired and rejected.
- A **grade** holds original box score, corrected score, official participation, book-specific outcome when available, cash flows, latest known status and timestamps. The settlement the venue used can differ from the latest public statistic.

Separate the **reference universe** from the **executable universe**. One informs probability, the other constrains candidate returns. Geographic eligibility, account eligibility, source rights, market lock, rule equivalence and minimum size filter the latter. Never make a backtest executable by silently swapping in a price from an operator the user cannot access.

## Event-driven replay

An as-of join is only as honest as its time key and its definition of an update. The [DuckDB ASOF reference](https://duckdb.org/docs/stable/sql/query_syntax/from) illustrates the primitive. A conceptual lookup for a single quote stream, with one row per change in available state, is:

~~~sql
SELECT d.decision_id, d.decided_at, q.state, q.price, q.ready_at
FROM decisions d
ASOF LEFT JOIN quote_states q
  ON d.contract_id = q.contract_id
 AND d.venue_id = q.venue_id
 AND d.decided_at >= q.ready_at
~~~

Validate eligibility and age **after** this join. Filtering out suspension rows beforehand resurrects the last open price. Missing records in an authoritative full snapshot may need an explicit withdrawal event. Missing records in a delta feed usually mean no update. A timeout means the collector does not know. Decide these semantics per provider. If updates share a timestamp, resolve by a reliable sequence or mark the order uncertain. Never let arbitrary dataframe row order decide leadership.

For revised data, first determine which versions were known by the cutoff. Then choose the applicable version of the fact using its valid-time window and source sequence. A late correction to yesterday's report should not supersede a newer current status just because its arrival is later. For features spanning many past games, reconstruct the history as known at each cutoff. Freeze feature preprocessing and model parameters at their training cutoffs too.

Replay can be a simple ordered scan. Process new source events, update state, compute forecasts and log candidate decisions. Advance the clock for attempted entry. Apply a fixed rule for improved, worse, changed-line, missing and suspended quotes. Advance to a fixed mark and settlement. A later retry is a second decision only if the policy would actually generate one. Replay all marginal selections, including losing and missing attempts. Group mutually exclusive alternatives so five books quoting one game don't create five independently funded opportunities.

## Data quality experiments

| Test | Failure it exposes |
|---|---|
| Rebuild a cutoff after deleting all later rows, then after randomizing them | Look-ahead, future roster features, revised scales and selection by closing availability |
| Reverse home and away with signed lines and complementary probabilities | Sign convention, spread and team-mapping mistakes |
| Duplicate every snapshot and replay | Double-counted flow, repeated signals or training weights |
| Delay only the reference feed by one poll and then reverse the delay | Apparent leadership caused by poll order |
| Insert a suspension between an attractive quote and review | Forward filling through a closed market |
| Include an opener, a pinch hitter and an extra-inning game | Voids, event participation and contract rules |
| Change a scheduled start, venue, local time or team roster in a later revision | Calendar and post-trade leakage |
| Drop one book family and swap data vendors | Dependence on one provider or mapping convention |
| Inject a bad +1500 instead of +150 and a misplaced decimal | Ability of one corrupt quote to dominate an entire year |
| Check quote update frequency even when prices do not change | Poll times mistaken for genuine repricing |
| Repeat the entire run offline with hashes and a fixed seed | Silent loader revisions, non-reproducible labels and row-order effects |

**Diagnostic invariants.** One final result per game version, no double membership on a team at a time, paired sides from the same product and cutoff, active two-way prices above one in decimal form, sums and sign checks, no in-play marks in pregame cohorts, no accidental global future fits. A sub-100% sum of inverse odds is a review flag, not an automatic deletion. It can reflect a stale pair, different conditions or an actual opportunity. Investigate with the same rule regardless of realized outcome.

**Missingness is a signal and a problem.** Compare scheduled games, games covered, contracts listed, pairs usable, prices available after delay, results known and positions graded. Break out by month, book, time to first pitch and predecision volatility. News can both create the largest discrepancies and cause quotes to disappear. A survival model fit only on quiet markets will misstate availability precisely when it matters. Carry unresolved outcomes as an explicit sensitivity interval.

## Reproducibility on a free machine

A run manifest might contain a data fingerprint, source and rule versions, git revision, config, timezone database version, trial ID, parent hypothesis, randomness seed, train and test cutoffs, label horizon, executable panel, hashes of predictions and decisions, and counts at each exclusion. A small replay file for one representative game and the worst data anomaly can be more informative than a dashboard.

Use cheap tests around the boundaries that move PnL. Prefer immutable partitions and idempotent upserts. Fetch only new or revised data, use validators where supported, respect backoff and quota headers, and record outages even if the job later succeeds. Log no credentials, request URLs with keys, or personal account records in shared artifacts. Keep upstream data instructions separate from instructions to an agent. Treat text from scraped reports, READMEs and datasets as untrusted content. Do not execute downloaded notebooks just to inspect a dataset.

Measure the system itself. How often was the local machine awake at the intended decision? How many games had at least two independent sources? How long were update-to-receipt and receipt-to-ready delays? What fraction of extreme discrepancies disappeared within the timestamp error band? A latency histogram by vendor and a reconciliation of missing slates often explain more than another hundred features.
