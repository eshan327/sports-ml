# H14 · Weather revisions and outdoor game totals

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

**Two genuine forecasts for the same hour were recoverable. Only seven games retained a comparable total.** Of those, the over probability moved with the temperature revision twice, against it three times, and stayed flat twice. Five games had both sides refreshed after the first observation. This supports a larger data collection test. It provides too little evidence to predict future price movement.

## Where coverage fell away

[Protocol v15](protocol-v15.md) fixed three outdoor parks and July 7–31 evening games scheduled within 30 minutes of 23:00 UTC. Of 16 H01 schedule candidates, Boston on July 21 and the Mets on July 28 lacked a matching single-game [Retrosheet record](https://www.retrosheet.org/gamelogs/index.html). These retrospective exclusions can hide weather-related schedule disruptions. The remaining 14 games span 11 dates.

* **Forecast clock.** Compare 15:00 and 19:00 UTC HRRR cycles targeting 23:00 UTC, at leads of eight and four hours. Verify initialization and valid times from the arrays. All 14 pairs cleared a proxy for historical availability one hour before scheduled first pitch. The proxy takes the latest S3 Last-Modified timestamp of every required object plus ten minutes. Archive modification is evidence about the stored product. It cannot prove first public release, timely client access or local receipt. Verified historical receipts numbered zero.
* **Temperature.** Median absolute revision was 0.83 °C at two meters above ground. Use the nearest grid point on the [documented Lambert conformal projection](https://mesowest.utah.edu/html/hrrr/zarr_documentation/html/python_data_loading.html). Coordinates come from [Citi Field](https://baseballdatahub.com/ballparks/nyc20), [Fenway Park](https://baseballdatahub.com/ballparks/bos07) and [Citizens Bank Park](https://www.wikidata.org/wiki/Q912770). A regional grid forecast cannot resolve stadium conditions.
* **Market clock.** We reconstructed the unique complete DraftKings main total at T−60 and T−5 using [H01](replay.md) state and margin checks. A move to an alternate invalidates the old main posting. Eleven had an initial price and 13 had a later price. Four games lacked at least one required pair. Three changed thresholds. Over probabilities at integer totals are conditional on a decisive result. Missing quotes and selection on unchanged strikes could hide the largest reactions.

## Audit example

July 22 at Philadelphia, game `m~86838e80`, was scheduled for 22:40 UTC. The 23:00 UTC forecast at grid x=1528, y=658 rose from 25.14 to 26.07 °C. The latest required object for the second forecast was modified at 20:56:08 UTC, giving a buffered proxy of 21:06:08. At the 21:40 decision, the recorded 9.5 pair was 1.88496 over and 1.94340 under. Its proportional over probability went from 50.76% to 51.74% by 22:35. Both original quote timestamps preceded the second forecast's archive timestamp, so this could be a stale initial quote. No order or outcome was simulated.

## Sources and reproduction

[NOAA High-Resolution Rapid Refresh](https://registry.opendata.aws/noaa-hrrr-pds/) was accessed December 13, 2026 via the [University of Utah HRRR Zarr archive](https://mesowest.utah.edu/html/hrrr/zarr_documentation/). The registry permits public reuse. Temperatures and revisions here are derived summaries, with no NOAA affiliation or endorsement. Prices are derived from [SmartStake MLB Mainlines](https://huggingface.co/datasets/SmartStake/mlb-mainlines) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [frozen report](runs/weather.json) records 136 object keys, byte counts, SHA-256 digests and Last-Modified values. The sample required 11,941,676 bytes of archived files.

Run after H01. The decoder uses the native C-Blosc library already present on this machine. On a Mac without it, [Homebrew](https://formulae.brew.sh/formula/c-blosc) supplies it via `brew install c-blosc`. The initial run fetches missing pinned objects. An offline repeat matched the report byte for byte.

```sh
.venv/bin/python -m sportsml.weather
.venv/bin/python -m sportsml.weather --offline
cmp data/weather/report.json research/runs/weather.json
grep 'm~86838e80' data/weather/games.jsonl
```

A stronger study needs live receipt timestamps, field-relative wind and rain, explicit schedule changes, line movement across strike changes, and enough independent dates for a holdout. These dates overlap other studies.
