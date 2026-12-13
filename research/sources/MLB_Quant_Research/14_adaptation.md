# 14. Find out when the edge changes

Suppose the average advantage over a later consensus price drops from 1.4% in April to 0.3% in June. Before retraining, find out whether the model got worse, the market got faster, or the project started observing different games. Each explanation calls for a different decision. Keep a reference forecast running long enough to tell these stories apart.

## Separate the changes you can observe

| What changed? | Diagnostic on comparable decisions | Useful response |
|---|---|---|
| Data quality | More unmatched games, missing paired sides, delayed batches or identically repeated quotes at one vendor | Quarantine the affected observations. Repeat the comparison on intact feeds. |
| Opportunity mix | More favorites, later snapshots, fewer independent books or fewer outdoor parks | Reweight to an earlier mix where there is overlap. Report changes in coverage separately. |
| Game outcomes | More runs, earlier starter exits or wider errors even in a baseball-only reference model | Re-estimate the relevant component and preserve a long-history comparison. |
| Market pricing | The baseball feature still predicts outcomes but the current consensus now captures the effect | Measure incremental predictive value after conditioning on the market again. |
| Execution | Forecast quality holds, yet the discrepancy disappears sooner or the eligible quote survives less often | Re-evaluate the feasible delay and size. Retire opportunities that require unavailable speed. |
| Economics | More gross edge among selected opportunities, lower net return per observed slate | Decompose changes in price, acceptance assumptions, concentration, volume and cost. |

Do the first two checks even when results improve. Losing a feed that covered difficult games can make every remaining model look smarter. Compare the full scheduled universe, the common subset and the rows lost or gained. Bucket by predecision information. Group related offers from a game before interpreting a change in sample size.

**A useful arithmetic check.** Suppose early and late snapshots once represented 60% and 40% of opportunities. Each group averaged 2% and 0.5% advantage over a later reference respectively. The combined figure was 1.4%. At a 20/80 mix the same conditional performance gives 0.8%. Of a decline to 0.3%, 0.6 percentage points can be reproduced by the mix alone. Investigate the remaining 0.5 points within comparable groups. This decomposition depends on the reference period. If early snapshots vanish completely, that group's current performance is unknown.

