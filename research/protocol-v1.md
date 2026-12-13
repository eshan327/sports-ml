# Moneyline tests v1 · 2026-12-13

Written after schema and coverage inspection, before calculating price-linked returns. This is a local design record, with no third-party timestamp or guarantee of an untouched sample. All tests are exploratory. Preserve failures. A new parameter search gets a new ID.

## H01 · Slow retail response

At 120, 90, 60, 30, 15 minutes before scheduled first pitch, compare DraftKings with the median home probability from FanDuel, BetMGM, Caesars and Fanatics. Require at least three of these four. Use proportional two-way margin removal per book. Require complete open main pairs with both sides updated within two hours, overround 0–10%. Treat conflicting latest records as unavailable. Exclude unstable start times, duplicate matchups and ambiguous identities. Never infer availability from a future row.

Measure whether the gap predicts DraftKings' no-vig probability change by five minutes before start versus no change. Use the first eligible panel per game for this diagnostic. Check a probability halfway to consensus. Separately take the first signal per game with reference-implied net return ≥1% on either raw side. Record all attempted games including failures. At 60 seconds require the paired target still available at the decision price or better. Credit only the requested price. Check immediate and five-minute alternatives, a 30-minute freshness limit, power de-vig, and 1% cost per unit of turnover. Show closing reference value, price survival, outcome economics and independent date count separately. No favorable substitution or future-best book selection.

## H02 · Incremental information in team form and drift

Use the TeamRankings consensus series at 180 and 60 minutes before schedule. Fit annual expanding logistic corrections to the 60-minute market logit using completed prior seasons from 2018 onward. Begin evaluating in 2021. Compare unadjusted market, market recalibration, Elo alone, recalibration plus Elo disagreement and the preceding price movement. Use the same games for all methods. Primary endpoint is paired out-of-sample log loss against recalibration. Check Brier and yearly stability. These prices cannot support a named-book payoff claim.

## H03 · Did the market overreact?

For the 2026 regular season, use the separate DraftKings open and close fields. Fade a no-vig home probability move of at least 0.03 in absolute value at the published closing payout, one unit. Compare the same games' opposite side and unconditional home. Evaluate open, close and halfway probabilities. A final price is identified retrospectively and timestamps are missing. This is a diagnostic upper bound on timing knowledge, never a tradeable decision rule. No optimizer.

## Shared accounting

Only unambiguous date and ordered team joins to Retrosheet. Require standard completed games, both scores matching where available. Disclose excluded games. Synthetic action moneyline including extras, no pitcher conditions. Historical results use one unit, no compounding. Resample dates or weeks together, paired where scores are compared. Report uncertainty, missing labels and proxies. Do not treat overlapping games or variants as independent discoveries. A positive return cannot establish availability, capacity, a personal edge or permission to wager. A viable candidate would require fresh replication and a prospective audit before any economic conclusion.
