# 7. Statistical models of how baseball produces payoffs

A forecast should expose enough of its internal structure to check where value comes from. Several plausible levels of modeling are useful. A score model can win on modest inputs. A granular simulator earns its complexity when it improves prediction of a particular payoff or identifies a more robust mechanism. Report what can run on fresh free inputs separately from research requiring richer history.

## Sustainable inputs before elegance

Think in terms of several usable information sets. Learn separate baselines for each on matched dates.

| Information available by decision | Models it supports | Natural loss of information |
|---|---|---|
| One eligible book, calendar and scores | Team-strength distribution, price calibration, schedule and home effects | No independent market or player news |
| Independent two-sided price panel | Quote deviations, disagreement and cross-market mapping | Cannot independently identify who will play |
| Panel plus pregame environment | Weather revisions, rest and matchup-conditioned pricing | Roof, actual travel and substitutions uncertain |
| Recent pitching and batting events | Relief availability, batting hierarchy and team state | Tomorrow's exact lineup remains uncertain |
| Verified pitcher/lineup posts as they arrive | Expected opportunity revisions and handedness changes | Receipt delays and suspension matter |
| Pitch-level measurements under suitable terms | Arsenal changes, count leverage, run environment | Missing tracking, revised measurements, refresh and licensing limits |

A forecasting model that needs inputs no longer available after a free trial is a historical experiment. Check each intended feature's **refresh route**, required frequency and fallback. If a daily feed is unavailable, compare deletion, lagged versions and proxies trained using the same missingness mechanism. Missing a feature in a full-feature tree model at inference is a different policy from training a simpler model.

## Team-level distribution

Start with simple priors for runs per offensive opportunity. One formulation for team i against j in game g is

~~~text
log rate(i,g) = league(t) + offense(i,t) − prevention(j,t) + home_batting_effect
              + park(season) + weather(g) + lineup_delta(i,g) + pitching_delta(j,g).
~~~

Center team effects within league and time. Shrink park and opponent effects jointly because player composition is confounded with home venue. Use training-only prior-season baselines and update sequentially. Account for schedule imbalance and cross-league opponent quality. Compare slowly changing team intercepts, exponential forgetting, random walks and simple recency weights. Spring training, postseason and unusual neutral sites may require independent contexts.

An independent Poisson home/away model supplies transparent probabilities and a Skellam margin for equal, fixed exposures. It will assign positive mass to a tie after nine. Full-game MLB probabilities need resolution of the tie. A home team leading after the top of the ninth skips a batting half. Walk-offs truncate the final half, with a home run potentially producing several runs. Final scores are stopped observations. Treating every home game as nine full batting innings biases estimates. Model opportunities directly, allow a fitted stopping correction, or isolate a fixed horizon such as the first five innings.

Useful challengers include negative binomial marginals to handle excess variability, shared gamma or lognormal conditions to induce common scoring variation, and a direct classifier for a payoff such as margin above 1.5. A bivariate Poisson with a shared count imposes only nonnegative covariance and removes that shared count from the margin. Compare conditional tails, one-run frequencies, zero-run probabilities and totals jointly. Two models with identical expected runs can disagree materially on under 8.5. If rates themselves are random, averaging over their distributions is essential to estimate the tails.

## A pregame prior for player skills

