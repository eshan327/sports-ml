# 6. Price discovery, fair value and cross-market information

## What exactly are we estimating?

For a given offered side, distinguish the probability of winning given a decision, the probability of a decision at all, the probability an attempted quote remains available, the next independent market mark, and the realized net return. Using one number for all five creates misleading rankings.

For American price A, decimal d = 1 + A/100 when A > 0 and d = 1 + 100/|A| when A < 0. Zero and malformed values need explicit handling. Keep raw strings, since a displayed even line, missing value, fractional quote or an exchange cent price can parse to the same number.

With win, loss and refund probabilities w, l, r summing to one and no commission, expected profit per accepted unit is w(d−1)−l = wd + r − 1. Break-even w/(w+l) = 1/d if w+l > 0. The price already embeds the book's margin. Subtracting hold again double counts the cost. Subtract additional real expenses separately. When rules are asymmetric, compute each contract's actual payoffs across states rather than forcing complementary outcomes.

## Extracting a benchmark from prices

Take a **single contemporaneous, exhaustive, mutually exclusive set of outcomes** under identical rules, conditional on the same refund event. Let u_i = 1/d_i and S = sum u_i. S−1 is overround, distinct from an operator's realized revenue fraction. Reasonable competing estimates include:

- Proportional normalization p_i = u_i/S. Transparent, easy to audit.
- Additive p_i = u_i − (S−1)/n. Can assign negative probabilities, especially in long tails.
- Power adjustment p_i = u_i^k where sum u_i^k = 1. For valid prices a monotone scalar root suffices. This changes the favorite–longshot relation.
- Common logit shift p_i = logistic(logit(u_i)−c). Solve for c such that the sum is one. This imposes a common change in odds space.
- Historical calibration of price and margin effects by product, book family and time, with shrinkage toward a simple baseline. Estimate entirely within earlier observations, including any bin boundaries.

