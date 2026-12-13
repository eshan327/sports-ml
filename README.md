# MLB market research

Can a free local system find a repeatable advantage at prices someone could actually obtain? **No tested strategy has cleared that bar.** Start with the [research log](research/README.md) for the evidence, decisions, source archive and next studies.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

## Reproduce the work

Run from the repository root. The first command installs the locked environment, the second runs the tests and rebuilds the historical studies. It downloads missing public inputs, verifies the price files, checks the Retrosheet benchmark and compares each study with the frozen summaries. Allow about 520 MB for local data plus the environment. The tested setup uses Python 3.13, DuckDB, curl and system time zone data.

```sh
uv sync --locked --python 3.13
.venv/bin/python -m sportsml
```

On this machine the inputs and environment are already present. These commands require no network or credentials.

```sh
.venv/bin/python -m sportsml --offline
.venv/bin/python -m sportsml --verify-only
.venv/bin/python -m unittest discover -v
.venv/bin/python -m sportsml.capture status
```

The full run rebuilds derived files under `data/` and appends a verification record only on success. The quick comparison checks existing summary JSON only. For new vintages keep the original inputs and reports separate. The historical pipeline never requests live odds or submits wagers.

## What the studies found

| Study | Result |
|---|---|
| [Team strength](research/baseball.md) | Elo beat a constant home probability over 25,192 games. |
| [Forecasting against the market](research/history.md) | Raw consensus beat the Elo and price movement model on 6,083 held-out games by a small margin. |
| [Fading large moves](research/history.md) | 499 hypothetical positions at published closes lost 18.48 units. The weekly bootstrap interval for return spanned −15.06% to +6.66%. |
| [Price replay and free-feed coverage](research/replay.md) | Only five historical signals on three dates. None had a new selected-side record after one minute. |
| [Bullpen workload](research/workload.md) | Weak evidence of extra late runs. No improvement against raw prices. |

## Prospective observations

The [collector and optional Mac scheduler](research/capture.md) use a separate private SQLite database. No collector was activated or authenticated during the initial research. A free The Odds API key is needed for that step only. Keep it out of chat, source files and command arguments. After scheduled receipts exist, use `.venv/bin/python -m sportsml.coverage mlb` for paired snapshot diagnostics. The separate `nba` mode is a winter collection check.

## Sources

* [Retrosheet game logs and notice](https://www.retrosheet.org/notice.txt) supply game results, team statistics and inning scores.
* SmartStake (2026), [MLB Mainline Odds](https://huggingface.co/datasets/SmartStake/mlb-mainlines), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We filtered, paired, repriced, joined and summarized historical changes.
* Archangel0x01, [MLB Sportsbook Odds and Results v4](https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results/versions/4), listed as MIT by the publisher. We used consensus history and distinct named-book opening and closing fields. The archive does not establish individual trading availability.

See the [source manifest](research/price-inputs.json) and [synthetic settlement conventions](research/contracts.md). The project license applies to the code. Third-party datasets and the supplied research retain their own terms.