[Tango's Marcel method](https://www.tangotiger.net/archives/stud0214.shtml) motivates a simple opponent to more complex modeling. Weight recent opportunities more, regress sparse rates toward a population and consider age. Build estimates from earlier events, not current season-end summaries. A transparent shrinkage estimate is

~~~text
rate = (sum_i weight_i × successes_i + strength × prior_rate)
       / (sum_i weight_i × opportunities_i + strength).
~~~

Use the right denominator. Batter strikeouts per plate appearance, home runs per batted ball and walks per eligible PA answer different questions. Estimate the prior from training-only players in similar roles, distinguish intentional walks, and tune strength by future prediction. For a vector of mutually exclusive outcomes, Dirichlet shrinkage is a coherent baseline. Decompose rare outcomes into opportunity and conditional success when statistically helpful. The [FanGraphs primer on linear weights](https://library.fangraphs.com/principles/linear-weights/) gives a basis for estimating contextual run values. Re-estimate or lag annual constants instead of joining this year's completed league environment to April.

A matchup model might use multinomial logits for K, BB/HBP, HR, other hits by type, and balls in play producing outs or errors. Estimate batter, pitcher, platoon, park and year effects with partial pooling. A binary log5-style baseline combines batter and opposing-pitcher event logits after subtracting the league logit. Avoid independent binary predictions summing to more than one. Use a multinomial model or coherent sequential branches. Batter-versus-pitcher histories are usually sparse, selected by roster survival and muddled by time. Prefer shared traits and shrink interactions aggressively.

## Starter and bullpen as a distribution over usage

A team's effective pitching strength depends on who pitches which outs. Think in terms of a mixture over starter identity, duration, handedness and likely relievers. Label an opener separately from a bulk follower. A short outing can arise from performance, fatigue, a planned cap, a rain interruption, injury or strategy. Those mechanisms imply different distributions for the next innings.

A discrete hazard model for a starter leaving after each batter or inning can use *simulated* pitch count, score, baserunners, opposition coming up, times through the order, manager tendencies, bullpen rest and pregame workload. For future states integrate over a joint path. Using the actual pitch count at removal, game score when the manager acted, or eventual game leverage to forecast a pregame outcome leaks. Historical decisions can be training targets. [A Bayesian analysis of the times-through-order penalty](https://arxiv.org/abs/2210.06724) cautions against assuming a sharp performance cliff at the start of the third trip. Compare smooth deterioration, batter order and managerial selection explicitly.

For each available relief arm j, construct weights from earlier workloads, e.g. pitches or batters faced decayed over the last several days, recent consecutive days, appearances without rest, prior leverage role and fraction of expected high-pressure innings. A useful distinction is availability versus manager preference. The closer can be rested and unused because no opportunity arose. Estimate appearance probability conditional on opportunity or simulate the state first. Infer relief roles using only trailing deployments and roster availability, allow promotion after injuries, and account for left/right sequences and the [three-batter rule](https://www.mlb.com/glossary/rules/three-batter-minimum).

One informative contrast holds total bullpen usage fixed and varies the quality of pitchers likely unavailable. Compare a naive aggregate workload with the difference between expected runs allowed by the available group and by a rested group under the same simulated game states. [Research on MLB reliever fatigue](https://doi.org/10.1515/jqas-2018-0007) motivates a decay function. A drop in velocity need not create an observable price error.

## Lineup uncertainty and discrete props

A batting order induces a random count N of plate appearances, with dependence on team success, home/away, batting slot, opponent, pinch hitting, platoon substitutions and extra innings. For a simplified hit probability h per PA,

~~~text
P(at least one hit) = 1 − E[(1−h)^N].
~~~

At h = 0.25, four PAs give 68.36% and five give 76.27%. If an order change only increases the chance of the fifth PA by 20 percentage points, all else equal, the difference is about 1.58 probability points. It may already be priced. For random N, inserting E[N] tends to overstate hit probability under the independence assumption. The success of a PA itself can lengthen the game or inning, so the simple formula is a diagnostic.

For total bases under iid outcomes, use a per-PA probability generating function g(z) = p0 + p1 z + p2 z² + p3 z³ + p4 z⁴. The N-PA generating function is g(z)^N. Mix across opportunity scenarios and read off coefficients. A walk contributes zero total bases and can increase teammates' opportunities. Strikeout counts similarly require a joint model of batters faced and per-batter probability. The number of outs and batters faced are endogenous. A pitcher can face many batters in a short outing.

Treat lineup publication as an information event. Estimate a distribution over batting slots and starts *before* publication from earlier eligible lineups, opposing handedness and team habits. Update after a timestamped observation. Separate p(starts), p(qualifies under the ticket) and p(stat passes given qualification). Never assign an under win to every missed start. A final lineup plus a tweet timestamp without content cannot establish whether the published lineup was the final one. For those events, test price response alone or obtain actual versioned content.

## A more structural simulator if needed

An inning has 24 transient base/out configurations (eight base masks times zero, one or two outs). The next batter, current pitchers, fatigue, score, inning, park and rules enlarge the state. A transition includes runs, next bases and outs, whether the batting slot advances, substitutions and pitcher workload. A caught stealing can end an inning without completing a plate appearance. Handle runner-only events, force outs, double plays, sacrifice events, wild pitches, dropped third strikes and inherited runners where they affect the target. Retain lineup continuity across innings.

Estimate transition probabilities from prior Retrosheet states with pooling. For a fixed transition matrix Q and reward vector r, solving (I−Q)v = r yields expected remaining runs where absorption is proper. Use distributional dynamic programming or simulations for tails and terminal states. Validate against held-out run expectancy by base/out cell, runners advanced on singles, PA and outs distributions, relief usage, team totals, game length and margin frequencies. A simulator fitted solely to mean score can be badly miscalibrated everywhere else.

Simulate the appropriate [regular-season extra-inning runner](https://www.mlb.com/glossary/rules/designated-runner) and the different postseason format. Remember [the 2023 rule changes](https://www.mlb.com/press-release/press-release-mlb-announces-rule-changes-for-2023-season) and [the 2026 ABS challenge system](https://www.mlb.com/news/abs-challenge-system-mlb-2026). A pre-2026 umpire edge can disappear even when team strength is stable. Use structural breaks as genuine tests. Do not assume every historical change persists.

For a rare pricing discrepancy, Monte Carlo error can exceed the proposed edge. A probability near 0.5 has conditional simulation standard error about 0.5 percentage points at 10,000 independent draws. Use common random numbers for scenario differences and additional simulation near decision boundaries. Integrate over parameter uncertainty separately. More simulated games cannot add independent evidence about historical profitability.

## Where flexible ML earns its keep

A regularized linear or additive model can expose sign, scale and stability. A small gradient-boosted ensemble can discover interactions across price, park geometry, weather changes and availability. Use rolling out-of-fold components for stacking, lagged entity encodings and a calibration layer trained on predictions made without those labels. Compare a model without the price, a contemporaneous price-only baseline, and price plus the model's innovations. When a richer teacher uses expensive inputs, attempt distillation into *actually refreshable* inputs using time-honest teacher predictions. Check that this beats the simpler direct fit. Distillation does not resolve data-use restrictions or magically preserve unobserved information.

A coherent distribution model gives many quotes from one forecast. A direct, contract-specific model may do better in a narrow slice. Let held-out paired scoring, conditional calibration, achievable price quality and cost decide which is useful.
