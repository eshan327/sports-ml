# H09 · Following total-bases price revisions

**Decision on December 13, 2026 — defer both directions.** The [H07b](lineups.md) surge in recorded revisions did not yield a reliable paired-price sample. Following the movement lost money at the first recorded pairs. The opposite direction looks positive in just 19 player-games, with a wide interval spanning losses. Three of those opposite-side prices met the delayed limit in an observable second pair. This is too sparse to support a strategy.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

## Where the observations went

The [H09 design](protocol-v8.md) uses the first qualifying DraftKings over 1.5 total bases revision in the 150 seconds following an Underdog lineup post. A fall in the over payout implies higher over probability, so following means selecting over. A rise means selecting under. The raw signal reflects movement in one price and may include margin changes.

| Stage | Player-games | Reason |
|---|---:|---|
| H07b movers | 260 | Both teams' hitters were eligible |
| March through June | 209 | July omitted from the graded release |
| Exact DraftKings contract and name | 175 | 34 absent |
| Consistent start and matched fixture | 104 | 70 with multiple start times, one ambiguous fixture |
| Verified historical grade | 98 | One unmatched roster identity, three missing statistics and two conflicts |
| Fresh initial pair | 19 | 85 of the 104 lacked both sides in a qualifying minute. All 19 had verified grades |
| Later pair for price survival | 5 | 14 lacked a fresh second observation |
| Separate T−5 mark | 2 | Of the 19 initial pairs, 16 had missing legs, one had asynchronous legs |

The archive holds **582,421,320 changed-minute rows** in the 17 partitions used. The provider's game identifier and normalized name are necessary but insufficient. Each candidate needed a single posting-team fixture in the Eastern calendar, matching Retrosheet clubs and a second scheduled start within 15 minutes. A single game with conflicting prop-feed start times is excluded even for one-minute differences. These exclusions and H07's overlap rules are retrospective. Sample composition may favor unusually stable fixtures. All game- and player-level label checks happen separately from the price calculations.

For verified starters with a plate appearance, we recomputed total bases as hits plus doubles plus twice triples plus three times homers. In game `ATH202606120`, the SmartStake fields reported 5 for Zack Gelof and 2 for Henry Bolte. Retrosheet yielded 1 for each. Both cases were excluded. This check identified conflicting inputs without establishing which feed or mapping caused the conflict.

## Price survival and settlement

Each paper position risks one unit. The first paired label must be within the first five minute labels **after** the trigger minute. Treat the quote as observable at minute end. The delayed check needs a second complete pair two to six labels later. Only credit the requested first price if the later quote is at least that favorable. The delayed subsets can differ by direction. No missing or intervening minute proves a quote was offered continuously.

| Diagnostic | Positions | Games | UTC dates | Net units | Net after 1% turnover cost |
|---|---:|---:|---:|---:|---:|
| Over only at triggering quote, optimistic timing | 98 | 57 | 31 | −9.33 | −10.31 |
| Follow at first pair | 19 | 15 | 13 | −8.41 | −8.60 |
| Opposite at first pair | 19 | 15 | 13 | +5.18 | +4.99 |
| Follow after delay | 2 | 2 | 2 | −0.43 | −0.45 |
| Opposite after delay | 3 | 3 | 3 | +2.21 | +2.18 |

Resampling whole UTC post dates 2,000 times gave descriptive 95% intervals for first-pair unit returns of −88.6% to −7.5% for following and −12.6% to +74.7% for taking the opposite side. The relaxed two-minute side alignment yielded identical results. The two available T−5 marks implied mean values of −10.3% and −0.4%, respectively, against the later same-book no-vig probability. Tiny delayed and late-mark samples cannot support uncertainty claims even if the empirical bootstrap excludes zero.

**One example.** On June 12, game `m~2498626b`, Kazuma Okamoto's over rose from 2.38 to 2.44 at 19:52:23 UTC. The 19:54 minute pair was 2.42 over and 1.5263 under. Following selected under. Its next observable paired payout improved to 1.5525 at 19:58. The modeled entry used 1.5263. Okamoto recorded four bases, a loss. The over fell to 2.35 and missed the delayed limit. There was no eligible late mark.

The same provider collected both price archives. Minute buckets cannot identify precise ordering, continuous availability, a personal stake limit, the exact customer contract or settlement. The fixed 1.5 threshold may no longer be a main line. Declaring a profitable fade on this evidence would select on a small, reused sample. Independent prospective two-sided coverage and a dated settlement rule would be needed before relying on this comparison.

## Reproduce

Run after [H07](lineups.md) and the historical price preparation. Omit `--offline` for initial download of about 860 MB. The [frozen result](runs/props.json) records input hashes and the digest of all 209 event-level audit rows.

```sh
.venv/bin/python -m sportsml.props --offline
cmp data/props/props.json research/runs/props.json
grep 'kazumaokamoto' data/props/events.jsonl
```

SmartStake (2026), [MLB Player Prop Odds and Results](https://huggingface.co/datasets/SmartStake/mlb-player-props/tree/7cedfd3fe29f2de4f675039410a48160739323fc) and [MLB Lineup Reactions](https://huggingface.co/datasets/SmartStake/mlb-lineup-reactions/tree/94c5b194a8d12c7f3a560a7c9569c28c7524d019), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include player matching, clock and margin checks, grade reconciliation and historical aggregate returns. Fixture cross-checks use [Archangel0x01 v4](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4) and [Retrosheet's 2026 player, fixture and batting tables](https://www.retrosheet.org/downloads/2026/2026csvs.zip).
