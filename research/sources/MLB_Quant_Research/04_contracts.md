# 4. What the baseball contract pays

The safest unique identifier for a market is a function from game histories to cash flows. The words “Yankees moneyline” omit the start requirement, duration, resumption policy and sometimes the pitcher condition. A desk can model those differences. It cannot assume they cancel.

## Operational examples

The [October 29, 2026 Maryland FanDuel terms](https://policies.fanduel.com/SB/MD/2026-10-29T12-02-28.html) illustrate how much detail can matter. In the baseball section, for a scheduled nine-inning game, that version distinguishes the shortened-game test for a moneyline (five innings or four and a half with the home side ahead) from the usual test for totals and run lines (nine or eight and a half with the home side ahead, with exceptions for already-determined outcomes). The default action moneyline and a ticket specifying a pitcher can react differently to a scratch. There are market-specific rules for pitcher and batter participation. These are examples from a dated version. Read the ticket and applicable rule hierarchy for the relevant time, operator and jurisdiction. Compare [DraftKings' baseball page](https://sportsbook.draftkings.com/help/sport-rules/baseball), which can depend on regional settings.

A venue's settlement conditions and [MLB's regulation-game definition](https://www.mlb.com/glossary/rules/regulation-game) are separate. A final score can settle some contracts and leave others void. A [suspended game](https://www.mlb.com/glossary/rules/suspended-game) can resume later with the original game ID. Log original scheduled day in venue time, innings and outs completed, score path, resumption time and vendor event lineage. A generic game status of “final” does not reconstruct those conditions.

| Product | Quantities worth retaining | Hard cases |
|---|---|---|
| Full moneyline | Home and away probabilities, listed pitchers, action and duration | Scratch, new price after change, game called, suspended play |
| Run line | Signed handicap on a named team and period | Home −1.5 wins only with margin at least two. Away +1.5 includes an away loss by one. Cross-check mirrored sides. |
| Total | Exact integer or fractional line and period | An over can become determined before the scheduled end. Price pushes explicitly. |
| First five (F5) | Actual first-five scores, required completion, 2-way or 3-way | Tie can refund, lose, or be its own selection. A period tie is common enough to matter. |
| First inning | Both half-innings and early termination criteria | A run can settle yes before a full inning under some rules. No-run probability is a joint event. |
| Team totals | Who bats last and how many half-innings are actually played | Winning home team skips its ninth. Walk-offs truncate scoring. |
| Pitcher strikeouts / outs | Official starter identity, appearance type, credited outs, workload history | Opener vs bulk arm, pitching change during a plate appearance, suspended games, start requirement |
| Batter bases / hits / runs / RBI | Starting lineup, official plate appearances and event definitions | Intentional walk is a PA and contributes zero total bases. A double scores two bases. Stolen bases are separate. Participation and correction cutoffs vary. |
| Exchange event | Rule text, machine ticker, payout and cancellation treatment | Last traded price can be stale. Settlement can differ from a sportsbook. Venue fees and eligibility are specific to the instrument. |

[MLB's glossary](https://www.mlb.com/glossary) documents the underlying stat concepts. Never parse innings pitched as decimal fractions. Five and two-thirds innings is 17 outs, written 5.2 in baseball notation. A scorecard field of 5.3 calls for inspection. Count pitcher outs as integers.

## Two-way vs three-way F5

Suppose a simulator produces probabilities 0.42 home ahead, 0.22 tie and 0.36 away ahead after five. In a complete five-inning two-way market with a tie refund, the fair home probability *conditional on a decision* is 0.42 / 0.78 = 0.53846 and the break-even decimal is 1.85714. In a three-way market an outright home selection is fair at 1 / 0.42 = 2.38095. At 1.90 with a refund, the expected return per unit submitted is 0.42 × 0.90 − 0.36 = 0.018. Using the conditional probability alone gives the larger return per decisive wager. Never combine the two denominators.

The same distinction matters for a pitcher strikeout line of 6.0 and for games where no action is possible. A participation model is useful for estimating opportunity even when payment is conditional on starting. An elevated chance of holding a refunded ticket changes how often capital is productive. A scratch can change both the game probability and eligibility for payment, which makes a naive unconditional probability dangerous.

## Joint payoff checks

Let X be the final home score minus the final away score, including extras in a comparable decisive game. A home moneyline wins when X ≥ 1. A home −1.5 wins when X ≥ 2. Their fair probability difference prices the probability of a one-run home win. The corresponding away gap prices one-run away wins. The two magnitudes can differ. The batting order and walk-off rule provide concrete reasons.

If a full-game total is 8.5, an over wins at 9+. If a 9.5 over probability is also available, the gap estimates mass at exactly nine. The over at 9.0 pushes on this mass. Check the inferred 9.0 against the independently quoted pair. Remove margin and compare same book, time, eligibility and duration. Incoherence is evidence for investigation. Independent margin allocations can create it even without a tradable discrepancy.

With multiple contracts, encode each possible game-state bucket as a row and each net contract payoff as a column. Include refunds, shortened games and settlement mismatches. Estimate a probability vector constrained to the simplex that fits quote-derived intervals with confidence weights. Evaluate a held-out contract, keeping all its equivalent duplicates out of training. An infeasible fit can reveal bad input assumptions. A putative riskless portfolio needs nonnegative payoffs under every relevant state after spreads, partial acceptance, fees and limits. Most apparent examples fail before this point.

## Exchanges, if available

A research archive with exchange quotes is useful only within its permissions. Check [Maryland's catalog and licensees](https://www.mdgaming.com/maryland-sports-wagering/) if Maryland is the relevant location, and the current rules where the user is physically located. Do not infer eligibility from API access. The [Fourth Circuit's November 2026 decision](https://www.govinfo.gov/content/pkg/USCOURTS-ca4-25-01892/pdf/USCOURTS-ca4-25-01892-0.pdf) concerned preliminary relief in the Maryland Kalshi dispute. It is a reason to verify current local status, not a blanket national conclusion. The [Kalshi developer agreement](https://assets.kalshi.com/Kalshi-Developer-Agreement.pdf) limits API uses, including competitive comparison. Check venue-specific terms before storing, benchmarking or training. An archive or a public endpoint cannot grant rights the provider lacks.

For eligible binary contracts returning one dollar, a taker paying ask a has gross dollar expectancy p − a per contract with no cancellation. Subtract actual price- and quantity-dependent fees, rounding and slippage before dividing by capital committed. A bid on the opposing outcome implies a complementary offer only for a matched complementary payout on the same rules. Two team tickers need not meet that test.

Historical candles can inform price discovery, but seeing a touch doesn't fill a resting order. Without a synchronized event stream and queue information, bound passive results or omit them. When depth exists, replay book changes in sequence, invalidate on gaps, walk levels after latency, model volume ahead, partial executions and cancellation races, and measure adverse movement conditional on getting filled. Avoid assuming cancellations all occurred ahead of one's order. A profitable midpoint simulation only diagnoses a forecasting possibility.
