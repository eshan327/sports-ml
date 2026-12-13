# H17 · How the 1.5 total-bases decisions were reconstructed

December 13, 2026 · [Protocol](protocol-v18.md) · [Price-only audit](runs/tbquotes.json) · [Builder](../sportsml/tbquotes.py)

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

We can reconstruct **3,673 March–June decisions and 765 September openings** before checking participation, results or later prices. The two samples represent different observation policies. Neither demonstrates that a customer could have traded at those marks.

| DraftKings screen | March–June SmartStake | September PropLine |
|---|---:|---:|
| Player-events with an eligible time and at least one relevant side | 12,833 | 830 |
| No qualifying pair | 8,781 | 0 |
| First valid pair | 4,052 | 830 |
| Unknown or ambiguous historical name | 111 | 18 |
| No fixture, multiple fixtures or conflicting time | 80 | 47 |
| Event-to-game collisions | 188 | 0 |
| Decisions retained | 3,673 | 765 |
| Games / Eastern game dates | 765 / 84 | 94 / 8 |
| With a fresh two-sided peer | 1,840 | 12 |
| Recorded before the Eastern game date | 0 | 224 |

March and April yielded 112 and 1,115 decisions. May and June yielded 1,523 and 923. The preliminary count of 4,031 in the market comparison was a coverage estimate. The reconstruction uses the completed-minute window below. Player-games share games and dates, so neither the row count nor the number of books measures independent evidence.

## Eligible observations

* **SmartStake.** Use the [17 pinned March–June partitions](https://huggingface.co/datasets/SmartStake/mlb-player-props/tree/7cedfd3fe29f2de4f675039410a48160739323fc). A changed-minute row labeled 17:00 UTC becomes knowable at 17:01. Select the first valid DraftKings pair from 120 minutes before its listed start up to, but excluding, 60 minutes before. A later change to the start cannot revoke an earlier decision. The release does not distinguish a main threshold from an alternate.
* **PropLine.** Reconstruct [September openings](https://huggingface.co/datasets/propline/graded-player-props-sample/tree/f37857bfdc67ac4e3ecb2851eb274aee7601057d) from both raw files using opening time, point and American price. Require an exact shared pregame timestamp. Do not require a closing quote, agreement in reported actuals or a later start-time check to qualify. The existing September inventory screens on later fields, making it unsuitable for deciding which openings to forecast. The publisher selected a graded release, so upstream selection is still possible.
* Require exactly one over and one under for the same event, player, **1.5** threshold, bookmaker, listed start and clock. Convert American payouts to decimals. Each must exceed 1.02 and the sum of reciprocal prices must fall between 1 and 1.20 inclusive. Never carry one side across minute boundaries. An invalid observation can be followed by the first valid pair.
* For peer context, require the latest update on that same contract at each other book to be a complete pair known by the decision and no more than five minutes old. A newer one-sided update disqualifies the old pair. The prespecified books were FanDuel, BetMGM, BetRivers, Pinnacle, Hard Rock, Bally Bet and theScore. Retain source labels, prices and clocks. Only Pinnacle (1,487), Hard Rock (1,004) and BetMGM (65) contributed to SmartStake. September had seven Hard Rock and five BetMGM pairs. Drift is the current proportional fair over probability minus the latest earlier same-book fair probability within 30 minutes, available for 1,399 SmartStake decisions. Missing context stays missing.

## Identity before grading

Use [Retrosheet batter records](batters.md) completed through the earlier of the observation and scheduled game dates in Eastern time, less two calendar days. Fold case and accents, remove punctuation and common suffixes, then require one historical player ID. Names in the season directory only enter this lookup after a matching player-team appearance qualifies by completion date. Take the club on the most recent qualifying game date. Reject ambiguity and do not substitute a current-game roster.

Require one [archived regular-season fixture](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4) for that club and day within 15 minutes of the listed start. PropLine must also match both teams in order. SmartStake lacks team labels here. Construct the expected single-game Retrosheet ID from home club and date. Reject competing fixture links seen by that clock, process simultaneous links together and retain at most one decision per player-game. Late transfers, schedule revisions, retrospective spelling corrections and unobserved doubleheaders can still cause errors. The schedule has no publication vintage at each decision.

## Follow-up and verification

After forecast freezing, require the same listed start, player and threshold for each later pair. For SmartStake take the first qualifying pair four through six minutes after the decision, regardless of payout direction. For the late proxy use the last qualifying pair five through ten minutes before start. PropLine has no intervening sequence. A closing pair can supply only a later mark inside the prescribed late window. Missing updates remain unobserved. This vintage cannot establish continuous availability, acceptance or size.

Check the single-game ID, club and opponent against the [batter panel](batters.md). Quarantine missing or ambiguous identities, incomplete fixtures, games completed on a later date, forfeits and games with fewer than 51 outs. Under the synthetic convention a confirmed nonstarter or a starter with zero plate appearances is void. An absent player record leaves participation unresolved. For starters with at least one appearance, recompute bases from hits plus doubles plus twice triples plus three times home runs. Require agreement with the provider values on both original quote legs and any SmartStake win flags. Keep conflicts and missing values separate. Park-code discrepancies do not affect this arithmetic.

From the repository root, run `.venv/bin/python -m sportsml.tbquotes` with the cached props, archive, schedule and batter panel present. This checks pinned inputs, writes `data/study/quotes.jsonl` and `data/study/tbquotes.json` and reads no outcome fields for decision selection. A second run reproduced both files byte for byte. Grading belongs to the separate study replay. Synthetic clock, perturbation and verification tests live under the ignored local checks directory.

SmartStake (2026), MLB Player Prop Odds and Results, and PropLine (2026), Graded Player Props Sample, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include paired-price selection, time and identity checks, margin removal and aggregated coverage.
