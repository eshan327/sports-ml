# Sports market research continuity

The project is MLB only. Keep experiment tests local under the ignored data directory and out of the default run. A single optional reference-case audit lives in research/check_cases.py. Commit occasionally at useful milestones with simple messages.

Read research/README.md first for decisions, evidence, prior tests and the current open questions. The original sources under research/sources are reference material. Keep a dated record of changes to hypotheses and results, including nulls. Preserve earlier protocols, source vintages and saved research/runs snapshots.

Use Python 3.13 with uv.lock. Run .venv/bin/python -m sportsml --offline for the 21 pinned reports plus H16 when cached. See research/markets.md for MLB-only sportsbook, Kalshi and Polymarket observations. Read research/hosting.md for the private Modal collector. Both Mac LaunchAgents were removed. Local status is a historical snapshot. Do not start another writer. The root README documents setup and the public dashboard build. Keep credentials, raw feeds and per-game outputs outside version control. Preserve the distinction between historical simulations, prospective observations and actual execution.
