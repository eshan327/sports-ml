# H07 · MLB prices around public lineup posts

## H07b exploratory extension, December 13, 2026

Recorded after observing the H07 result of only four games with complete fresh triplets and inspecting missingness by mark, before counting within-window revisions. Preserve the [original protocol](protocol-v5.md). No change to the main study.

Measure event intensity in the full 717-game selected set, including games with no matching updates. Use DraftKings over 1.5 total bases only. For each 150-second interval [−150, 0), [0, +150), [+150, +300), [+450, +600), count whether the game recorded any valid main over quote, then whether any player recorded an absolute raw implied probability revision ≥1 point from its immediately preceding valid main state within 150 seconds. Ignore tied copies, break continuity at conflicts, alternate lines or suspended states. A zero means no qualifying record, with unknown underlying sportsbook availability. Compare incidence across the post against the pre-window and later-window controls with H07's date bootstrap. For each player's first such post-window revision, take the last state before +600 if valid and observed during [+450, +600). Report how many are observable and retain at least half the initial signed move compared with the original quote. No substitution, margin removal, forecast, profitability claim or reinterpretation of missing states as valid prices.

## Results and decision

**Prioritize measuring the first 150 seconds around a post. Defer a trading hypothesis.** A surge in recorded one-sided revisions coincided with the post. The paired study had almost no usable coverage. No strategy was graded.

### H07 · The paired study failed its coverage check

[SmartStake MLB Lineup Reactions (2026)](https://huggingface.co/datasets/SmartStake/mlb-lineup-reactions/tree/94c5b194a8d12c7f3a560a7c9569c28c7524d019) supplied 85,030,536 records across 1,321 games, March 25 to July 17. Its [data card](https://huggingface.co/datasets/SmartStake/mlb-lineup-reactions/blob/94c5b194a8d12c7f3a560a7c9569c28c7524d019/README.md) reports gaps on May 26 and June 20–29. The 2,456 posts had 2,624 links to games. We found 148 posts associated with multiple games, removed all 192 games they touched, and excluded 412 more where another post was within 25 minutes of the first. Of the remaining 717 games, 710 had at least one DraftKings total bases 1.5 tick for either side, including alternates.

Only 358, 331 and 1,047 of 10,361 observed player-game combinations had usable fresh pairs at −150, 0 and +150 seconds respectively. The intersection contained **nine players across four games on four dates**. Game-weighted mean absolute no-vig probability change was 0.51 percentage points before versus 1.09 across the post. The 0.58-point difference had a descriptive date-bootstrap interval of −0.10 to +1.26 points. Its sign reversed in the later period, which contained just one game. No triplet qualified for the additional late control. Of three large moves, only two in the same game had a fresh +600 pair. Both persisted, with a −6.55% same-book mark in either direction. This is too little evidence to infer a typical response or economic return.

For an audit, the Mets post at 17:00:19 UTC on May 3 has player ID 615 in game `m~0d276067`. The paired decimal observations were 2.33 / 1.565, 2.27 / 1.588 and 2.42 / 1.526. The normalized over probability rose from 40.18% to 41.16% and fell to 38.68%. Both later checks were missing.

### H07b · More games recorded revisions near a post

Each interval covers 150 seconds. Counts use all 717 games on 94 post dates. The comparable column was added after inspecting results to check whether the post interval simply had more chances to register a revision. It requires a valid preceding over observation within 150 seconds.

| Seconds from post | Any main over | Comparable | ≥1 point revision | Revision share |
|---|---:|---:|---:|---:|
| −150 to 0 | 662 | 658 | 23 | 3.2% |
| 0 to 150 | 661 | 654 | 152 | 21.2% |
| 150 to 300 | 672 | 667 | 74 | 10.3% |
| 450 to 600 | 677 | 670 | 39 | 5.4% |

The first post interval exceeded the lead by 17.99 percentage points (95% date bootstrap 14.70 to 21.47) and the late interval by 15.76 points (12.24 to 19.35). The number of player-game combinations with a comparator was similar across the lead and first post interval (3,405 and 3,364). Polling cadence and composition within games could still change.

Of 260 player-games with a qualifying post revision, **180 lacked a valid late observation**. Of the other 80, 63 retained at least half the move. Giving each of the 60 observed games equal weight gives 77.9%. The simple player-weighted fraction among all movers lies anywhere from 24.2% to 93.5% if missing cases are all reversals or all persistent. This leaves persistence unresolved.

A recorded over revision can reflect margin changes, polling, an earlier announcement, other simultaneous news or batters on either team. No team-specific surprise, causal effect, customer receipt time, actionable lead, accepted size or payoff is identified. The source overlaps the SmartStake family used in H01. Future work needs an independent, timestamped lineup and continuous two-sided observations before and after it. Preserve missing markets and roster surprises. The current scheduled moneyline collector does not observe these props.

## Reproduce and inspect

Credit to SmartStake (2026), [MLB Lineup Reactions](https://huggingface.co/datasets/SmartStake/mlb-lineup-reactions), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include identity exclusions, selection of main paired prices, margin removal for H07, single-side implied price comparisons for H07b and game and date aggregation. [Frozen report](runs/lineups.json) includes release hashes and attrition. Omit `--offline` on first use to download about 470 MB.

```sh
.venv/bin/python -m sportsml.lineups --offline
cmp research/runs/lineups.json data/lineups/lineups.json
grep 'm~0d276067.*"player": 615' data/lineups/panels.jsonl
```
