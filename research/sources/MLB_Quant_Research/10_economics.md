# 10. What the edge is worth

A useful economic result answers how much a fixed decision policy would have earned across the full set of eligible opportunities, what evidence supports its assumed execution, and how much uncertainty remains. Run the following as a **shadow ledger**. All stakes and cash flows are hypothetical. No deposits, paid data or real wagers are needed.

## Reconcile the cash flows first

Let `s` be the simulated amount accepted at decimal odds `d`, including the return of principal. For a conventional fixed-odds ticket, define `W` as the win indicator and `A` as one when the ticket settles as a win or loss, zero for a push or full refund. Let `f` be the explicit net cost charged separately from the price.

| Event | Cash movement | Cumulative ticket PnL before separate costs |
|---|---:|---:|
| Ticket entered | −s | Pending |
| Win | +sd | s(d − 1) |
| Loss | 0 | −s |
| Push or void | +s | 0 |

Only one settlement row applies after entry. The final PnL is `s(dW − A) − f`. The sportsbook margin is already in the payout. Subtracting a second estimate of vig double charges it. Record partial refunds or other contingent payouts using their actual state-specific cash flows. Keep promotions in a separate experiment.

Keep one immutable decision record for every eligible game or contract, including passes, followed by linked observations, simulated execution and settlement entries. A cancellation or grading correction reverses an earlier entry before booking its replacement. A pending ticket stays pending. At a completed horizon, total settlement receipts less entered stakes and separate costs must equal the sum of ticket PnL. While tickets remain open, reconcile reserved funds separately. Track peak simultaneous commitments and time to release.

Define turnover consistently. One useful convention divides settled PnL by all entered stakes on completed tickets, including refunded principal in the denominator. Show action-only turnover separately, as well as total PnL per eligible opportunity. An opportunity without a simulated entry contributes zero cash PnL. Keep unknown execution status distinct from an observed rejection.

## Decompose closing-line value exactly

For an identical contract, let `q` be the independent closing benchmark’s estimated win probability conditional on action. Let `a` be its estimated probability of action. The benchmark’s expected payout multiple per unit entered is `adq + (1 − a)`. With no refunds, set `a = 1`. The following accounting identity holds for any chosen benchmark.

```text
settled PnL = s a (d q − 1) + s [d (W − a q) − (A − a)] − f
```

The first component measures the entry’s value using closing probabilities. The second is the difference between settlement and that mark. It includes outcome noise, benchmark error and unexpected refunds. A positive residual could reflect information the closing panel missed. It could also be luck. Assess this across many independent events. For a realized-action attribution, replacing `a` with observed `A` is exact too, but uses future information and cannot estimate pregame expected value.

For a no-refund example, a hypothetical 100-unit entry at 2.10 and a fair closing probability of 0.49 produce a +2.90-unit mark. A win adds a +107.10 residual for +110 total. A loss produces a −102.90 residual for −100 total. No cash changes hands when the reference panel moves. If a winning payout at another sportsbook also includes margin, its reciprocal is a raw break-even threshold. Remove the benchmark’s margin before calling it fair.

At fixed entry odds, split the mark further using an independent probability `q0` at decision time. Per unit and without refunds, `dq − 1 = (dq0 − 1) + d(q − q0)`. The first term credits finding a favorable price already visible relative to other books. The second credits subsequent market movement. A model can contribute to either term through selection. Measure its incremental contribution with a paired baseline.

When the closing line or settlement terms differ, mark the original contract only if a defensible distribution prices it. Otherwise report missing marks, their share of turnover and their realized results. Never drop unmarked tickets from total PnL.

## Price the cost of waiting and failed execution

Fix a proposed amount `r`, observed decision price `d0` and subsequent hypothetical fill `s` at `d`, where `0 ≤ s ≤ r`. At the same closing benchmark the difference between immediate full availability and delayed execution is exactly

```text
r a (d0 q − 1) − s a (d q − 1)
  = (r − s) a (d0 q − 1) + s a q (d0 − d)
```

The first term values the unfilled amount and the second captures price deterioration on the filled amount. Either can be negative. For a total miss, the price term is zero and no later price is required. With 100 units proposed at 2.10, 60 surviving at 2.04, no refunds and `q = 0.49`, the initial +2.90 mark becomes −0.024. Forgone value is 1.16 and price deterioration costs 1.764. A small apparent advantage disappears despite a majority of volume surviving.

Compare immediate observation, delayed recheck, delayed recheck with a fixed minimum edge, and a simple price-only baseline on the same eligible opportunities. At each recheck use only the information then available. Report both a price change and an intentional pass when relevant. Compare daily PnL differences including zero-entry days. A selective policy can post a higher ROI while earning less in total.

[Kaunitz and colleagues](https://arxiv.org/pdf/1710.02824) document stale displayed prices and stake restrictions in a soccer study. Test whether apparent edges are largest where quotes vanish fastest. Randomly deleting the same fraction of opportunities misses that dependence. Stress larger delays, lower permitted sizes and the disappearance of the most lucrative book. The [British Gambling Commission’s operator study](https://www.gamblingcommission.gov.uk/blog/post/commercial-restrictions-by-betting-operators) documents commercial restrictions in Britain. Its observed prevalence cannot establish any particular US account’s limits.

## Capacity and uncertainty

Construct a payoff vector per game. A pitcher strikeout prop, first-five total and full-game moneyline can all depend on that starter’s performance. Aggregate variance includes twice every pairwise covariance. Replaying each market independently can conceal the loss when the starter exits early. Reprice the entire vector under common game scenarios and resample matched dates across competing policies.

Build a capacity table using hypothetical per-ticket, per-game and simultaneous exposure ceilings. Apply them in timestamp order, with a predetermined tie-break. Report marginal PnL per additional simulated unit and the largest drawdown at each scenario. Missing limits imply unknown capacity. Label any fill assumption as simulated, even where the displayed offer survives. A credible finding should withstand a conservative execution case and retain positive incremental economics after uncertainty, missing data and research costs. Otherwise describe the result as unresolved or economically negative.

## US federal sensitivity for 2026

For tax years beginning after December 31, 2025, [26 USC §165(d)](https://uscode.house.gov/us/usc/t26/s165/) and [IRS Publication 529](https://www.irs.gov/publications/p529) limit the gambling-loss deduction to the lesser of **90% of qualifying losses or wagering gains**. For a casual US taxpayer, [IRS Topic 419](https://www.irs.gov/taxtopics/tc419) discusses itemization and supporting records.

Suppose annual reportable winnings are $10,000 and qualifying losses are $9,800. Assume the full allowable deduction is incremental because the hypothetical taxpayer already itemizes. Economic profit is $200. The maximum loss deduction is $8,820, leaving a $1,180 difference between reported winnings and that deduction. At an illustrative constant 24% marginal rate, the incremental federal burden would be $283.20 and the economic result after that illustrative tax would be −$83.20.

This sensitivity takes the annual tax inputs as given. It ignores state taxes, individual filing circumstances, other deductions and any effects of adjusted gross income. Do not infer taxable winnings by summing gross payouts that include returned stakes. Keep a hypothetical tax sensitivity separate from the cash ledger. Paper results generate no actual wagering income.
