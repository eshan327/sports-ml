# H11 · Does the moneyline improve a run-line forecast?

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

**The three-market model did not reliably beat a calibrated run-line forecast.** We tested whether removing the margin from full-game moneylines and totals adds information about the chance of covering a ±1.5 handicap. See the [design](protocol-v10.md), [results](runs/runline.json) and [source and eligibility notes](history.md). This reuses the H02 and H03 samples.

| Lower log loss is better | Games | Raw run line | Recalibrated | Plus handicap sign | Plus win and total signals |
|---|---:|---:|---:|---:|---:|
| 2021–23 consensus | 4,594 | 0.672717 | 0.672390 | 0.672376 | 0.672510 |
| 2026 DraftKings close | 2,376 | 0.676698 | 0.677444 | 0.677431 | 0.676582 |

In the earlier period we lost 1,489 of 6,083 games when requiring all three complete markets with no more than six hours since the last record. Estimates use the most recent eligible state one hour before scheduled start, with the latest update blocking any earlier price if invalid. The logistic regressions use only preceding seasons. For the 2026 transfer test we froze the 2018–23 coefficients and used three published closing fields that need not have been observable together.

Against the sign-adjusted model the joint model's change in mean loss was +0.000135 in 2021–23, with a weekly 95% bootstrap interval of −0.001035 to +0.001340. It was −0.000850 in 2026, with interval −0.001748 to +0.000090. Neither comparison rules out zero. No retained pair violated the necessary ordering between a home win and a home cover at the relevant handicap.

**Winning more than half of a set of bets can still lose money.** At the 1% expected net return threshold the sign-adjusted model passed on every game. The joint model triggered on 124 games across 84 dates. It won 70 and lost 54 at the original American payouts. Net was −8.55 simulated units, or −6.89% with a 95% interval of −18.63% to +3.58%. An additional 1% cost per unit takes the net to −9.79. April and May contributed 75 of 124 selections. These estimates ignore any inability to transact at the final published price.

Rebuild with `.venv/bin/python -m sportsml.runline` after preparing historical prices and baseball labels. Inspect `data/runline/forecasts.json` and `data/runline/decisions.json`. Future observations should compare prices captured together, including the original signed line and each market's individual update time.
