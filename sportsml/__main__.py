"""Rebuild the December 2026 research runs and compare with frozen summaries."""
import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import platform
import subprocess
import sys

import duckdb

from .fetch import checksum, prepare

REPORTS = {
    "baseball": "data/baseball/benchmark.json",
    "replay": "data/replay/report.json",
    "history": "data/history/summary.json",
    "coverage": "data/coverage.json",
    "workload": "data/workload/report.json",
    "deployment": "data/deployment/summary.json",
    "lineups": "data/lineups/lineups.json",
    "depletion": "data/depletion/summary.json",
    "props": "data/props/props.json",
    "reversal": "data/reversal/report.json",
    "runline": "data/runline/report.json",
    "strikeouts": "data/strikeouts/report.json",
    "economics": "data/economics/report.json",
    "adaptation": "data/adaptation/report.json",
    "firstfive": "data/firstfive/report.json",
    "weekends": "data/weekends/weekends.json",
    "weather": "data/weather/report.json",
    "batters": "data/batters/report.json",
    "catalog": "data/catalog/report.json",
    "archive": "data/archive/archive.json",
    "diagnostic": "data/diagnostic/report.json",
}


def run(*args):
    subprocess.run([sys.executable, "-B", "-m", *args], check=True)


def verify(name, path):
    current = Path(path)
    original = Path("research/runs") / (name + ".json")
    if json.loads(current.read_bytes()) != json.loads(original.read_bytes()):
        raise SystemExit(f"Result drift in {current}. Compare with {original} before proceeding.")
    print(f"Reproduced {name}  {checksum(current)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Require all historical inputs cached")
    parser.add_argument("--verify-only", action="store_true", help="Compare existing summary reports only")
    args = parser.parse_args()
    if not Path("research/price-inputs.json").exists():
        parser.error("Run from the sports-ml project root.")
    reports = REPORTS.copy()
    if Path("data/exchange_history/live-00.json").is_file():
        reports["crossvenue"] = "data/exchange_history/report.json"
    else:
        print("H16 archive absent. Use sportsml.crossvenue --download after building the catalog.")
    if not args.verify_only:
        prepare(offline=args.offline)
    for name, path in reports.items():
        extra = []
        if args.offline and name in {"baseball", "deployment", "lineups", "props", "reversal",
                                     "weather", "batters", "archive"}:
            extra = ["--offline"]
        if name == "coverage":
            extra = ["historical"]
        if not args.verify_only:
            run("sportsml." + name, *extra)
        verify(name, path)
    if args.verify_only:
        return
    paths = [*Path("sportsml").glob("*.py"), *Path("sportsml").glob("*.R"),
             *Path("research").glob("protocol-*.md"), Path("uv.lock"),
             Path("research/price-inputs.json"), *map(Path, reports.values())]
    entry = dict(completed_utc=datetime.now(UTC).isoformat(), python=platform.python_version(),
                 duckdb=duckdb.__version__, offline=args.offline,
                 sha256={str(p): checksum(p) for p in sorted(paths)})
    with Path("data/verified-runs.jsonl").open("a") as f:
        print(json.dumps(entry), file=f)
    print("Verified all historical runs. Prospective collector status follows.", flush=True)
    run("sportsml.capture", "status")


if __name__ == "__main__":
    main()
