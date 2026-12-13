# Sports market research continuity

The project is MLB only. Keep experiment tests local under the ignored data directory and out of the default run. A single optional reference-case audit lives in research/check_cases.py. Commit occasionally at useful milestones with simple messages.

Read research/README.md first for decisions, evidence, prior tests and the current open questions. The original sources under research/sources are reference material. Keep a dated record of changes to hypotheses and results, including nulls. Preserve earlier protocols, source vintages and saved research/runs snapshots.

Use Python 3.13 with uv.lock. Run .venv/bin/python -m sportsml --offline for the 20 pinned reports. Run .venv/bin/python -m sportsml.crossvenue and compare its output with research/runs/crossvenue.json separately. See research/markets.md for the two LaunchAgents, MLB-only sportsbook, Kalshi and Polymarket observations, and read-only status commands. The root README documents setup for a new checkout. Keep credentials, raw feeds and per-game outputs outside version control. Preserve the distinction between historical simulations, prospective observations and actual execution.
