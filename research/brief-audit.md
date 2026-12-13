# What the MLB research brief has produced

December 13, 2026 · [Current decisions](README.md) · [Source index](sources/MLB_Quant_Research/START_HERE.md) · [Setup](../README.md)

**The project can now collect MLB markets, preserve initial decisions, reconstruct historical studies, and test whether model changes help. The central economic question remains open.** No result yet combines a forecast improvement with evidence of repeatable access to the price and size. Use the research register before designing another study.

I checked the original ZIP for damaged entries and recomputed SHA-256 for both supplied files. Both matched the recorded digests. The original archive contains 19 files. Its chapter map and consolidated edition describe the same research program. The working copy keeps the MLB material, 160 bibliography entries and all 28 reference cases. The project follows the user's MLB-only scope. The reading list and alternative model examples are a menu of approaches. Individual publications and services still require verification before relying on them.

| Chapter | Work actually performed | Limits and decision |
|---|---|---|
| 00 · Selection | Kept MLB as the only active sport. [Source map](README.md#source-and-run-map) | No cross-sport evidence enters any result. |
| 01 · Opportunity | Separated probability, book payout, later mark and hypothetical cash flow in [H01](replay.md) and [C01](economics.md). | No accepted amount or attainable dollar return. |
| 02 · Odds | Pinned timestamped and historical price sources. Installed [free collection](capture.md) for [two panels of ten books](markets.md) and [public prediction markets](crossvenue.md). | Provider discovery worked. In-season coverage remains unmeasured. |
| 03 · Baseball | Matched [Retrosheet](baseball.md) games, identities, appearances and inning runs. Added [forecast vintages](weather.md). | No independent live game schedule, starter confirmation or batting-order text archive. |
| 04 · Contracts | [Settlement conventions](contracts.md) cover refunds, incomplete games and multiple markets. [H13](firstfive.md) rejects ambiguous five-inning moneylines. | Location, venue terms and exception rules remain unverified for any actual order. |
| 05 · Replay | [H01](replay.md) and [H10](reversal.md) expose delays, stale prices and exclusions. [P01](prospective.md) retains original observations, decisions and later score revisions. | Historical timestamps do not establish local receipt times. The 2016 clock remains unresolved. |
| 06 · Pricing | Compared margin-removal methods, market forecasts, movement, baseball information and [joint run-line pricing](runline.md). | No price correction has met the evidence standard. |
| 07 · Baseball models | Team Elo, [relief usage](deployment.md), [late scoring](depletion.md) and [starter strikeouts](strikeouts.md). | Predicting an appearance helped. The later economic link failed. Defer a pitch-by-pitch simulator until a simpler effect survives. |
| 08 · Mechanisms | Tested [first five vs full game](firstfive.md), [lineup events](lineups.md), [prop prices](props.md) and [temperature forecasts](weather.md). | Sparse paired quotes, uncertain order content and archive timing constrain all three ideas. |
| 09 · Inference | Annual holdouts, paired date or week resampling, sensitivity checks, [monthly updating](adaptation.md) and synchronized [portfolio intervals](economics.md). | The studies overlap and include exploratory choices. No claim of independent confirmation or family-wide significance. |
| 10 · Economics | Counted missing grades and attempted orders, modeled delays and payout costs, reconciled overlapping games and measured drawdown. | These are scenarios. No personal limits, taxes, acceptance or observed costs enter the results. |
| 11 · Literature | [H15](weekends.md) tests a published timing hypothesis on another price series. H03 and H10 test related reversal ideas. | Different books, sampling and cutoffs preclude an exact replication. |
| 12 · Cases | Ran [all supplied cases](check_cases.py) against the settlement and timing code. | Fixtures verify conventions. Actual settlement remains a separate question. |
| 13 · Operations | Installed a local LaunchAgent, bounded requests, stored raw receipts, ran [health checks and an isolated restore](health.md). | Login, connectivity and sleep matter. Local backup shares the disk. No external watchdog. |
| 14 · Adaptation | Compared fixed, expanding and recency weights in [A01](adaptation.md). Report book coverage changes on matched weekdays. | Keep the market baseline. No automatic promotion or repeated threshold tuning. |

## What to do with the next observation

1. Read `data/status.json` and compare its timestamp with the latest scheduled slot. Rebuild with `.venv/bin/python -m sportsml.schedule report mlb`. Investigate misses and integrity errors before interpreting any change in price behavior.
2. Review the first complete live slate against raw receipts. Confirm update levels, team order, schedule versions and final scores independently. Keep unidentified competition phases separate from any regular-season claim. If the paired panel is absent, report the missing book and make a separate design for a changed panel.
3. At season end reconcile the provider results with new Retrosheet records in a separate vintage. Quantify missing and changed grades before scoring a challenger. Keep P01 frozen as the comparison. Do not pool repeated looks into new independent tests.
4. Only reconsider a strategy with untouched evidence, a realistic comparison using delayed offers, a defensible settlement rule and credible capacity after costs. A failed or underpowered test belongs in the register. No account activity or real-money execution is part of the system.
