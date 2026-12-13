# 3. Baseball data you can actually use

A scratch at 5:40 pm changes your estimate of a team's scoring distribution only if the player was expected to start at 5:39. A historical box score contains the replacement. It usually loses the expectation, the announcement, any correction and the first time you could have acted. That distinction determines which baseball questions a zero-dollar project can honestly answer.

The strongest starting combination I found is **Retrosheet for completed seasons, BALLDONTLIE for prospective team schedules and scores, and NOAA for forecast weather**. All three publish comparatively clear permissions for these uses. The weak link is current player information. I would collect a modest number of well-documented public observations as soon as games resume, and let the size and quality of that sample determine how much of the eventual strategy can depend on it.

| Research question | Source to inspect first | What remains uncertain |
|---|---|---|
| Who started, who relieved, what was the order, what happened by inning? | [Retrosheet annual CSVs](https://www.retrosheet.org/downloads/csvdownloads.html) | Pregame expectations and in-season capture time |
| What was originally scheduled and which dates changed? | [Retrosheet original schedules](https://retrosheet.org/schedule/index.html) | The exact time a change became public |
| What games and scores can I observe prospectively? | [BALLDONTLIE MLB Games](https://mlb.balldontlie.io/#games) | Correction history, schedule revisions before collection, detailed player stats |
| Which IDs represent the same person? | [Chadwick Register](https://github.com/chadwickbureau/register) | Unresolved identities and provider-specific IDs outside the register |
| What was the forecast for an outdoor game? | [NOAA HRRR](https://registry.opendata.aws/noaa-hrrr-pds/) for history and [NWS API](https://www.weather.gov/documentation/services-web-api) for future U.S. forecasts | Dissemination lag, stadium microclimate and roof status |
| Can a pitch-level attribute explain something the box score misses? | [Baseball Savant dictionary](https://baseballsavant.mlb.com/csv-docs) and [SportsDataverse model archives](https://github.com/sportsdataverse/baseballr-data) | Rights for the planned use, measurement changes, revision and training dates |

These are documented access paths as of December 13, 2026. Verify actual downloads, column coverage, update cadence and permitted uses from the machine running the research. A public link is evidence of a documented resource. A successful retrieval, parse and reconciliation are separate checks.

## Retrosheet should cover most first experiments

[Retrosheet's notice](https://www.retrosheet.org/notice.txt) expressly permits commercial work as well as redistribution with a specific prominent acknowledgment. Carry the notice into products or data transfers using its material.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

The [fall 2026 release](https://www.retrosheet.org/fall2026release.html) includes regular-season and postseason event and box-score files through 2026. It is a semiannual release. The phrase “daily logs” describes the granularity of the historical records. It does **not** promise that a game played last night will be in the database this morning. That matters for testing a bullpen model that requires yesterday's relief usage.

For a quick start, use the [2025 season ZIP](https://www.retrosheet.org/downloads/2025/2025csvs.zip) or choose a year from the [download index](https://www.retrosheet.org/downloads/csvdownloads.html). The [2026 ZIP](https://www.retrosheet.org/downloads/2026/2026csvs.zip) makes a possible sealed evaluation period if it has not influenced the design. The [overview](https://www.retrosheet.org/downloads/csvoverview.html) and [field definitions](https://www.retrosheet.org/downloads/csvcontents.html) cover the seven processed files. Some index prose still names 2025. Check the release notes and actual min/max dates in each file. Keep original archives and digests because past games can be corrected.

| File | Grain and useful fields | Practical use |
|---|---|---|
| `gameinfo.csv` | Game, with `gid`, `date`, `number`, `visteam`, `hometeam`, `site`, `gametype`, `starttime`, `innings`, `suspend`, `hruns`, `vruns` | Build the game universe. Keep scheduled innings, observed length and interruptions separate. |
| `teamstats.csv` | Team-game, with `inn1` onward, `start_l1` through `start_l9`, `start_f1`, `start_f2` | Recover scoring by inning, actual batting order, starting pitcher and catcher. |
| `pitching.csv` | Pitcher appearance, with `id`, `team`, `p_seq`, `p_ipouts`, `p_bfp`, `p_k`, `p_w`, `p_hr` | Estimate starter length, strikeout and walk rates, and relief workloads. |
| `batting.csv` | Player-game line | Build trailing opportunity and batting totals. Include substitutions where relevant. |
| `fielding.csv` | Player-game-position | Reconstruct defensive roles. Aggregate before joining to a player-game table. |
| `plays.csv` | Recorded play, with `pn`, `inning`, `top_bot`, `vis_home`, `batter`, `pitcher`, `bathand`, `pithand`, `pa`, `pitches`, `nump` | Resolve batter-pitcher matchups, baserunner events and pitcher changes. Count completed plate appearances explicitly. |
| `allplayers.csv` | Player-team-season | Useful identity metadata. Season totals and last appearance dates are future information during the season. |

In files carrying `stattype`, start with `value`. Other variants can represent an alternative official figure or an uncertainty bound. Adding them together double counts. Check that a selected game has one game row, two distinct team rows and one first pitcher per side. Review counts by league and game type before selecting modern AL/NL regular-season games. There are other competitions in the archives. The historical category `playoff` can denote a tiebreaker.

A first local inspection can run entirely offline on a single downloaded ZIP.

```python
from pathlib import Path
from zipfile import ZipFile
import pandas as pd

with ZipFile("2025csvs.zip") as archive:
    def table(stem):
        candidates = [p for p in archive.namelist()
                      if stem in Path(p).stem.lower()
                      and p.lower().endswith(".csv")]
        if len(candidates) != 1:
            raise ValueError((stem, archive.namelist()))
        with archive.open(candidates[0]) as f:
            df = pd.read_csv(f, dtype=str, encoding="utf-8-sig", keep_default_na=False)
        df.columns = df.columns.str.strip().str.lower()
        if "stattype" in df:
            df = df.loc[df["stattype"].str.strip().eq("value")].copy()
        return df

    games, teams, pitchers = map(table, ["gameinfo", "teamstats", "pitching"])

assert games["gid"].is_unique and games["gid"].ne("").all()
print(games.groupby("gametype").size())
print(teams.groupby("gid").team.nunique().value_counts())
first = pitchers.loc[pitchers.p_seq.eq("1"), ["gid", "team", "id"]]
check = teams[["gid", "team", "start_f1"]].merge(
    first, on=["gid", "team"], how="outer", validate="one_to_one", indicator=True
)
print(check[(check._merge != "both") | (check.start_f1 != check.id)].head(20))
```

This is a proposed smoke test. Investigate differences before assuming every discrepancy is a bad row. Inspect the actual archive member names and text encoding if the reader stops. Preserve leading zeros, raw missing tokens and original labels until field-specific conversions are explicit.

A compact alternative is the [161-field game log](https://www.retrosheet.org/gamelogs/index.html), for example [2025](https://www.retrosheet.org/gamelogs/gl2025.zip). Read it as quoted CSV without a header. In the [one-based layout](https://www.retrosheet.org/gamelogs/glfields.txt), fields 1–2 give date and game number, 4 and 7 the clubs, 10–11 the runs, 14 completion information, 17 park, 78–79 plate umpire, 102–105 the starting pitchers and 106–159 the two lineups. Use the log to test game identity and outcomes before committing to parsing millions of events. Comparing it with processed Retrosheet CSVs tests two representations from one provider. Independent confirmation requires a different source.

### What counts as a baseball observation?

- **Workload.** Use outs recorded. A display of 5.2 innings means 17 outs, not 5.2 decimal innings. A reliever can face batters and record no outs. For workload, retain batters faced alongside outs, recent appearances and a separate pitch-count coverage flag.
- **Starter and bulk pitcher.** `p_seq = 1` identifies the actual first pitcher. A planned opener might face three batters before a different pitcher works five innings. Estimate the expected distribution of roles from previous appearances and contemporaneous news. Naming the eventual bulk pitcher by looking at who faced the most batters leaks the result.
- **Events.** The [play crosswalk](https://www.retrosheet.org/downloads/pbpcrosswalk.html) and [event specification](https://www.retrosheet.org/eventfile.htm) distinguish a play from a plate appearance. A pickoff or steal can occur before that appearance ends. Inspect repeated count strings and changes of pitcher mid-appearance before aggregating pitches. The character count of `pitches` includes non-pitch notation. Validate an attempted pitch count against worked examples or start with batters faced.
- **Lineup.** Fielding position and batting slot differ. Since 2022 a starting pitcher can also be his team's designated hitter and have two start records. Keep both roles without inventing a tenth batting slot.
- **Innings.** An unplayed bottom ninth represents zero scoring opportunities. A walk-off can end a half-inning after one batter. Pooling these innings with completed, scoreless halves biases an estimated scoring rate. Preserve scheduled length, who batted first, extra-runner rules and the number of outs actually played. Treat shortened, suspended and resumed games separately according to the research question.

## Bridge finished-season research to prospective data

The [original Retrosheet schedule](https://retrosheet.org/schedule/index.html) records planned games, coarse time categories, postponements and makeup dates. It helps distinguish a rearranged doubleheader from the original schedule. Its eventual explanations are retrospective annotations. For an experiment that fires two hours before scheduled first pitch, you need a timestamped schedule version that existed at that time.

[BALLDONTLIE’s MLB documentation](https://mlb.balldontlie.io/) lists coverage from 2002 to the present. The permanent free plan includes Teams, Players and Games at five requests per minute. The matrix puts player statistics, active players, injuries, pitches and lineups on paid tiers. Use the permanent free plan if a key is already available or authorized. Skip the payment-card trial. No BDL account is needed to start with Retrosheet.

[The terms, especially §§2, 6–9 and 11](https://www.balldontlie.io/terms.html), allow lawful modeling, backtesting, retention and wagering-related uses within the rights the provider can grant. They preserve third-party rights, restrict substitute data services and credential sharing, and require independent verification for specified time-critical and grading uses. An API score alone cannot establish how a particular wager was settled.

A free [Games](https://mlb.balldontlie.io/#games) request can use `GET https://api.balldontlie.io/mlb/v1/games` with query parameters `seasons[]=2025`, `season_type=regular` and `per_page=100`. Send the key in the `Authorization` header. For scheduled observations use `dates[]`. Follow `meta.next_cursor` until exhausted. Detect loops, cache pages, throttle across all workers and back off on 429. Each page can contain many games. A 2,430-game season needs at least 25 responses at 100 per page.

Retain the native game `id`, both nested team IDs, `date` with its timestamp and offset, `venue`, `season_type`, `status`, `status_state`, and both `*_team_data` structures with runs and inning scores. The documented example shows an eight-entry home scoring array and a nine-entry away array. Handle that explicitly. Record the first time you receive each schedule change, change in game state and final result. Inspect future-game rows for actual coverage before trusting this source to trigger collection.

For robust matching, create a game crosswalk with source, native ID, mapped clubs, local playing date, site, doubleheader number, scheduled start vintage and match confidence. Converting a UTC timestamp to a date before applying the appropriate venue time zone can move a West Coast game to tomorrow. A fixed UTC offset will fail around daylight-saving changes. Retrosheet’s ID encodes home club, date and game number. Treat BDL ID and MLB `game_pk` as separate namespaces. Review ambiguous matches. A final score can help audit an identity retrospectively, but selecting by score makes the apparent prospective match rate too high.

A suspended game needs separate start, resumption, completion and label-availability times. [Retrosheet’s play dictionary](https://www.retrosheet.org/downloads/csvcontents.html) allows the event date and site to change on resumption. A continuous game crossing midnight keeps its original play date. For doubleheaders, allow Game 1 information into Game 2 only once it was observable. Where availability times are missing, a prior-day cutoff with suspended games handled separately is a reasonable approximation to test.

### Two more ways to keep player inputs fresh

[FastballAPI](https://fastballapi.com/) documents a recurring 500-credit free allowance. Its [terms](https://fastballapi.com/terms) allow private storage, research and model training subject to restrictions, including no standalone redistribution and no automated site collection outside supported interfaces. The documents for [schedule](https://fastballapi.com/docs/get-schedule), [game list](https://fastballapi.com/docs/get-games), [injuries](https://fastballapi.com/docs/get-injuries) and [one game](https://fastballapi.com/docs/get-game) show costs of 2, 2, 2 and 5 credits respectively. One daily read of each of the first three for 31 days plus 56 selected game details would use 466 credits, leaving 34. These are independent of The Odds API's quota. Verify response completeness, freshness, terms and price before relying on it. The daily update is more appropriate for checking yesterday's deployment than reacting to lineup changes. A median line does not establish any executable offer.

[Baseball Data API](https://baseballapi.net/) documents free access for yesterday, today and future schedules with 50 calls a day, 10 a minute. Check box-score access, corrections and completeness on a few games. [Its terms](https://baseballapi.net/terms) permit use in one's own work and limit bulk reconstruction and republication. This is a lead for targeted checks. An outage may outlast the free lookback. Keep missing observations marked. No authenticated coverage test has been performed here.

**A practical distinction for a free research operation.** A simple sample of isolated games can grade a prop. It cannot reliably estimate a team's trailing bullpen state if the preceding appearances are absent. One alternative is to follow a small rotating panel of teams for complete multiweek blocks, reserving a random group of games as a control. Document the selection before the outcomes. Compare team-level and richer models on the same games. Look for a change in the measured effect when the selected teams rotate. With a reliable permitted daily source, broaden coverage after auditing the overlap.

### Identity, handedness and roster changes

The [Chadwick Register](https://github.com/chadwickbureau/register/blob/master/README.md) splits people into 16 CSVs in `data/people-0.csv` through `data/people-f.csv`. Pin a commit and read all shards. Crosswalk `key_retro`, `key_mlbam`, `key_bbref` and `key_fangraphs` via `key_uuid`. The short `key_person` can be reused over time. Preserve unresolved IDs and check uniqueness on each nonmissing key. A BDL player ID needs its own mapping. Do not assume it equals an MLBAM ID.

The Register uses the [Open Data Commons Attribution License](https://opendatacommons.org/licenses/by/1-0/). Preserve its credit and license notice with downstream use. The [Retrosheet biographical tables](https://www.retrosheet.org/downloads/csvoverview.html) also include parks, teams and umpires. [SABR's Lahman database](https://sabr.org/lahman-database/) offers annual totals for historical checks. Confirm the particular release’s documentation and third-party licensing before reuse. Use previous seasons for priors. Never let an eventual roster, transaction or season-end appearance count determine who could have played last April.

## Lineups, probable pitchers and umpires

[Probable pitchers](https://www.mlb.com/probable-pitchers/) and [dated starting lineups](https://www.mlb.com/starting-lineups/2026-09-11) illustrate the information of interest. Both can change. A dated page viewed after the game cannot establish when each name first appeared. [MLB’s terms, §1](https://www.mlb.com/official-information/terms-of-use) restrict use of covered material and prohibit automated scripts collecting from its digital properties. Keep scripted collection off those services without separate authorization. For a small sample, document factual public announcements where permitted, keeping links, original times and receipt times. Avoid copying full articles or using private team information.

A practical prospective log would record the source, game, team, player, batting slot or pitching role, projected versus announced status, source publication time if evidenced, last observation before the change, first receipt, usable time and subsequent correction. Save observations of unchanged lineups as well. Following only surprising scratches creates a selected sample. Two reports copied from a common source count as one origin for assessing independence.

For umpires, `umphome` and the corresponding play-level records identify who actually worked home plate. The [log guide](https://www.retrosheet.org/gamelogs/glfields.txt) describes possible changes during games. Without pregame evidence of the assignment, hold the identity out of actionable features. An alternative is to estimate a distribution over plausible crew rotations from previously observed games, then check it against assignments. Separate any changes in umpiring from the [2026 automated ball-strike challenge system](https://www.mlb.com/news/abs-challenge-system-mlb-2026). Raw strikeout rates by umpire also reflect pitcher, catcher and batter mix.

The first serious historical experiment could compare three information sets. One knows only teams, park and past results. The second predicts likely pitchers and lineups from past data. The third is deliberately given the eventual starters as a diagnostic. That last comparison estimates the potential value of improved information for this particular model. It cannot demonstrate a feasible strategy and need not be an upper bound on what a better model can do.

## Weather with a genuine forecast vintage

A 7:10 pm game had a 17 mph wind blowing out. At noon the forecast called for 5 mph across the diamond. The observed 17 mph belongs in a study of how the ball travels. The noon forecast belongs in a noon decision. A weather series keyed only by the hour of play destroys that distinction.

**Historical U.S. games.** [NOAA’s High-Resolution Rapid Refresh](https://rapidrefresh.noaa.gov/hrrr/) provides hourly model cycles on a roughly 3 km grid. The [open archive](https://registry.opendata.aws/noaa-hrrr-pds/) lists the public `noaa-hrrr-bdp-pds` GRIB2 bucket and `hrrrzarr` alternative, along with attribution and non-endorsement guidance. [University of Utah documentation](https://mesowest.utah.edu/html/hrrr/zarr_documentation/) describes the archive stretching back to 2014 and changes in model versions, fields and forecast horizons. Inspect coverage for each season. Record model, version, initialization time, lead hour, valid time, availability assumption, grid point, units and a source-object identifier.

[Herbie's HRRR example](https://herbie.readthedocs.io/en/2024.3.0/user_guide/_model_notebooks/hrrr.html) and [field-selection tutorial](https://herbie.readthedocs.io/en/stable/user_guide/tutorial/intro.html) are good entry points. For a first check, inspect the inventory for one archived surface forecast.

```python
from herbie import Herbie

run = Herbie("2025-07-12 18:00", model="hrrr", product="sfc", fxx=6)
print(run.inventory(r":(?:TMP|DPT):2 m above ground:|:(?:UGRD|VGRD):10 m above ground:"))
```

The target is 00:00 UTC on July 13. The 18:00 cycle was initialized six hours earlier. It could still have been unavailable for a decision at 18:10. Prefer measured publication times. If unavailable, compare conservative publication lags and earlier cycles. Local receipt today of an old file is no evidence of its arrival time that July. Extract only relevant fields and stadium points. Reuse a single forecast grid across the slate before downloading a new cycle.

**Prospective U.S. games.** The [National Weather Service API](https://www.weather.gov/documentation/services-web-api) documents free use for any purpose. Supply an identifying User-Agent with contact information. Look up `https://api.weather.gov/points/{latitude},{longitude}`, then follow `properties.forecastHourly`. Cache the mapping and refresh it periodically. Archive each forecast version at receipt, including issue/update times, valid interval and units. Distinguish retrieval failure from an unchanged forecast. NWS point forecasts and raw HRRR output can differ materially. Compare both over a common period before replacing one with the other.

**Other parks and simpler experiments.** [Open-Meteo Single Runs](https://open-meteo.com/en/docs/single-runs-api) supports explicit initialization times. The documentation describes coverage for most models from April 2026 and earlier ECMWF material including hindcasts. A hindcast can use a system unavailable at the original forecast time. Its [free hosted API terms](https://open-meteo.com/en/terms) restrict access to noncommercial use. Keep it for qualifying research. Flag parks outside the coverage of the selected NOAA product, international games and Toronto explicitly.

Use dated stadium identities. [Wikidata coordinates](https://www.wikidata.org/wiki/Property:P625) are available under its [structured-data CC0 policy](https://www.wikidata.org/wiki/Wikidata:Licensing). Check the exact ballpark, municipality, season and temporary relocations. Add the home-plate to center-field bearing from a separately verified source. For an earth-relative eastward wind component `u`, northward component `v` and bearing `a` measured clockwise from true north in radians, the component blowing toward center is `u*sin(a) + v*cos(a)`. A weather report's compass direction usually describes the direction *from* which wind blows. Also [check grid-relative versus earth-relative winds](https://herbie.readthedocs.io/en/2026.9.2/user_guide/tutorial/wgrib2-wrapper.html) before computing the projection.

Test the sign using an imagined due-north field and wind from the south. The result should be positive. Treat an unknown retractable roof separately from a confirmed open one. In a simple first study, restrict weather effects to known outdoor parks. A model grid cell does not measure the wind inside a stadium.

## Statcast and advanced measurements

[Baseball Savant's CSV dictionary](https://baseballsavant.mlb.com/csv-docs) is useful for specifying a pitch table if a suitable source is available. Audit the proposed key `(game_pk, at_bat_number, pitch_number)` for duplicates and exceptions before enforcing uniqueness. Distinguish a pitch description from the completed appearance's `events`. Keep missing batted-ball tracking distinct from a weakly hit ball. Inspect `pitch_type`, `release_speed`, `stand`, `p_throws`, `plate_x`, `plate_z`, exit velocity and launch angle only in the historical samples available before the cutoff.

Two unusually easy mistakes are worth tests. The dictionary exposes `pitcher_days_until_next_game` and `batter_days_until_next_game`, which reveal the future. Explicitly exclude them. Starting in 2026, pitch location switched from the front of the plate to its middle, and reported zone heights use ABS definitions. Raw location differences across that boundary can reflect a change in measurement. Compare within eras before claiming that pitcher command changed.

[pybaseball](https://github.com/jldbc/pybaseball) documents Statcast retrieval, ID lookup, optional caching and revisions even to past seasons. [baseballr](https://baseballr.sportsdataverse.org/reference/index.html) documents related R tools. These libraries describe available data and parsing conventions. Their software licenses cannot authorize collection from a restricted upstream provider. For permitted research, the [SportsDataverse baseball repository](https://github.com/sportsdataverse/baseballr-data) documents prebuilt pitching, hitting, fielding and game-state releases. Its [data-use policy](https://github.com/sportsdataverse/sportsdataverse-data/blob/main/DATA-USE.md) licenses compilation work under CC BY 4.0 and preserves upstream rights. Check a model’s fit window before using a season file. A backfilled April value computed with September training data is still contaminated.

## What I would test first

Can an estimate of relief fatigue built only from earlier games improve a run-distribution forecast in the late innings? Retrosheet provides a direct way to estimate recent outs and batters faced, identify relievers who worked on consecutive days and separate the first five innings from the remainder. Account for shortened games, extra innings and skipped home halves. Compare recent team workload with player-specific estimates weighted by likely role, then deliberately remove yesterday’s data. That last ablation puts a value on a missing free in-season feed.

If the effect vanishes without fresh player data, finding a permitted current source becomes the next economic question. If a coarse proxy based on recent game length and inning scores survives, it is a candidate for a cheaper prospective test using the Games feed. Either finding is useful before spending weeks on pitch tracking.