[Clarke, Kovalchik and Ingram](https://doi.org/10.11648/j.ajss.20170506.12) compare margin corrections. The existence of alternatives is a reason to measure sensitivity. No cross-sport winning formula follows. A one-sided home-run ladder is underidentified without assumptions about hold. A 1.70 over at 1.5 cannot be paired with a 2.35 under at 2.5. Independently chosen best prices across books are an opportunity set, never an ordinary book pair.

A useful margin stress test under nonnegative side-specific shading is an interval. For a two-way complementary pair, q may plausibly lie in [1−u_away, u_home]. This is an assumption about markups, not a confidence interval or a bound on truth. If candidate value flips under tiny reallocations within ordinary spreads, quantify that dependence. A negative-width interval is a reconciliation trigger.

## Three independent comparisons

1. **Reference now.** Estimate fair probability without the offered book and its suspected rebrands, mirror feeds and derivatives of its quotes. Do the same for future reference marks. One independent source may be better than ten copies. Use matched observations, common coverage and cross-fitted weights.
2. **Future mark.** Forecast the same contract at a later fixed horizon, or a well-defined last genuinely pregame reference. Prediction of the target book itself is useful for operations, but mechanical convergence toward a stationary consensus does not imply the consensus will move or predict results.
3. **Actual outcomes.** Evaluate probability accuracy and dollar PnL including pushes, voids and missing cases. Closing consensus can have its own errors conditional on selection. A matched outcome test can dispute a seemingly profitable mark.

When possible keep an independent reference panel held out of the signal entirely. Examples of benchmark contamination include averaging a target book into its own reference, using the target to identify a later main line, estimating book quality from the same outcomes being evaluated, and weighting history by a future book's eventual survival.

## Constructing a market state

A simple robust center of paired no-vig probabilities across pricing families is often difficult to beat. Compare medians, trimmed probability means, median logits, a prior-season quality-weighted estimator and learned stacking with convex weights. Estimate weights only with old forecasts and results. The books quoting unusual alternate strikes see different outcome distributions. Raw book-specific Brier scores are not comparable unless matched by game, line, cutoff and sample. Include an intercept and calibration slope in a benchmark when a residual signal could simply be price bias.

Estimate dependency by synchronized identical changes, lagged responses to innovations, quote cadence, shared suspensions and correlation in price residuals after removing the common market. Use observations from the training period. Similar movement around major news is insufficient evidence of copying. Compare a conservative family grouping, the publisher's grouping, and leave-one-family-out tests. The estimated incremental number of independent voices can be tiny.

For a more structural model consider a latent logit x evolving in irregular time. For venue j at event time t:

~~~text
x(t) = x(previous) + drift(features) × elapsed + news_jump + process_noise
z(j,t) = x(t − delay_j) + bias(j, price, period) + family_shock + measurement_noise
~~~

Allow time-varying dispersion and heavier tails near lineup posts and market reopenings. An unchanged quote should not be counted as a fresh independent measurement each second. Model partial refresh, stale age and correlated errors. Unknown delays and true jumps are confounded. Compare the filtered posterior available then with a simple latest-state median. Smoothing backward from later quotes leaks. Identify level via a constraint on biases or a reference prior. Calibration to game outcomes anchors the otherwise latent market scale. A very elaborate price filter can learn vendor batch schedules alone.

A useful diagnostic for leader estimates is the change in **other** independent books after a source makes a distinctive move, conditional on their own past, common drift, clock bins and the source's normal refresh rate. Cross-correlation on forward-filled levels usually rewards fast polling. Use innovation differences, interval-censored ordering, ties inside the clock uncertainty band, shuffled source labels within time and volatility strata, and alternate data sources. Include both the probability of any update and the conditional direction/magnitude.

## Modeling the residual and the path

For decisive outcomes, one starting model is

~~~text
logit P(home | decisive, information at t) = logit(q_panel,t) + f(X_t).
~~~

The offset encodes a strong prior. Fit a simple learned intercept/slope alternative, then regularized features and a nonlinear correction. A null correction should exactly reproduce q. Test this on a held-out batch with new offsets. In [statsmodels GLM prediction](https://www.statsmodels.org/stable/generated/statsmodels.genmod.generalized_linear_model.GLM.predict.html), pass the correct new offset explicitly with new exogenous data. Keep prediction-time logits finite. Some boosting APIs add raw margins while others expect base probabilities. Unit test a constant model. Estimating an outcome residual directly by least squares may produce invalid probabilities near boundaries.

A separate target is the change in independent consensus logit. Convert the *distribution* of future logits back to probability before computing dollar value. The logistic function of the mean logit generally differs from mean probability. Predicting a direction, expected change, distribution of intraday maxima, and hazard of losing an offer answer different questions. A later best price is an oracle upper bound unless a stopping policy could identify it in real time.

Negative adjacent return correlation can arise even under efficient latent prices. If z_t = x_t + e_t and independent observation errors have variance v, then the covariance of adjacent changes contributed by the errors is −v because they share the middle error with opposite signs. Check reversals using non-overlapping windows, another independent panel for the response, and simulated rounded random walks sampled on actual vendor clocks. A reversal in a reported quote need not be tradable.

## Strike and period consistency

For nonnegative integer Y, let S(k) = P(Y ≥ k). Then P(Y=k) = S(k)−S(k+1), E[Y] = sum over k≥1 of S(k), and E[Y²] = sum over k≥1 of (2k−1)S(k). The tail must be nonincreasing, but its curvature need not be monotone. Weighted isotonic fits or a hierarchical discrete distribution can reconcile noisy paired thresholds. Two central thresholds alone do not identify variance. Bound missing probabilities where possible and stress the remaining tail with multiple plausible priors. An alternate-line quote can be far from a symmetric-margin price.

For an over at integer k under a standard push rule, the conditional win probability is S(k+1)/(1−P(Y=k)). A half-line directly identifies a survival probability after de-vig. If the close moves from over 7.5 to over 8.5, these closes price different events. Recover the original strike from contemporaneous alternatives or a separately scored distribution, bracket it, or mark value unavailable. Do not assume that a run always has a fixed dollar value.

If F5 home moneyline is refund-on-tie, multiply its decisive probability by estimated non-tie chance before comparing unconditional state probabilities. The difference between full-game logit and F5 logit contains starter duration, tie structure, late offense, home batting opportunities and relief. Build a conditional mapping and test residuals. Literal subtraction does not isolate bullpen value.

## Optional market inversion

One can fit latent home/away scoring intensities, dispersion and common park/tempo shocks to several market probabilities by minimizing weighted pricing errors plus regularization to historical priors. Identify which parameters are constrained by which strikes. Use posterior draws or profile likelihood to expose non-identification. With only a moneyline and one total, a rich distribution is mostly imposed. Price a held-out run line, one-run mass or first-five total. Compare the error to a simple empirical mapping learned on previous slates. If the held-out contract influenced parameter selection, tuning or contemporaneous inputs, label the exercise accordingly.
