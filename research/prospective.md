# P01 · What can be learned from future MLB prices?

December 13, 2026. **Waiting for live observations.** The configured job runs independently of this chat. The provider has reported the offseason. A successful sports discovery call provides no evidence about in-season prices. The first valid scheduled odds response will initialize the prospective sample. The [policy](protocol-v13.md) continues [H04](protocol-v2.md) and is fixed for observation only.

## Inspect the collector

```sh
.venv/bin/python -m sportsml.schedule report mlb
.venv/bin/python -m sportsml.shadow
.venv/bin/python -m sportsml.health
```

The first command updates the private `data/status.json` without making an API request. Each scheduled window also writes that report, including health issues, receipt times, source, free disk space and next slot. Check the report date if the machine has been asleep. The second command independently rebuilds the price and score comparison from local receipts. The third audits the odds capture and parser. The [backup guide](health.md) covers recovery. A regular backup and restore check runs after the 6:50 PM Eastern slot when the audits pass. It rotates seven daily copies on this Mac.

## What gets frozen

At 6 PM Eastern the system records games listed to start between 7 and 8 PM inclusive. The denominator is games listed by the odds service. It can miss games absent from that feed. Each eligible game keeps its start, teams, identifier, paired prices, update clocks and receipt time, even if no decision is possible. The fixed estimate is the median of the proportional fair home probabilities at FanDuel, BetMGM and BetRivers. Compare both raw DraftKings sides to that estimate, retaining the better side when proxy return reaches 1%. Require all four books, overround between 0% and 10% and provider age no more than 300 seconds. No interpolation. No order leaves the machine.

An append-only SQLite record contains the exact decision, raw response digest and decision digest. Recording after the first minute is disallowed. If the process fails after storing odds, the later audit counts an unfrozen receipt. It never invents a decision on recovery. The audit also repeats the original computation from that single payload. A mismatch stops the report. Preserve the original code and protocol when changing models.

At 6:05 compare the requested payout with the same side on the same event and exact start. Split surviving quotes by repeated update time, newer book timestamp and newer market timestamp. A book clock can advance because of an unrelated price. Neither update level measures acceptance. At 6:50 compare the original DraftKings probability with a forecast halfway toward the three other books using the new DraftKings probability as the target. Negative mean squared error differences favor moving halfway. The report splits out fresh timestamps and records actual median elapsed seconds. A missing observation includes a window that has yet to arrive.

## Results and corrections

[The Odds API documents](https://the-odds-api.com/liveapi/guides/v4/#get-scores) matching event IDs and a three-day lookback for scores. Its [coverage list](https://the-odds-api.com/sports-odds-data/sports-apis.html) includes MLB. Once a prior Eastern date within that range has a frozen listed game, the 6:50 job can request scores after its odds or offseason check. It uses the same key. The score request costs at most two additional credits per day under the documented plan. A 31-day month of three primary odds windows plus daily scores would consume at most 341 credits. With all [supplemental panels](markets.md), the scheduled maximum is 465. Check the last observed balances separately for discovery, odds and scores. Keep 25 credits in reserve.

A crash after the score reservation leaves an unfinished read. No same-window retries. Quota anomalies, a denied request, credential echo or invalid top-level score schema pause further score requests. Investigate the stored metadata before changing the collector. Odds reservations are independent. The health report audits the original odds tables and the prospective report checks score digests and frozen decisions.

Require a decisive, completed game with the same event, teams and start and an update between scheduled start and receipt. A conflicting score, retraction or ambiguous identity removes the grade from the comparison. Compare Brier scores of both pregame forecasts on common matches only. The provider cannot establish innings, listed-pitcher terms or sportsbook settlement. Its MLB key has a separate preseason listing but this sample lacks an independent season-phase crosswalk. Do not interpret pooled results as a regular-season trial. Results outside the three-day window can remain missing. Retrosheet provides a later independent reconciliation source.

After the first successful 6 PM odds receipt, inspect these records locally.

```sh
sqlite3 -readonly -header -column data/capture.sqlite3 \
  "SELECT id,frozen,json_extract(decisions,'$.policy') AS policy,sha256 FROM shadow ORDER BY id DESC LIMIT 5"
sqlite3 -readonly -header -column data/capture.sqlite3 \
  "SELECT id,sent,json_extract(metadata,'$.state') AS state FROM score_reads LEFT JOIN score_receipts USING(id) ORDER BY id DESC LIMIT 5"
```

**Local rehearsal.** Three fabricated evenings exercised a complete initial panel, later offers, repeated invocation, backups, an initial final score and a later score correction. The corrected game left the score comparison. The replay rejected a changed decision digest. All fixtures ran in a temporary database with simulated transport. There were zero live forecast grades on December 13.