With many features, train a simple classifier to distinguish past observations from recent ones, holding out entire slates. Exclude dates, labels and identifiers that reveal the period trivially. Inspect which covariates separate the samples. A high separation score identifies a population change. It does not establish economic damage. [Rabanser, Günnemann and Lipton](https://proceedings.neurips.cc/paper/2019/hash/846c260d715e5b854ffad5f70a516c88-Abstract.html) compare practical approaches to detecting dataset shift.

## Test the update rule itself

Maintain a frozen reference with fixed parameters and feature definitions, a current production policy for paper decisions, and at most a few serious challengers. The frozen reference still sees today's legitimate inputs. Score all versions on the same observations before incorporating newly available labels. A useful challenger could keep the projection model fixed and update only how much weight it gets relative to the market.

For example, let `q` be the contemporaneous probability from other books after removing their margin. Let `s` be a baseball forecast. Try

```text
logit(p) = logit(q) + a + b × [logit(s) − logit(q)]
```

At zero intercept, `b = 0` uses the market and `b = 1` uses the baseball forecast. A smaller fitted weight can be appropriate even when the baseball forecast improves, if the market improves faster. Estimate the parameters using earlier out-of-sample predictions, regularize toward a defensible baseline and record uncertainty. Fit on the eligible universe before filtering for large discrepancies. Otherwise the sample used to estimate the weight changes whenever the policy changes. [Online logistic recalibration research](https://arxiv.org/abs/2110.06866) offers a more formal starting point.

A simple comparison can include expanding history and exponentially weighted history. With a half-life of `h` days, an observation aged `d` days gets weight `2^(-d/h)`. Distinguish calendar time from game opportunities. A full offseason should not accidentally erase the evidence for a stable park effect. Conversely, dozens of pre-injury appearances may deserve little weight when estimating a returning pitcher's workload. Report the weight concentration via `(sum w)^2 / sum(w^2)` and remember that dependence can reduce effective information further.

Evaluate a candidate update schedule by replaying the entire rule over several historical periods. At each origin, use only available results, estimate weights, freeze predictions, record decisions and advance. If the system chooses its own window, the window selection must also occur inside that replay. Selecting the best horizon using the whole history gives the updater information it will never have in production.

## Decide what can change automatically

Permit automatic refits under an already evaluated rule when data checks pass. A previously tested fallback can abstain or revert to an established baseline when a required input disappears. A new model family, new source, different decision horizon or changed economic target starts a shadow comparison. Keep the earlier policy observable even after promotion so that future failures have a counterfactual.

For each comparison, record paired forecast loss on common games, expected and realized net economics over the union of opportunities, volume and the subset where the policies disagree. Treat abstention as zero exposure when reporting returns per eligible slate. Report return on amount risked separately. A challenger can win on average accuracy and still lose money through the few selections it changes.

Specify the smallest improvement that matters and a review schedule before seeing the results. For repeated examination of a fixed pair of sequential forecasts, [Choe and Ramdas](https://arxiv.org/abs/2110.00115) develop time-uniform inference for score differences. A bounded score such as Brier loss simplifies that setup. Verify the method's assumptions for timing, overlapping games and delayed observations. A confidence sequence for one pair gives no blanket protection for repeatedly inventing challengers. With sparse evidence, keep both versions running and leave the comparison unresolved.

## Learn across seasons without endlessly tuning

Keep a dated baseball rule and measurement history. For instance, [2023 brought new rules on the timer, shifts and bases](https://www.mlb.com/news/mlb-2023-rule-changes-pitch-timer-larger-bases-shifts), while [2026 introduced ABS challenges](https://www.mlb.com/news/abs-challenge-system-mlb-2026). Check the specific affected quantities. A change to called strikes warrants revisiting umpire effects. It gives little reason on its own to discard prior evidence about ballpark dimensions.

Every new idea should identify its nearest predecessor and explain what new evidence could change the earlier decision. A failed relief-fatigue signal revisited after obtaining timely bullpen data is a meaningful replication. Changing the threshold on the same exposed April sample counts as further exploration. [Dwork and colleagues](https://arxiv.org/abs/1506.02629) explain why adaptive reuse can undermine holdout validity. Preserve negative results and tell future sessions which periods have already shaped the design.

When transferring to another market, carry over the research method and test the economic premise again. A baseball full-game model might inform the first five innings. The shorter contract changes pitcher exposure, tie probability and settlement. Rebuild the target and benchmarks, then compare a model learned solely on the new market with one borrowing information. A transfer earns its place only if it improves future performance at the new market's actual decision times.

A useful periodic report ends with a decision and the evidence that would reverse it. For example, keep the frozen model, suspend the price-lag hypothesis on one feed, and revisit it after a fresh sample of synchronized observations. A system that can preserve an unresolved question and stop spending scarce observations on an invalid one has learned something actionable.

## Which information is worth refreshing?

A feed can die gradually while its requests still return HTTP 200. For each source track the last successful *new observation*, typical delay relative to the decision, counts by contract and book, entitlement and remaining credits. Compare with what was scheduled, including off days. A good test of independence is to remove each provider for an entire month of replay. Estimate changes to available opportunities, reference quality, delayed price survival, realized economics and time spent recovering. Test simultaneous loss of sources that share an upstream feed. Recheck terms when adding new markets, not just new hosts.

Evaluate the marginal value of a call. On dense historical paths, recreate the sparse polling policy available for free, including failures and omitted books. Compare an extra afternoon snapshot with an extra review near first pitch using only information known at the scheduling decision. Reserve a randomly sampled control group of ordinary games. Without it, a scheduler that observes only high-disagreement games may conclude that disagreement is increasing across the league. Record the probability of sampling each group. Known positive probabilities permit inverse-probability diagnostics, though extreme weights can dominate. No weighting scheme recovers groups never observed.

For a new market, a useful low-cost comparison starts with a small coverage probe and hand-graded edge cases. Establish the unit payoff and observation clock, run the simplest market benchmark, then test the existing pipeline in shadow mode. If a new feature does improve the score, measure its value after realistic acquisition costs and stale-input failures. This tells the next research session which extension was actually worth keeping.
