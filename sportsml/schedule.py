"""Local MLB collection and macOS scheduler."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import shutil
import socket
import sqlite3
import stat
import sys
from tempfile import NamedTemporaryFile
import time

from . import capture

SECRET = Path.home() / ".config/sports-ml/odds-api-key"
ROOT = Path(__file__).resolve().parents[1]


def plist(sport):
    # Five-minute boundaries also cover local zones offset by 15, 30 or 45 minutes.
    return plistlib.dumps({
        "Label": f"local.sports-ml.{sport}",
        "WorkingDirectory": str(ROOT),
        "ProgramArguments": [sys.executable, "-B", "-m", "sportsml.schedule", "tick", sport],
        "StartCalendarInterval": [{"Minute": m} for m in range(0, 60, 5)],
    })


def file_key():
    if SECRET.resolve().is_relative_to(ROOT):
        raise PermissionError()
    fd = os.open(SECRET, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(fd)
        if (info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600
                or not stat.S_ISREG(info.st_mode) or info.st_size > 512):
            raise PermissionError()
        key = handle.read(513).decode("ascii").strip()
        if not key.isalnum() or len(key) > 512:
            raise ValueError()
        return key


def paused(latest, month):
    if latest["state"] in {"unexpected_quota", "credential_echo", "schema_error"}:
        return True
    if latest["state"] == "reserve_reached":
        return latest["slot"].startswith(month)
    return any(latest.get(phase, {}).get("http") in (400, 401, 402, 403)
               for phase in ("check", "odds"))


def tick(sport):
    current = capture.now()
    if current.astimezone(capture.EAST).strftime("%H:%M") not in capture.SLOTS:
        return "idle"
    history = capture.status()
    last = history.get(sport, {}).get("latest")
    if last and paused(last, history["utc_month"]):
        return "paused"
    if last and last["slot"] == current.isoformat(timespec="minutes"):
        return "duplicate"
    return collect(sport, "tick")


def collect(sport, mode):
    if "ODDS_API_KEY" in os.environ:
        return capture.capture(sport, mode)["state"]
    try:
        os.environ["ODDS_API_KEY"] = file_key()
    except (OSError, ValueError, RuntimeError):
        return "missing_or_unsafe_key_file"
    try:
        return capture.capture(sport, mode)["state"]
    finally:
        del os.environ["ODDS_API_KEY"]


def diagnostics(state, archive=False):
    """Run after a scheduled window, without making further network requests."""
    from . import backup, extra, health, shadow

    path = capture.DB.with_name("status.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    audit = health.report(capture.DB)
    summary = dict(host=socket.gethostname(), checked=capture.now().isoformat(),
                   tick=state, health=audit, free_bytes=shutil.disk_usage(path.parent).free,
                   source="The Odds API v4", recovery="research/health.md",
                   experiments="research/README.md")
    if audit["integrity_ok"]:
        summary["collector"] = capture.status()
        try:
            summary["prospective"] = shadow.report(capture.DB)
        except (ValueError, LookupError, TypeError, OverflowError, sqlite3.Error):
            summary["prospective"] = {"state": "replay_error"}
        try:
            summary["supplement"] = extra.report(capture.DB)
        except (ValueError, LookupError, TypeError, AttributeError, OverflowError, sqlite3.Error):
            summary["supplement"] = {"state": "replay_error"}
        if archive and all(summary[k].get("state") != "replay_error"
                           for k in ("prospective", "supplement")):
            summary["backup"] = backup.backup(capture.DB)
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(summary, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
    os.replace(f.name, path)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["run", "tick", "plist", "once", "report"])
    parser.add_argument("sport", choices=capture.SPORTS)
    args = parser.parse_args()
    if args.action == "report":
        print(json.dumps(diagnostics("manual_report"), indent=2, sort_keys=True))
        return 0
    if args.action == "once":
        state = collect(args.sport, "once")
        print(state)
        return int(state not in {"duplicate", "ok", "offseason"})
    if args.action == "plist":
        sys.stdout.buffer.write(plist(args.sport))
        return 0
    while True:
        local = capture.now().astimezone(capture.EAST).strftime("%H:%M")
        state = tick(args.sport)
        if local in capture.SLOTS:
            diagnostics(state, archive=local == capture.SLOTS[-1])
        if state not in {"idle", "duplicate", "not_due"}:
            print(state, flush=True)
        if args.action == "tick":
            return int(state not in {"idle", "duplicate", "not_due", "ok", "offseason"})
        time.sleep(60 - time.time() % 60)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        pass
