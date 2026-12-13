# H13 · Do full-game prices reflect bullpen depletion beyond the first five?

**Only 17 of 390 games had all the required prices.** That is too little evidence to settle the question. The comparison uses three two-sided markets and never assumes an undocumented tie rule. No wager or simulated return is attached to it.

December 13, 2026 · [Design](protocol-v14.md) · [Code](../sportsml/firstfive.py) · [Results](runs/firstfive.json)

## Identifying the event

[SmartStake's dictionary](https://huggingface.co/datasets/SmartStake/mlb-mainlines/blob/2f2bbc6e315e93a32bf417fc2e53be7bc84e14d8/README.md) maps first half to the first five innings. In all 37 partitions, first-half moneyline records have only home and away sides (899,396 and 903,954 rows respectively). None has a contract identifier or handicap. A missing draw quote is insufficient evidence of a refund on ties. We quarantined all 1,803,350 records.

At FanDuel we instead paired the home −0.5 price with away +0.5. The home ticket requires a lead after five. Pairing away −0.5 with home +0.5 separately prices the away lead. After proportional margin removal the two lead probabilities are disjoint and the remaining mass estimates the tie. Different margins and update times can distort that estimate. We excluded nonpositive tie estimates and evaluated all three outcomes directly.

For game SFN202607290 at 18:45 UTC on July 29, the respective pairs were 2.02 / 1.7353 and 2.52 / 1.4878. They imply home 46.21%, away 37.12% and tie 16.67%. Conditional on either team leading, the home probability was 55.45%. The corresponding full-game price implied 51.54%. The home side led 3–2 after five.

## What was measurable

From the [H01](replay.md) universe we used the latest record on each side one hour before listed start. Both sides had to be at most 30 minutes old, within two minutes of each other, with no conflicting updates. The allowed overround range was 0–15%.

| Pair | Usable | Stale | Conflicting | Asynchronous | Absent |
|---|---:|---:|---:|---:|---:|
| Home lead after five | 78 | 175 | 80 | 51 | 6 |
| Away lead after five | 119 | 203 | 46 | 16 | 6 |
| Full-game home win | 113 | 271 | 0 | 0 | 6 |

All 17 complete boards across ten dates had eligible Retrosheet scores. Four games tied after five, compared with a mean estimated tie probability of 14.66%. The average three-outcome Brier score was 0.66160, versus 0.65280 for constant frequencies from 12,411 ordinary 2018–23 games. Lower is better. On the 13 decisive fifth innings, the conditional first-five home forecast had binary Brier loss 0.24552. Using the full-game probability for that same target yielded 0.23991. Neither comparison establishes superiority.

All 17 games also had [H08](depletion.md) estimates. Controlling for conditional home lead probability after five, one additional percentage point of modeled home-minus-away depletion was associated with a 0.18 percentage-point lower full-game home probability. The estimated slope for the home outcome minus that probability was −24.60 percentage points per point of depletion. Both are unstable descriptive coefficients. The sample fell below the 30-game threshold for intervals. Selection favors fresh and unambiguous boards, H08 conditions on later game completeness, and no adjustment captures every starter or park difference.

The immediate barrier is common coverage. Keep these filters fixed for new observations. More complete timestamped pairs or a source that explicitly distinguishes two-way from three-way settlement would change what can be tested.

## Reproduce

After H01 and H08, run from the project root with the cached price and game archives.

```sh
.venv/bin/python -m sportsml.firstfive
cmp data/firstfive/report.json research/runs/firstfive.json
grep SFN202607290 data/firstfive/games.jsonl
```

SmartStake (2026), [MLB Mainline Odds](https://huggingface.co/datasets/SmartStake/mlb-mainlines/tree/2f2bbc6e315e93a32bf417fc2e53be7bc84e14d8), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Transformations include pairing signed half-run handicaps, removing margin, inferring tie mass and matching to game records.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
