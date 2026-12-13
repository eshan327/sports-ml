# 8. A library of hypotheses with ways to disprove them

These are candidate mechanisms. No return is asserted. Many are different measurements of the same underlying effect. Charge related variants to a common search family, and do not look for the best threshold on the confirmation sample. A signal that is observable only in a one-off archive needs a second, affordable observation route or a slower proxy.

## Three experiments with especially good diagnostic value

### A. Can an unexpected relief problem be seen in full-game prices relative to the first five?

**Mechanism.** People can agree about yesterday's extra-inning game but disagree about the quality of the arms actually exhausted. Today's starter price can move correctly while the market misvalues the remaining innings. Conversely, a weak, tired bullpen can force the manager to leave the starter in longer. The sign is an empirical question.

**Measurement.** Estimate each reliever's quality from previous plate appearances with shrinkage. Infer likely deployment using previous stints conditional on score and handedness. Forecast recent availability using dated prior workloads, rest and travel. For a fixed distribution of mid-game states, estimate runs allowed by the available group minus the same distribution using a rested group. Subtract the other team's corresponding measure. Compare to blunt proxies like yesterday's outs beyond the fifth. Never use the actual set of relievers who appeared today to define availability.

**Price contrast.** Fit the historical relationship between full and F5 probabilities allowing for F5 tie treatment, total, park, home effects, expected starter length and price level. Test whether the current residual moves with the workload surprise at a later independent mark. Also test against the realized full-game outcome *conditional on current full and F5 quotes*. Compare incremental out-of-sample predictions, delayed simulated ROI and opportunity frequency. Two different contracts are not a guaranteed hedge. A model of the relationship is required.

**What would hurt the story?** An equally large association with first-inning runs, disappearance after controlling for tomorrow's opponent or park, power only when using identities from future rosters, or concentration in a single reporting engine. Estimate late run rates per actual batting opportunity as a mechanism check. Removing games because the home ninth was skipped selects on success. A good result on that diagnostic alone is insufficient.

**Live feasibility.** Start with a score-derived proxy or an official-use-permitted rolling sample. If the rich model only works with daily all-player feeds, cost that requirement. A selective sample needs the relevant teams' preceding games too. Selecting today's games after seeing the discrepancy cannot recreate missing history.

### B. How far does a batting-order shock propagate?

**Mechanism.** A different batting slot changes opportunities for the batter and neighboring players even when no player talent changes. Some prices may move by generic lineup status while the nonlinear component remains. One can investigate the spread of information without needing to beat the first news feed.

