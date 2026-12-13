# C01 · How much risk did the historical strategies take?

**Neither of the two full-season price studies earned its costs.** Combining the two produced a 51.87-unit decline from a previous peak and a 27.03-unit loss by season end. Capping exposure reduced the size of both losses while worsening return per unit staked. The apparently positive shorter studies relied on few observations, reused data and unverified execution.

This December 13, 2026 audit reuses known results. The [design](protocol-v12.md) preceded new drawdown and overlap calculations. [Implementation](../sportsml/economics.py) and [frozen output](runs/economics.json) include input digests and counts. All entries are simulated, one unit each. No dollar capacity or acceptance was observed.

## Shared risks at the close

The [H03 moneyline fade](history.md) and [H11 joint run-line model](runline.md) have the same 2,376 unique Retrosheet game IDs. Both use historical DraftKings closing fields. Regrading both from the same score table reconciled the original cash flows. The 26 games selected twice contributed −9.66 units. Six lost on both tickets, three won on both and 17 had opposite outcomes. Those 52 tickets share just 26 scores.

| Scenario | Stakes | Games | Peak stakes per day | Net | Net after 1% cost | Stressed net | Drawdown | Stressed drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H03 | 499 | 499 | 7 | −18.48 | −23.47 | −28.62 | 37.27 | 45.28 |
| H11 | 124 | 124 | 4 | −8.55 | −9.79 | −10.70 | 14.90 | 16.56 |
| Both | 623 | 597 | 9 | −27.03 | −33.26 | −39.32 | 51.87 | 61.60 |
| Capped | 443 | 443 | 3 | −22.11 | −26.54 | −30.82 | 37.65 | 44.75 |

The cap allows one ticket per game and three per day. Slots go by listed start, then game ID, with H03 first on ties. This convention cannot recover actual closing times or simultaneous commitments. Drawdown is the largest peak-to-trough fall in cumulative day-end net, starting at zero. Intraday losses may be larger. The stress deducts 1% of each stake and 2% of positive net payouts. These illustrative costs are incremental to quoted odds. Neither cost is an observed fee.

The unrestricted path had 172 active days and 138.1 equally weighted dates by concentration, calculated as squared total stake divided by the sum of squared daily stakes. This measures weight concentration alone. Excluding the best day reduces net to −34.23. Even with the cap, the best-day exclusion leaves −26.28.

## Calendar uncertainty

We sampled the same complete calendar blocks across policies 4,000 times, retaining nonselections as zero net for the per-game calculation. All 27 weekly and 14 two-week blocks contained selections for each policy, including the partial block at the end. No resample had an empty denominator. Intervals are descriptive 95% percentiles. These one-season results cannot measure future changes in the market.

| Scenario | Net per 100 eligible games | ROI | Weekly interval for ROI | Two-week interval for ROI |
|---|---:|---:|---:|---:|
| H03 | −0.78 | −3.70% | −14.94% to +5.82% | −13.29% to +5.68% |
| H11 | −0.36 | −6.89% | −18.34% to +4.45% | −20.75% to +5.33% |
| Both | −1.14 | −4.34% | −13.47% to +3.77% | −11.87% to +3.35% |
| Capped | −0.93 | −4.99% | −15.59% to +4.37% | −12.94% to +3.68% |

The cap saved 0.21 units per 100 eligible games. The paired two-week interval ranges from −0.56 to +0.99. It removed 180 stakes and saved 4.92 units in this season, which is consistent with simply risking less on an unprofitable strategy. No closing study can establish that the retrospectively identified price could be obtained after delay.

## Price survival and short histories

| Stream | Graded stakes | Distinct games | Active weeks | Net | Stressed net | Net without best day |
|---|---:|---:|---:|---:|---:|---:|
| H01 at 60 or 300 seconds | 5 | 5 | 2 | −2.77 | −2.84 | −4.00 |
| H09 follow, initial | 19 | 15 | 8 | −8.41 | −8.70 | −9.46 |
| H09 follow, delayed | 2 | 2 | 2 | −0.43 | −0.46 | −1.00 |
| H09 opposite, initial | 19 | 15 | 8 | +5.18 | +4.77 | +3.70 |
| H09 opposite, delayed | 3 | 3 | 2 | +2.21 | +2.13 | +1.37 |
| H10 fade after 15 minutes | 19 | 19 | 6 | +0.82 | +0.41 | −1.58 |

- [H01](replay.md) had identical simulated results at both delays because unchanged records could carry forward. Requiring a new selected-side update leaves zero entries at 60 seconds and one loss at 300 seconds.
- [H09](props.md) initially risked as many as three units in one game. Opposite-side gains survived the cost stress but only three delayed opposite prices met their limits, spread across two weeks. Follow and opposite use the same initial player-games. Treating the better direction as a new discovery would reuse the outcomes that suggested it.
- [H10](reversal.md) earned less than its best day's 2.40 units. One of 20 refreshed entries had a nonstandard finish. Including its possible full loss or win bounds total net between −0.18 and +2.11 units before costs. The missing grade could reverse the sign alone.

The shorter streams have too few weeks for the planned block comparisons. No payout path measures realistic personal limits, tax treatment or the cost of monitoring prices. Keep the no-position benchmark and require a new, fixed prospective rule before using any of these samples to justify exposure.

## Reproduction

After rebuilding H01, H03, H09, H10 and H11, run from the repository root. This command only reads local files and writes the current audit under `data/economics/`.

```sh
.venv/bin/python -m sportsml.economics
cmp data/economics/report.json research/runs/economics.json
```

Prices derive from [Archangel0x01 v4](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4) and SmartStake's [MLB mainlines](https://huggingface.co/datasets/SmartStake/mlb-mainlines), [lineup reactions](https://huggingface.co/datasets/SmartStake/mlb-lineup-reactions) and [player props](https://huggingface.co/datasets/SmartStake/mlb-player-props), the latter three under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include filtering, settlement and aggregation by game and calendar block.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
