# Additional free MLB price archives

Four public downloads totaling 141,932,821 bytes yielded two usable player prop tables and one historical coverage audit. [The frozen inventory](runs/archive.json) records exact URLs, SHA-256 digests, exclusions and market counts. These observations remain separate from all previous studies. The largest raw file by row count has **no grades**.

## September 2026 · PropLine

[PropLine (prop-line.com)](https://prop-line.com/) released this [graded player prop sample](https://huggingface.co/datasets/propline/graded-player-props-sample/tree/f37857bfdc67ac4e3ecb2851eb274aee7601057d) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The two MLB parts together contain 398,497 unique outcome IDs across 24 providers and 176 events scheduled September 15–27 UTC. DraftKings has 20,611 rows and FanDuel 11,120.

The derived `data/archive/september_pairs.parquet` holds 10,136 two-sided endpoints. The table uses the point, American prices and timestamps for each opening or closing observation separately. Both sides must name the same event, player ID and name, market, book, threshold and timestamp before scheduled start. Repeated sides, reversed opening and closing times and conflicting actual values are excluded. The actual is retained only when both sides provide it.

| Book | Market | Opening pairs | Closing pairs | Closing pairs with actual |
|---|---|---:|---:|---:|
| DraftKings | Batter hits | 3,636 | 3,631 | 3,229 |
| DraftKings | Batter total bases | 830 | 808 | 729 |
| DraftKings | Pitcher strikeouts | 322 | 320 | 314 |
| FanDuel | Pitcher strikeouts | 307 | 282 | 276 |

All 8,804 FanDuel total-base outcomes are milestone offers with no explicit endpoint point values. They provide no matching Over/Under pairs. Only pitcher strikeouts allow a two-book comparison. The same game, player and threshold appear at both books for 258 opening observations across 158 games and 252 closing observations across 157 games. The provider reports agreeing actual values for 255 and 246 respectively, with no conflicts. **Zero matched observations have identical timestamps across books.** Comparing forecast quality is plausible after validating player identities and results independently. Simultaneous availability, house grading rules and fill prices remain unknown. Opening and closing observations can describe the same player-game.

## July 2026 · SmartStake

[SmartStake, MLB Player Prop Odds and Results (2026)](https://huggingface.co/datasets/SmartStake/mlb-player-props/tree/7cedfd3fe29f2de4f675039410a48160739323fc) is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). July adds 38,970,317 changed-minute rows over 59 game IDs, all without results. Scheduled starts span July 1–5 UTC, including June 30 Eastern. No game ID repeats across this partition and the 17 March–June prop files used previously. Other markets may cover these same games.

DraftKings contributes 2,031,270 rows and FanDuel 260,024 across 54 games each. The derived `data/archive/july_pairs.parquet` retains a single Over and Under in the same minute, book, game, player name, market and threshold, both decimal prices above 1.02 and the entire minute before scheduled start. Of 30,875 paired minutes, 28,618 come from DraftKings and 2,257 from FanDuel. Only strikeouts survive for FanDuel. Repeated observations, name ambiguity and one-sided updates limit inference. This table measures coverage and repricing. Independent game, player, role and result checks would be required for grading.

## April 2021 through August 16, 2025 · Arnav Saraogi

The [public MLB Odds Dataset release](https://github.com/ArnavSaraogi/mlb-odds-scraper/releases/tag/dataset) contains 13,121 entries. Of 11,040 flagged regular season, 10,780 matched unique standard Retrosheet finals on Eastern date, home, away and score. Exclusions comprised 209 ambiguous fixtures, 27 nonstandard games, 19 missing or conflicting scores and five unmatched fixtures. The [project](https://github.com/ArnavSaraogi/mlb-odds-scraper) has no clear data reuse license in the material reviewed. Keep the file local and restrict this work to an aggregate inventory. No scraper or live endpoint is needed.

| Book | Moneylines | Spreads | Totals | Moneyline fixtures also labeled in v4 |
|---|---:|---:|---:|---:|
| DraftKings | 10,742 | 10,753 | 10,730 | 7,074 |
| FanDuel | 10,747 | 10,748 | 10,750 | 751 |

Each count requires one book record with numeric two-sided American odds at both `openingLine` and `currentLine`, plus opposite spreads or a positive total when applicable. Both books meet the moneyline rule in 10,725 games. The marks lack observation times. Treat any interpretation of the current line as an executable close as unverified.

The overlap column checks date, teams in order and moneyline book presence in [Archangel0x01 v4](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4), folding in DraftKings (old). Feed independence is unknown. Missing book labels can occur on games already studied. Adding these counts to existing game or bet totals would overstate the evidence.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

## Reproduce

With the existing [historical](runs/history.json) inputs and [March–June prop files](props.md) present, run `.venv/bin/python -m sportsml.archive` at the repository root. It downloads only missing public files into `data/archive/`, checks the hashes of all inputs and rebuilds both derived tables and `data/archive/archive.json`. Append `--offline` to use the verified cache exclusively. A changed release fails the digest check. The frozen inventory remains separate from the local rebuild.
