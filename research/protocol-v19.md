# H18 · Batting order and another plate appearance

December 13, 2026. Fixed before fitting H18. H17 results, its problematic provider grades and H07 were already known. The archive inspection also counted quote pairs and team posts around them. These are reused evaluation seasons. This is exploratory research, with no claim of an untouched final test.

## Prediction

Keep the DraftKings 1.5 total bases contract, conditional on starting and recording a PA. The question is whether the chance of another PA explains enough variation to improve a strong PA model and the price. Use H17's audited player games, expanding prior seasons from 2019, and identical features through D−2. Test 2024 and 2025 separately and together. Fit through 2025 for 2026 quotes. Retain the H17 boosted hit-increment kernel, absorbing 2+ state and sixth-or-later bucket. Reproduce the no-slot control before attribution.

Fit a second boosted continuation hazard with slot as an additional ordered predictor. Retain prior role, handedness, home, opposing team, PA index and prior bases. For each slot run the entire stopping recursion, then average terminal distributions under a learned nine-way distribution over slots. No resampling a new slot each PA. Use shallow histogram boosting with fixed H17 settings for slot assignment, benchmark against shrinking multinomial logistic regression and uniform. Separately score a diagnostic with the completed game's actual initial slot. This oracle may include late changes even when a team posted. Never use it for orders, deployment or a headline return.

Score slot likelihood, absolute error in expected slot, conditional continuation (especially reaching PA five after four while still short), final binary and categorical loss, ranked score, calibration and season stability. Compare against H17 direct, PA and stack predictions. Inspect large role surprises (absolute difference of at least two slots from model expectation) and direction, without selecting trades from this retrospective split.

## Prices and information

Keep H17's price-only panel and quote times. For each quote freeze all nine slot scenarios and the prior-only mixture before joining evaluation slots or results. Replace only the boosted PA contribution in the H17 stack, retaining its fixed development weight. Refit the unchanged H17 pricing controls and full models for both stacks on the identical March–April 29 SmartStake cohort. Follow H17 grade diagnosis, accepting same-game Retrosheet totals for missing or conflicting provider results only after the remaining gates pass. Keep unresolved and void rows. Evaluate May–June with no threshold search. Reuse the 1% intent, delayed unchanged-or-better limit, late mark, 1% cost and extra 2% profit haircut rules. September has no comparable post clock and remains outside this study.

Match publication evidence by event ID, own team and Eastern date. Require a post and observable unique link before the quote minute begins. This indicates publication only. As a separate event study, measure movement in paired no-vig over prices from the nearest clean minute on each side within 15 minutes of an unambiguous own post. Compare movement to the oracle minus integrated PA probability, including direction and the error of a unit response versus zero movement. Condition explicitly on later H17 selection, liquidity and verified starts. No causal interpretation. No historical feed supplies a verified pregame slot.

## Inference

Use H17 paired season-stratified calendar blocks, 4,000 draws, seven and fourteen days, ten active blocks minimum. Negative mean loss differences favor the new method. Holm-adjust four primary seven-day comparisons jointly. They are integrated versus H17 boosted PA, oracle versus integrated, revised full versus H17 full with common grade policy, and revised full versus market controls. Assign p=1 if underpowered. Report mechanism diagnostics separately. No replacement of P02 without fresh prospective evidence.
