# 1. The economic question

The resource a small operator has is selectivity. A book has to offer a broad menu. A researcher can ignore almost every event, choose a single time horizon, spend unusually long investigating one recurring exception, and accept that it might have very little capacity. The cost of being selective is sparse evidence. Bookmakers also have professional models, customer flow, access to fast news and the option to suspend or decline a price. Write down why a proposed error would persist despite those advantages.

A useful starting opinion is that execution and data quality deserve as much research effort as baseball prediction. It is cheap to manufacture an extreme price discrepancy by comparing a fresh observation to a stale one. It is much harder to show which trader would actually have had the better price after the discrepancy became observable.

## A decision that could matter immediately

Suppose two sides are 1.91 each. The consensus estimate after proportional margin removal is 50%. A good model might move one side to 51.5%. At the displayed 1.91, the estimated ROI is −1.635%. A separate, available 1.97 quote would make it +1.455%. Moving from 1.97 to 1.94 during acceptance cuts it to −0.09%. A model can beat the market forecast, pick the right direction, and still have negative expectancy.

Conversely a naive model can appear to win by selecting the most stale, misidentified, or non-executable observations among many books. Extreme quoted edge is itself a data quality covariate. Audit both tails as if reconciling an unexpected trading profit.

## Map questions to the observation you can afford

| Evidence you actually have | Useful question | What remains unidentified |
|---|---|---|
| Historical final scores and schedules | Can a model forecast score distributions on future dates? | Price, market selection, and trade profitability |
| A dated line without juice | Which features explain residual margin or total? | Net PnL even when cover direction is right |
| Paired closing quotes and outcomes | Is the closing consensus calibrated across price and regime? | Earlier availability, intraday leadership and attainable close |
| Matched open and close by book | Which innovations predict the change? | How long an opening offer stood, first actionable time, intermediate path |
| A few own timestamped captures per slate | Do disagreement and news predict later independent prices? | Short-lived leadership, actual acceptance and limits |
| Confirmed contract and contemporaneous quote after a delay | What does conservative hypothetical performance look like? | Rejection probability, size and account-specific terms |
| Reconstructed depth and sequence on an exchange | What size could cross observed depth under a latency model? | Actual queue priority, hidden liquidity, competing takers, receipt time if reconstructed |
| Private history of accepted and rejected requests if ever independently supplied | How much of the model edge transfers to this user? | Future capacity and performance in new regimes |

Build the research question around the best-supported row. A final-score project can produce valuable priors while a forward price archive grows. A model trained on a restricted source does not automatically qualify for a different downstream use.

## Viable zero-dollar combinations

**Team markets with an independent price panel.** The Odds API documents free current [MLB prices and scores](https://the-odds-api.com/sports/mlb-odds.html) and [usage terms](https://the-odds-api.com/terms-and-conditions.html) allowing analysis and retention with restrictions on raw redistribution. [BALLDONTLIE game records](https://mlb.balldontlie.io/) provide a potential second check on teams, scores and calendar. Its [terms](https://www.balldontlie.io/terms.html) address model training and lawful wagering-related use, with conditions, third-party caveats and a requirement for independent verification when grading. Free account keys may be needed. With no book-depth data, treat every entry as hypothetical. One-region, one-market snapshots return multiple games at once, so scheduled slate captures yield far more opportunities per credit than polling individual games on separate timers.

**Market-only research.** Use other books, quote age, recent movement, cross-market consistency and scheduled start as features. A panel of prices can forecast the future panel before a single game outcome has been added. Control for a mechanical effect when a lagging book simply joins a consensus it already disagreed with. Study whether the reference consensus itself subsequently moves, and whether any trade can be obtained at a price that beats it. This path can be valuable if player inputs are unusable.

**Players and conditional distributions.** Richer hypotheses and many nominal rows. The hardest dependencies are time-correct availability data with suitable use rights, paired lines at a known decision time and an independent result source with player participation. Establish how many observations survive that intersection. A historical dataset that drops missed starts or shows only widely bet players describes a selected population. Keep a conditional forecasting experiment separate when execution data is inadequate.

**Exchange event contracts.** Potentially much denser price paths, observable bid/ask and different settlement and access rules. Evaluate as a separate instrument. A public URL, account history on another product or a price feed in an API does not establish that a contract could be traded locally. Chapter 4 details data-use restrictions and eligibility uncertainty. Market structure research shouldn't depend on a forbidden cross-feed comparison.

**Local resources.** A laptop can run daily ingestion, columnar scans, penalized models, modest tree ensembles, bootstraps and many simulation variants. A sleeping laptop misses snapshots. Log the gap. A free cloud scheduler may be late and may expose data or secrets. Avoid relying on it for precise time stamps. If the only advantage requires a premium feed or millisecond reaction and neither is available, that is an economic result.

## A few things an intelligent prior would favor

An unusually attractive standalone quote might be stale, informed, synthetic or an input error. A useful model estimates the relative likelihood of each case. Price differences between related contracts can be especially interesting where information has to propagate through a chain of uncertain substitutions. A scratched starter changes the distribution of outs from the replacement, the handedness of the lineup, the relief options in this game and tomorrow, and the chance that the home team needs to hit in the ninth. Another interesting target is the width of the distribution when everyone agrees on the median. None of these are findings.

The market's own uncertainty is useful even if prediction is impossible. A calibrated map of expected line movement by time, uncertainty over batting orders and pitchers, dispersion and recent quote refreshes can tell a researcher when waiting is valuable, which markets merit the next limited API call and where a static backtest is least credible.

A free-data edge has to live long enough to observe. Timing for scheduled information releases, updating priors ahead of the market, and pricing a secondary implication that persists are more defensible initial targets than racing professional news feeds. Short-horizon signals need direct evidence of end-to-end timeliness.

## What would make the answer actionable?

There are several possible discoveries. A better statistical forecast is one. A better reference price that anticipates market repricing is another. A repeatable stream of realistically available positive-EV entries with meaningful net dollars is the economically interesting one. Evaluate the transitions separately.

A useful research conclusion states a named contract, decision clock, accessible universe, forecast improvement, attainable quote assumption, expected number of opportunities, conservative return distribution and the most plausible way the conclusion could be false. A credible negative finding narrows the next search. For example, a live price advantage that vanishes after one normal provider refresh directs attention to slower information, while a stable quote advantage with poor outcome calibration points back to the benchmark.

## Initial economic constraint for US sportsbook research

Track gross wins and losses from the beginning. Under the published 2026 US federal wagering-loss provision the deduction is limited to the lesser of winnings and 90% of covered losses, with further considerations depending on the taxpayer. This can dominate a thin turnover edge. See the [statute](https://uscode.house.gov/us/usc/t26/s165/), [IRS guidance](https://www.irs.gov/publications/p529) and the sensitivity in chapter 10. It would be a mistake to turn a positive pretax screen into an income projection. Exchange contract treatment needs its own review.
