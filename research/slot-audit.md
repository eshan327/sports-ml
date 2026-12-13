# D02 · Who gets a fifth plate appearance?

**December 13, 2026 · Exploratory historical audit.** Keep [H18](h18.md), P02 and P03 unchanged. If we revisit continuation, first test the probability of another turn for the slot against simple recalibration. There is much less data to estimate the chance a different batter takes that turn.

Of 43,855 starters still below two total bases after four plate appearances (PAs), **31,631 never saw their slot come up again**. Of the remaining 12,224, a different player took 723 fifth turns. The original starter continued in 11,501 cases. Thus 27.87% of slots returned and 94.09% of those turns went to the starter, giving 26.23% continuation overall. The H18 forecast averaged 28.66% using inferred slots and 28.75% using the final recorded slot in hindsight.

## Where continuation differed

Each row uses the starters still at risk in that group. "Retained" divides starter fifth PAs by returning slots. "Observed" divides those PAs by all at risk. The last column averages the H18 hindsight probability over that same risk set. Home/away and batting position are separate partitions.

| Group | At risk | No turn | Slot returned | Replaced | Starter PA5 | Retained | Observed | H18 actual slot |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 43,855 | 31,631 | 12,224 | 723 | 11,501 | 94.09% | 26.23% | 28.75% |
| Home | 21,082 | 16,377 | 4,705 | 315 | 4,390 | 93.30% | 20.82% | 25.19% |
| Away | 22,773 | 15,254 | 7,519 | 408 | 7,111 | 94.57% | 31.23% | 32.06% |
| 1 | 5,725 | 2,854 | 2,871 | 133 | 2,738 | 95.37% | 47.83% | 45.15% |
| 2 | 5,667 | 3,309 | 2,358 | 110 | 2,248 | 95.34% | 39.67% | 42.34% |
| 3 | 5,506 | 3,603 | 1,903 | 100 | 1,803 | 94.75% | 32.75% | 35.43% |
| 4 | 5,540 | 4,048 | 1,492 | 91 | 1,401 | 93.90% | 25.29% | 28.19% |
| 5 | 5,298 | 4,118 | 1,180 | 73 | 1,107 | 93.81% | 20.89% | 23.39% |
| 6 | 4,919 | 4,009 | 910 | 77 | 833 | 91.54% | 16.93% | 19.33% |
| 7 | 4,369 | 3,689 | 680 | 60 | 620 | 91.18% | 14.19% | 17.53% |
| 8 | 3,770 | 3,281 | 489 | 39 | 450 | 92.02% | 11.94% | 17.02% |
| 9 | 3,061 | 2,720 | 341 | 40 | 301 | 88.27% | 9.83% | 16.85% |

Home slots returned 22.32% of the time versus 33.02% away. The home forecast with known slot exceeded observed continuation by 4.36 percentage points, compared with 0.83 away. It undershot for leadoff hitters and overshot most at slot nine. A missing bottom ninth or a walk-off can reduce home opportunities, as illustrated by [this simulator’s stopping logic](https://github.com/renenunezg/mlbmodel/blob/a132420abf610532546a9c9a35cabed51f2daf2c/v2/simulator/game_sim.py#L202-L226). This audit does not isolate their effects.

H18 predicts continuation directly. Its errors cannot be apportioned between slot recurrence and replacement from these event counts. Seeing a different batter tells us neither the reason for removal nor when it happened. If the slot never returns, a removal could go unobserved by this measure. The rows share teams and games, and these seasons already informed H18. No significance, new predictive gain or economic value is claimed.

## Reconstruction

The [slot accounting in Batting Order Lab](https://github.com/fernandogg2004/MLB-lineup-optimizer/blob/cd5f45565a479aca07ff260a3b98154c45415247/src/batting_order/engine/markov.py#L197-L219) suggested counting opportunities by position. Here the observed fifth turn for slot $s$ is team PA $36+s$. Within each accepted 2024–25 team-game, sort Retrosheet PAs by play number and check every batter, including substitutes, against the cyclic slot. Exclude all affected at-risk starters if any slot disagrees, as might happen when batting out of order. **Zero starts were excluded.**

The [offline audit](../sportsml/slot_audit.py) checks six input hashes, aligns the starter rows with H17 keys, dates, outcomes and H18 controls and slots, and independently reconstructs who was still short after PA four. It checks those indices and fifth-PA labels against H18’s saved steps. Realized slots and future appearances are hindsight evidence only. There is no refit or price selection.

With the H17 and H18 caches available, run `.venv/bin/python -m sportsml.slot_audit` to recompute and verify the [aggregate snapshot](runs/slot-audit.json). This is optional and offline.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