**Information event.** In [the lineup-reactions sample](https://huggingface.co/datasets/SmartStake/mlb-lineup-reactions), an event is a post by one source. Two teams post, sometimes with overlapping windows, and each window includes both teams. Keep the post-to-quote relation many-to-many, deduplicate underlying quote changes, and cluster by game or date. A post timestamp does not supply the posted batting order. With no independently verified text, estimate a price-response study only. With versioned lineup content, construct the shift in expected PA relative to a forecast frozen before the post. Distinguish identity news from order-only news.

**Event study.** Define a pre-window level from active contemporaneous pairs. Observe directional moves, suspensions, reopenings, line changes and probability of retaining a minimum price over a few predeclared horizons within the archive's support. Plot leads as well as lags. A reaction beginning before zero could be genuine earlier news, vendor clock differences or another post. Treat first movement and suspension as competing events. Include markets that never move. Compare matches on price, time to game, book, baseline age and player role. Use no-news pseudo-times drawn from comparable coverage, not time points that are known to have no subsequent price change.

**Extensions.** Contrast hit probability with total-base tail repricing after a leadoff promotion. Test whether lineup strikeout composition propagates to the opposing starter's strikeout line. Compare a pure market-based shock estimate to content-derived deviations. Avoid reusing the reference engine's own quote in the target.

**Disproof.** The effect starts before publication, is driven by a post already known, vanishes at a realistic collector delay, occurs on suspended boards, or exists only for unpriced fantasy lines. A repricing that finishes inside a free feed's ordinary refresh interval may still explain market structure. It is not dependable income.

### C. Can revisions to the weather forecast predict changes in totals?

**Mechanism.** The forecast of air conditions, wind direction and delay risk changes throughout the day. Park geometry and batted-ball tendencies make a uniform adjustment implausible. [Callahan and coauthors](https://doi.org/10.1175/BAMS-D-22-0235.1) provide evidence for a temperature–home-run relationship. That says little about what the price already reflects.

**Measurement.** For one scheduled game hour and venue, compare two previously available numerical model runs targeting that same valid hour. Compute innovations in temperature, density proxy, wind toward each field sector, precipitation and forecast uncertainty. Account for release delay, field orientation, altitude and roof knowledge. Distinguish an actual forecast revision from the mechanical change in valid hour caused by a reschedule. An hourly forecast assembled from the newest runs at each valid time cannot reproduce the morning view.

**Test.** Forecast remaining total price change at the original strike, conditioning on the preceding market path, initial weather, park, league scoring, home/away, probable pitchers and time. Compare the morning-to-later forecast innovation with cross-sectional levels. Look for a response at parks exposed to that wind. Use known closed roofs and rotated wind bearings as controls. Compare hits, home runs and scoring as secondary mechanism outcomes.

**Disproof.** Results survive with randomly reassigned bearings, rely on observed final weather, disappear across another calendar or station, or come mainly from games subsequently voided. Scrutinize event selection when rain prevents games from completing.

## Further candidate mechanisms

| ID | Proposed structure and observable | A useful failure test |
|---|---|---|
| M1 | **Information breadth.** A move from multiple independent engines predicts more persistent repricing than the same-sized jump by a single source. Use changes relative to each source's own norm. | Cluster mirror books and condition on refresh cadence. Rebuild all data at the slowest permitted live schedule. |
| M2 | **Reopening versus lag.** A reopened book may reveal fresh information or simply follow others. Predict the rest-of-market change after its first valid pair, conditional on downtime. | Price only after the first eligible post-reopen review. If the effect requires the withdrawn quote, stop. |
| M3 | **Informative silence.** A book unchanged through a market jump might be stale, deliberately holding risk, or absent from the feed. Estimate the conditional probability it revises next. | Check heartbeat or state evidence, age-matched controls, update vs unchanged-poll semantics and an independent feed. |
| M4 | **Threshold migration.** A heavily shaded over 8.5 can lead the move to 9.0. Infer mass at nine and compare equivalent prices before and after. | Hold out the target ladder. Test whether margin allocation or a switch in the provider's main-line label explains the entire jump. |
| M5 | **Clock-specific reversal.** Revisit published weekend day-game patterns using independent panels and the actual delay before entry. | Match local start, liquidity and travel. Check non-overlapping changes and comparable weekdays. Report all preregistered horizons. |
| M6 | **Consensus fragility.** Estimate how much moving one dominant pricing family changes the fair value. Downweight cases where the rest are stale clones. | Compare to one simple unweighted median on exactly the same book coverage. Count how often selection changes. |
| M7 | **Stale longshot tails.** The central line moves quickly but a related alternate strike remains. Compare a held-out strike with fitted survival bounds and historical tail outcomes. | Perturb tail shape, rounding, hold and one-sided markup. Verify threshold and actual availability. |
| M8 | **Timing option.** Forecast the probability that the current executable price improves, worsens or disappears before the next affordable poll. | Compare a learned wait policy with fixed cutoffs, counting lost opportunities as zero, never choosing hindsight best price. |
| B1 | **Opener vs bulk follower.** Price expected pitch share by handedness when the probable starter is an opener and lineup construction is uncertain. | Use only pre-cutoff role forecasts. Actual IP or actual follower identity is an oracle upper bound. |
| B2 | **Pitcher endurance.** Estimate a joint distribution of batters faced, strikeouts and outs. Look for disagreement between strikeout tails and outs lines when recent usage changes. | Check survival calibration by pitch count and role. Refit excluding first starts after injury where caps were unobservable. |
| B3 | **Doubleheader depletion.** Use game-one workloads and time between games to update game-two relief availability and lineup uncertainty. | Verify game numbers, roster exceptions and game-one label readiness. Unusable second-game timestamps kill the test. |
| B4 | **High-leverage asymmetry.** Yesterday's 25 relief pitches from a closer and from a long reliever may have different effects on one-run-win probability. | Compare run-line residuals conditional on moneyline, total and expected close-game probability. Test against exposure to a blowout. |
| B5 | **Home ninth option.** Strong home favorites often have fewer offensive opportunities. Test implied home team total and hitter PA distributions conditional on win probability. | Simulate the stopping rule and compare to complete-nine fictional games. Ensure stronger teams are not simply better hitters. |
| B6 | **Opponent lineup by handedness.** A late switch changes the platoon mix and projected K/BB rate, not just aggregate offensive quality. | Compare to the public starter-change repricing. If the ticket voids on change, condition on the valid scenario. |
| B7 | **Extra-inning tails.** The automatic runner alters mass around integer totals and one-run victories. Combine tie-after-nine probabilities with regular/postseason rules. | Avoid attributing postseason roster and bullpen differences to the rule. Check tie and extra-inning calibration independently. |
| B8 | **Defense and contact.** Shrunk park-by-contact profiles and fielding substitutions can change singles/doubles exposure while power stays similar. | Include a park-only model, remove small matchup histories, test out of park and after trades. |
| B9 | **Rule transition.** Examine how called-strike persistence and strikeout exposure change under ABS challenges. | Separate new measurement definitions and missing tracking from behavior. A new regime may have too little evidence for an action. |
| B10 | **Off-day option.** Upcoming rest changes the opportunity cost of using premium relievers, conditional on today's state. | Use the schedule as known then. Match current fatigue, opponent, travel and manager. Predict usage first. |
| B11 | **Delay asymmetry.** A long in-game interruption could remove a high-quality starter earlier than expected. Delay risk may affect starter props differently from game totals. | Use only forecast risk and venue status. Include rainouts, voids and right-censored outcomes. |
| B12 | **Lineup concentration.** Two lineups with the same aggregate strength can differ in clustering of on-base and power skills. Score sequencing-sensitive RBI and team-total tails. | Shuffle slots within plausible manager patterns. Effects that require the actual order before it was known are leakage. |
| B13 | **Recent results vs opportunities.** Is a home-run streak repriced too strongly relative to PA volume and stable batted-ball opportunity? | Compare to a shrinkage baseline and price path. Remove injured, promoted and platoon-role changes. Prioritize prospective confirmation. |

## Which experiment is worth the next observation?

When several ideas share the same dependency, try the one that can most cheaply invalidate it. For news strategies the first artifact may be an availability curve rather than a game model. For a bullpen strategy it may be a public-feed quality audit and whether deployment itself is predictable. For ladder pricing it may be simultaneous paired-strike counts after matching. For an ML idea it may be a paired proper-score difference against the strongest cheap market prior.

As a rough research ranking, compare independent eligible opportunities per season × plausible conservative edge × attainable volume per opportunity, then account for the probability that the mechanism survives honest out-of-sample and live-delay checks. Use ranges and record what would change them. Extreme opportunities concentrated on a single inaccessible book deserve no economic weight. Multiple rows for the same repricing are not multiple opportunities. Ideas that imply opposite directions under plausible stories can still be valuable if the first measurement distinguishes those stories.
