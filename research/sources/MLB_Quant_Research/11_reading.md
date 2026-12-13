# 11 · What the published evidence supports

Read Simon’s baseball study first. Then read Clegg and Cartlidge’s replication before inspecting the largest apparent pricing errors. The first paper offers a testable hypothesis. The second demonstrates how a single observation can determine the profitability of an entire project.

## A specific MLB result worth replicating

Jay Simon’s [2024 Management Science article](https://doi.org/10.1287/mnsc.2022.00456) studies four US sportsbooks and 3,681 MLB games. The details below come from the [public manuscript, especially sections 3–6](https://www.researchgate.net/profile/Jay-Simon/publication/372441761_Inefficient_Forecasts_at_the_Sportsbook_An_Analysis_of_Real-Time_Betting_Line_Movement/links/64b6d57cb9ed6874a52c9835/Inefficient-Forecasts-at-the-Sportsbook-An-Analysis-of-Real-Time-Betting-Line-Movement.pdf). The [INFORMS replication package](https://services.informs.org/dataset/mnsc/download.php?doi=mnsc.2022.00456) restricts its files to verifying the original results with the same data and models unless separate permission is obtained. Use independently sourced data for extensions.

The study samples regular-season games from 2019, 2021 and 2022. It requires prices at Caesars, DraftKings, FanDuel and PointsBet, with openings at least eleven hours before scheduled start. It excludes doubleheaders, postponements, cancellations and identified errors. Simon samples the line at ten-minute intervals and normalizes the two inverse decimal prices by their sum. The resulting population emphasizes games that books could price well in advance. A strategy centered on late starter uncertainty may be most active precisely where the original filters removed observations.

Three findings have different implications.

**1. The forecast sometimes got worse near first pitch.** On 728 weekend daytime games, DraftKings’ forecast changed between 90 minutes before start and game time in 386 cases. Among changes, the mean absolute move was 1.14 percentage points. The move reduced the eventual winner’s probability in 213 games and raised it in 173. The stronger evidence comes from paired scoring and a regression of the result on the final probability and recent change. The change coefficient was negative, with a reported p-value of 0.008. The manuscript finds clear statistical evidence for the deterioration at DraftKings and FanDuel. The analogous opening-to-closing change was uninformative in the reported regressions.

**2. A particular historical reversal rule looked lucrative.** The manuscript reports returns around 10–13% for four minimum move sizes from 0.5 to 2 percentage points, taking the side whose implied probability fell over the final 90 minutes. The smallest threshold produced 313 DraftKings cases and a nominal p-value of 0.014. Only 57 qualified at the largest threshold. These are nested selections. Elsewhere the paper examines 120 simple strategies per book, with individual tests against a calibrated-price null. A test against a benchmark that embeds expected losses can reject even when a strategy’s true net return remains negative. Test positive net return directly and account for the actual family of decisions explored.

**3. Consecutive changes tended to reverse.** Average game-level first-order autoregression coefficients for ten-minute changes were about −0.063 at FanDuel and −0.019 at DraftKings. Caesars was close to zero by this measure. The author explicitly cautions that the typical move may be smaller than the margin and a ticket generally cannot be sold back at the new fair price. A reliable prediction of the next update can be useful for deciding whether to wait on a separately justified position.

Simon discusses weekend bettor composition, different staff and exposure management as possible explanations. The data do not identify which, if any, caused the effect. A simple alternative deserves its own test. Suppose an observed probability is a martingale plus independent, mean-zero recording noise. Adjacent changes share the middle noise term with opposite signs. Their covariance equals minus the noise variance even when true probabilities have no predictable drift. Compare a move at one book with the next change in a separate panel. A reversal that occurs only at the original book deserves particular scrutiny.

### How to distinguish a replication from a tradable result

First reproduce the published comparison using a matched set of games. For each game report squared probability error at both horizons and the paired difference. State whether lower or higher scores are better. A negative result for the full slate can coexist with a positive one for the weekend subgroup, so specify the subgroup before opening the evaluation data.

Then run a different test with information available in real time. For example, calculate the move from 90 minutes to 10 minutes before the scheduled start. Fix the selected side then. Inspect the next eligible price after a predetermined delay, including cases where the offer disappears. Report how much the shorter window changes the result. A closing quote identified retrospectively cannot simultaneously be the input that triggers the decision and a guaranteed transaction price. If ten-minute observations are all that exist, a claim about a 30-second delay is unsupported.

Simon’s [follow-up, published online in December 2025](https://doi.org/10.1177/15586235251394815), studies three books in the NFL, NBA and NHL from 2019 through 2023. The public abstract reports negative serial dependence in all three and stronger weekday forecast improvement in the NBA, with little indication of broad probability miscalibration. This supports testing the price dynamics elsewhere. It provides no independent estimate of the MLB rule’s future ROI.

## Four checks before interpreting profit

### Does another bookmaker contain genuinely incremental information?

[Elaad, Reade and Singleton (2020)](https://doi.org/10.1016/j.frl.2019.09.006) study 51 bookmakers across more than 16,000 English soccer matches. They find generally unbiased market forecasts alongside evidence that individual books underuse competitors’ prices. Their [accepted manuscript](https://centaur.reading.ac.uk/86111/1/betting_efficiency_elaad_reade_singleton.pdf) motivates a direct comparison. Forecast the game using the target price alone, then add a consensus excluding the target, then add the proposed feature. If the second step captures the gain, credit the price comparison. If multiple brands mirror one underlying feed, repeat the exercise holding out that whole group.

### Is the margin being allocated correctly?

[Hegarty and Whelan’s analysis of expected betting losses](https://www.karlwhelan.com/Papers/Overround.pdf) explains when proportional normalization works. If the sum of inverse decimal odds is S, a common expected loss rate of 1 − 1/S follows under equal expected returns across all sides. If longshots bear larger margins, the equally weighted mean loss across offered selections can be materially higher. The authors illustrate the difference with soccer and tennis. Their estimand differs from a bookmaker’s dollar-weighted hold. For the project, test within probability bands and vary the method of removing margin. Always settle simulated returns at the original payout.

### Are the best-looking historical prices available?

[Kaunitz, Zhong and Kreiner’s soccer field study](https://arxiv.org/pdf/1710.02824) reports that roughly 30% of favorable dashboard prices had changed on the book’s site when checked. It also describes account restrictions. The authors simulated randomly discarding opportunities. That exercise can understate the damage if larger apparent errors disappear fastest. Estimate survival by initial discrepancy and time since the last update.

The preprint’s Table 1 reports 265 actual bets, $957.50 profit and 8.5% return. At the stated $50 per bet, the first two figures imply about 7.23% on turnover. Limits might have changed actual amounts. The summary alone does not reconcile the denominator. Keep requested stake, accepted stake and net settlement distinct in any empirical account.

### Could the winner have emerged from selection or one bad row?

[Winkelmann and colleagues (2024)](https://doi.org/10.1177/15270025231204997) combine simulations with fourteen soccer seasons. Isolated seasonal effects can appear under efficiency and fail to persist. Replay the entire model and threshold selection procedure under a plausible null, drawing one result per game shared across all competing rules. Compare the **best** simulated performance with the selected result.

[Clegg and Cartlidge (2025)](https://doi.org/10.1016/j.ijforecast.2024.06.012) reproduced a tennis study’s findings before identifying one erroneous long-odds winner. Most reported profits vanished after correction. One strategy remained significant in the original evaluation period and earned no further profits in their later extension. Their [open paper](https://arxiv.org/pdf/2306.01740) makes an excellent audit template. Rank observations by contribution to total profit, verify the largest against independent records, report results with each influential game removed in turn, and preserve the unedited result alongside any corrections.

