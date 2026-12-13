# A01 and P01 · December 13, 2026

## A01 · Does adapting the weight on team strength help?

Chapter 14 follow-up to H02. The 2021–23 results have already informed the design. Reuse the same −60 minute consensus and Retrosheet universe, 2018–20 initialization. Estimate a single bounded blend of market and Elo logits, no intercept. Minimize summed Bernoulli log loss plus 50 times the squared Elo weight (prior centered on the market). Compare a frozen 2018–20 weight, a calendar-month expanding update and a calendar-month recency update with a half-life of 2,430 eligible games. Weight tied dates equally by the count of games on strictly later dates. Use game count to avoid offseason decay. Require at least two calendar days of lag at each origin. No choice of tuning parameter from the results.

Primary comparison is recency minus raw market log loss with paired ISO week resampling and annual splits. Also check expanding, frozen, Brier, weight concentration, calibration by pregame favorite strength and quotes older than one hour. A candidate must gain at least 0.0002 average log loss with the interval below zero and improvement in each season to warrant a fresh trial. Consensus has no attainable payout. These are forecasting diagnostics only.

## P01 · Scheduled observation policy

H04 continuation. Record the original board and proposed side, price and proxy return on every eligible 18:00 scheduled MLB receipt before the minute ends. Keep incomplete panels. No late reconstruction of decisions. Track the same event ID, home, away and exact scheduled instant at 18:05 and 18:50. Separate unchanged update times, new book times, new market times and invalid clock sequences. Score the halfway forecast versus no change at 18:50 on comparable targets and report refreshed quotes separately. Count delayed prices at least as good as requested as observations only.

Use subsequent completed MLB score snapshots to assess the raw target and three-book reference probabilities on matched initial boards. Require the same identity and start, no competing completed score or later retraction, and a decisive result. Keep scores separate from price selection, report missing or disputed labels explicitly. No automatic inference of season type, innings, terms, fills or dollar P&L. Keep unclassified observations exploratory. No promotion from this mixed pool.
