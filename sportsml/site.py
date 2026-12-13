"""Build an isolated static dashboard with public aggregates only."""
from collections import defaultdict
from datetime import timedelta
import json
from pathlib import Path
from shutil import copyfile

from . import economics as econ
from .fetch import checksum

OUT = Path("data/site")
ASSETS = ("index.html", "style.css", "app.js")


def report(name):
    return json.loads(Path(f"research/runs/{name}.json").read_bytes())


def series():
    # Use C01's reconciliation and unit accounting. Never ship individual bets.
    reference = report("economics")
    for name, digest in reference["sha256"].items():
        if checksum(Path(name)) != digest:
            raise ValueError(f"C01 input changed: {name}")
    streams = defaultdict(list)
    frame = econ.closing(streams, {k: report(k) for k in ("history", "runline")})
    econ.combine(streams, frame)
    for name in ("H03", "H11", "both"):
        if econ.audit(streams[name]) != reference["risk"][name]:
            raise ValueError(f"Risk mismatch for {name}")
    days = sorted(econ.gameday(game) for game in frame)
    daily = defaultdict(lambda: [0, 0.0, 0.0, 0, 0.0, 0.0])
    for offset, name in [(0, "H03"), (3, "H11")]:
        for ticket in streams[name]:
            values = daily[ticket.day]
            values[offset] += 1
            values[offset+1] += ticket.net
            values[offset+2] += ticket.stressed
    rows = []
    d = days[0]
    while d <= days[-1]:
        rows.append([d.isoformat(), *[round(n, 10) for n in daily[d]]])
        d += timedelta(days=1)
    return rows


def build():
    counts = report("catalog")["archives"]
    sources = [
        ["Game odds", "smart_coverage", "Main and alternate lines"],
        ["Player props", "props_coverage", "March–June player prices"],
        ["Lineup reactions", "lineups_coverage", "Quote observations around posts"],
        ["Named sportsbook odds", "archive_coverage", "Opening, closing and last-listed quotes"],
        ["Consensus", "consensus_coverage", "Timestamped price history"]
    ]
    payload = dict(daily=series(), credit=econ.CREDIT, sources=[
        [title, counts[key]["records"], counts[key]["providers"], scope] for title, key, scope in sources
    ])
    OUT.mkdir(parents=True, exist_ok=True)
    allowed = {*ASSETS, "summary.json"}
    if any(f.name not in allowed or f.is_symlink() for f in OUT.iterdir()):
        raise ValueError("Unexpected publication files. Keep the output directory isolated.")
    for name in ASSETS:
        copyfile(Path("site")/name, OUT/name)
    (OUT/"summary.json").write_text(json.dumps(payload, allow_nan=False, separators=(",", ":"))+"\n")
    print(f"{OUT}: {len(payload['daily'])} calendar days, {len(sources)} source groups")


if __name__ == "__main__":
    build()
