"""Independent sampling of public MLB prediction markets on the Mac."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys

from .capture import EAST

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"data/exchanges"
VENUES = ("kalshi", "polymarket")
SLOTS = ("12:00", "16:00", "18:00", "18:05", "18:50", "21:00")
LABEL = "local.sports-ml.exchanges"


def plist():
    return plistlib.dumps(dict(Label=LABEL, WorkingDirectory=str(ROOT),
        ProgramArguments=[sys.executable, "-B", "-m", "sportsml.exchanges", "tick"],
        StartCalendarInterval=[dict(Minute=m) for m in range(0, 60, 5)]))


def fetch(venue, offline=False):
    args = [sys.executable, "-B", "-m", "sportsml."+venue]
    if offline:
        args.append("--offline")
    try:
        job = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=100)
        if job.returncode:
            return dict(ok=False, exit_code=job.returncode, error="inspect_venue_archive")
        return dict(ok=True, result=json.loads(job.stdout))
    except (subprocess.TimeoutExpired, ValueError, OSError) as exc:
        return dict(ok=False, error=type(exc).__name__)


def execute(action):
    now = datetime.now(UTC)
    local = now.astimezone(EAST)
    if action == "tick" and local.strftime("%H:%M") not in SLOTS:
        return {"state": "idle"}
    if action != "status":
        OUT.mkdir(mode=0o700, parents=True, exist_ok=True)
        slot = OUT/now.strftime("%Y%m%dT%H%MZ")
        try:
            slot.with_suffix(".started").touch(exist_ok=False)
        except FileExistsError:
            return {"state": "duplicate"}
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda v: fetch(v, action == "status"), VENUES))
    report = dict(state="ok" if all(r["ok"] for r in results) else "review",
                  action=action, started=now.isoformat(), eastern_slots=SLOTS,
                  finished=datetime.now(UTC).isoformat(), venues=dict(zip(VENUES, results)))
    if action != "status":
        temp = slot.with_suffix(".tmp")
        temp.write_text(json.dumps(report, sort_keys=True, indent=2)+"\n")
        temp.rename(slot.with_suffix(".json"))
    else:
        latest = max(OUT.glob("*.started"), default=None)
        if latest:
            report["last_attempt"] = latest.stem
            report["last_report"] = (json.loads(latest.with_suffix(".json").read_text())["state"]
                                     if latest.with_suffix(".json").exists() else "unfinished")
    return report


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "tick", "once", "plist"))
    action = parser.parse_args().action
    if action == "plist":
        sys.stdout.buffer.write(plist())
    else:
        result = execute(action)
        print(json.dumps(result, sort_keys=True))
        raise SystemExit(int(result["state"] == "review"))
