"""Rebuild the December 2026 research runs and compare with frozen summaries."""
import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import UTC, datetime
import json
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter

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


# Each worker owns distinct output files. Check the whole group before
# releasing downstream readers. Order ready work along the slow catalog path.
DEPENDENCIES = {
    "lineups": set(),
    "baseball": set(),
    "props": {"lineups", "baseball"},
    "replay": {"baseball"},
    "catalog": {"props", "replay"},
    "deployment": {"baseball"},
    "archive": {"props"},
    "batters": {"baseball"},
    "reversal": {"baseball"},
    "strikeouts": {"deployment", "props"},
    "firstfive": {"depletion", "replay"},
    "history": {"baseball"},
    "workload": {"baseball"},
    "runline": {"baseball"},
    "crossvenue": {"catalog"},
    "diagnostic": {"history"},
    "adaptation": {"history"},
    "weekends": {"baseball"},
    "weather": {"replay"},
    "economics": {"history", "replay", "reversal", "runline", "props"},
}
SHARED = {"deployment": "depletion", "replay": "coverage"}
FETCHES = {"baseball", "deployment", "lineups", "props", "reversal", "weather", "batters", "archive"}


def run(*args):
    result = subprocess.run([sys.executable, "-B", "-m", *args], stdout=subprocess.PIPE, text=True)
    print(result.stdout, end="", flush=True)
    result.check_returncode()


def rebuild(reports, offline, jobs):
    pending = {k: needs for k, needs in DEPENDENCIES.items() if k in reports}
    done, active = set(), {}
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        while pending or active:
            for name, needs in list(pending.items()):
                if len(active) == jobs:
                    break
                if not needs <= done:
                    continue
                flags = ["--offline"] if offline and name in FETCHES else []
                if name in SHARED:
                    flags.append("--with-" + SHARED[name])
                active[pool.submit(run, "sportsml." + name, *flags)] = name, perf_counter()
                del pending[name]
            if not active:
                raise RuntimeError(f"Unresolved dependencies: {pending}")
            finished, _ = wait(active, return_when=FIRST_COMPLETED)
            for job in finished:
                name, start = active.pop(job)
                job.result()
                for report in ([name, SHARED[name]] if name in SHARED else [name]):
                    verify(report, reports[report])
                    done.add(report)
                print(f"Completed {name} in {perf_counter()-start:.2f}s", flush=True)
    if done != set(reports):
        raise RuntimeError(f"Missing reports: {set(reports)-done}")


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
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=3,
                        help="Concurrent report workers (default 3, use 1 for low memory)")
    args = parser.parse_args()
    if not Path("research/price-inputs.json").exists():
        parser.error("Run from the sports-ml project root.")
    reports = REPORTS.copy()
    if Path("data/exchange_history/live-00.json").is_file():
        reports["crossvenue"] = "data/exchange_history/report.json"
    else:
        print("H16 archive absent. Use sportsml.crossvenue --download after building the catalog.")
    if args.verify_only:
        for name, path in reports.items():
            verify(name, path)
        return
    start = perf_counter()
    prepare(offline=args.offline)
    rebuild(reports, args.offline, args.jobs)
    print(f"Reproduced {len(reports)} reports in {perf_counter()-start:.2f}s")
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
