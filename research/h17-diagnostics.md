# H17 · Why the apparent baseball gain is fragile

December 13, 2026 · [Protocol](protocol-v18.md) · [Quote construction and attribution](tbquotes.md)

**A likely one-day error in archived outcomes changes which games get scored.** This post hoc audit uses the frozen 2026 DraftKings forecasts. The first comparison preserves every primary exclusion and decision. Differences below are paired mean binary log losses on verified grades. Negative favors the first forecast. Raw denotes the margin-removed over probability, market the price-only correction and full the correction with baseball.

| May–June | Graded / decisions | Baseball − raw | Full − raw | Full − market |
|---|---:|---:|---:|---:|
| All | 2,053 / 2,446 | −0.000764 | −0.001119 | −0.000114 |
| Listed start has same UTC and Eastern date | 1,774 / 1,819 | +0.001303 | −0.000651 | −0.000050 |
| UTC date one day later | 279 / 627 | −0.013907 | −0.004094 | −0.000520 |
| Paired update after 4–6 minutes | 542 / 611 | +0.001736 | −0.000264 | −0.000090 |
| No paired update in that window | 1,511 / 1,835 | −0.001660 | −0.001426 | −0.000122 |

SmartStake and Retrosheet disagreed on 308 totals across 82 games, reversing the winning side 185 times. Of these discrepancies, 291 occurred after UTC date rollover. Where the hitter had one appearance record on the adjacent date, **292 of 300** provider totals matched the next day's total, versus 52 of 221 the prior day. Development showed a similar pattern (39 of 42 next-day matches). This implicates a date mismatch but cannot establish the publisher's internal process.

Accidental agreement across games can disproportionately retain common totals such as zero. After rollover, verified overs ran 33.7% against raw 42.6%. The entire apparent baseball gain depends on this stratum. Letting each of the 389 unresolved decisions count as over, under or excluded bounds full minus raw at −0.00477 to +0.00361. These are worst-case sensitivity bounds, separate from sampling uncertainty.

## What else drives the primary result?

* March–April development price deciles put the tails below 38.22% and above 47.93% raw. The middle supplied 71% of the full improvement. The high tail graded only 170 of 257. The market-only correction already contributed 90% of the overall gain. When baseball favored an over relative to raw, full minus raw was +0.000033 across 309 grades, versus −0.001323 on the remaining 1,744.
* Of 282 graded hitters, 236 repeated. Equal hitter weights gave full minus raw −0.002010. Omitting one hitter at a time gave −0.001230 to −0.001000. Neither check addresses shared dates or selective grading.
* Of 611 updates, 376 left fair probability unchanged. Among 235 moves, 123 pointed toward baseball and 119 toward full, with only 102 finishing closer to full. Repeat availability selects a different sample.
* All five intended units were unders after UTC rollover. Three grades conflicted and two were missing. Immediate hypothetical settlement spans −5 to +5.38 units. Two updates were absent and one offered less, leaving two unresolved units spanning −2 to +2.34 at requested prices. **The prespecified rule therefore settles zero units.**

September's separate eight-date PropLine sample graded 684 of 765. Full minus raw was +0.000039 and flipped to −0.000201 with equal hitter weights. Baseball's low-tail loss (+0.009904 on 114 grades) offset gains elsewhere. No delayed quote sequence was available.

## Sensitivity using Retrosheet alone

Keep the exact game and hitter IDs, participation rules and locked prices. Allow the 308 conflicts and 73 missing provider grades to use same-game Retrosheet totals. Leave all original grades and training coefficients untouched. **52.0% of the 381 added outcomes were overs**, compared with 39.5% originally. The apparent baseball gain reverses.

| Exploratory scores | Graded | Baseball − raw | Full − raw | Full − market |
|---|---:|---:|---:|---:|
| May–June | 2,434 | +0.002759 | −0.000155 | −0.000013 |
| September | 689 | −0.000093 | +0.000008 | −0.000372 |

Simple recalibration scored better than full in May–June (0.676660 vs 0.676790). Immediate paper settlement lost 2.88 units across five intentions. The delay rule removed three losses, leaving +0.12 units on two decisions in a single weekly block (+0.0776 after stress). Neither the sign change nor this sample establishes an execution benefit. This sensitivity cannot undo selection in training, verify a book's settlement or provide independent replication.

### Changing the training labels too

December 13, after discovering the date pattern. As a second post hoc check only, refit the same price models with 1,198 same-game Retrosheet labels through April 29. Keep the original baseball inputs, priors, dates and payout rule. On 2,434 eligible May–June grades, log loss was .676945 raw, .676650 for recalibration, .676871 for the market controls and .676869 with baseball. The latter beat raw by .000164 on the separate 689 September grades. Neither period is fresh evidence. The May–June refit selected ten initial intentions but kept the same two delayed outcomes.

Omitting one of the six development weeks in turn moved the baseball logit coefficient between .0059 and .2101 around a full refit estimate of .1371. Across those six fits the median per-quote probability range was 1.49 percentage points, reaching 2.28 points at the 90th percentile. Each of the original five intentions survived in only two to four refits. These deletion checks measure training sensitivity, not confidence intervals. The frozen P02 coefficients are unchanged. See the [aggregate diagnostic](runs/h17-diagnostics.json).

Run `.venv/bin/python -m sportsml.gradeaudit` after H17 to reproduce `data/study/diagnosis.json` from the frozen ledger and pinned archives. [Audit code](../sportsml/gradeaudit.py).

The [source notes](tbquotes.md) credit SmartStake and PropLine under CC BY 4.0. This audit aggregates matched prices and compares reported totals to adjacent games solely for diagnosis.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
