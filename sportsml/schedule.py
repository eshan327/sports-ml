"""Local MLB collection and macOS scheduler."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import plistlib
import shutil
import socket
import sqlite3
import sys
from tempfile import NamedTemporaryFile

from . import capture, credentials, propwatch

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
    key = credentials.file_key("odds", SECRET)
    if not key.isalnum():
        raise ValueError("Invalid odds key")
    return key


def paused(latest, month):
    if latest["state"] in {"unexpected_quota", "credential_echo", "schema_error"}:
        return True
    if latest["state"] == "reserve_reached":
        return latest["slot"].startswith(month)
    return any(latest.get(phase, {}).get("http") in (400, 401, 402, 403)
               for phase in ("check", "odds"))


def latest_attempt(sport):
    """The gate needs only the newest reservation. Diagnostics still audit all history."""
    if not capture.DB.exists():
        return None
    with closing(sqlite3.connect(capture.DB.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        row = db.execute("""
            SELECT slot, metadata FROM attempts LEFT JOIN receipts USING(id)
            WHERE sport=? ORDER BY slot DESC LIMIT 1
        """, (sport,)).fetchone()
    if row is None:
        return None
    slot, text = row
    return dict(json.loads(text), slot=slot) if text else dict(slot=slot, state="unfinished")


def tick(sport):
    current = capture.now()
    return _tick(sport, current, propwatch.due(current))


def _tick(sport, current, late):
    if current.astimezone(capture.EAST).strftime("%H:%M") not in capture.SLOTS and not late:
        maintenance(current)
        if current.year >= 2027:
            from . import lineupfeed
            try:
                lineupfeed.tick(current)
            except Exception:
                # A failed independent lineup check cannot change a paper or odds decision.
                return "lineup_error"
        return "idle"
    last = latest_attempt(sport)
    if last and paused(last, current.strftime("%Y-%m")):
        return "paused"
    if late:
        return collect(sport, "late")
    if last and last["slot"] == current.isoformat(timespec="minutes"):
        return "duplicate"
    state = collect(sport, "tick")
    if state in {"ok", "no_pairs"} and current.astimezone(capture.EAST).strftime("%Y %H:%M") == "2027 18:00":
        try:
            from . import lineup_paper
            print("P03", lineup_paper.observe(current), flush=True)
        except Exception:
            print("P03 observation failed", file=sys.stderr)
    return state


def maintenance(now):
    """First daytime wake per date, separate from odds, even during a provider pause."""
    local = now.astimezone(capture.EAST)
    if local.date() < propwatch.START or not 10 <= local.hour < 17 or local.minute % 5:
        return
    folder = capture.DB.parent / "paper-maintenance"
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (folder / (local.date().isoformat()+".json")).open("x") as f:
            try:
                from . import paper
                result = paper.maintenance(now)
                state = "completed"
            except Exception:
                state, result = "error", None
            json.dump(dict(started=now.isoformat(), state=state, result=result), f)
    except OSError:
        # An existing reservation or an unavailable journal must never start a provider call.
        return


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


def diagnostics(state, archive=False, late=False):
    """Run after a scheduled window, without making further network requests."""
    from . import backup, extra, health

    path = capture.DB.with_name("status.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    indexed = None
    if state != "manual_report":
        try:
            indexed = extra.sync(capture.DB)
        except extra.REPLAY_ERRORS:
            indexed = "failed"
    audit = health.report(capture.DB, with_shadow=True)
    summary = dict(host=socket.gethostname(), checked=capture.now().isoformat(),
                   tick=state, health=audit, free_bytes=shutil.disk_usage(path.parent).free,
                   source="The Odds API v4", recovery="research/health.md",
                   experiments="research/README.md")
    from . import lineupfeed
    try:
        summary["lineups"] = lineupfeed.status()
    except Exception:
        summary["lineups"] = {"state": "unavailable"}
    try:
        from . import lineup_paper
        summary["lineup_forecasts"] = lineup_paper.status()
    except Exception:
        summary["lineup_forecasts"] = {"state": "unavailable"}
    summary["supplement"] = audit.pop("supplement", {"state": "no_history"})
    if indexed is not None:
        summary["supplement"]["indexed_this_run"] = indexed
    if audit["integrity_ok"]:
        summary["collector"] = capture.status()
        summary["prospective"] = audit.pop("prospective", {"state": "no_history"})
        if archive and indexed != "failed" and summary["prospective"].get("state") != "replay_error":
            summary["backup"] = backup.backup(capture.DB, late=late)
        try:
            from . import paper
            status = paper.status(capture.DB)
            json.dumps(status, sort_keys=True, allow_nan=False)
            summary["paper"] = status
        except Exception:
            summary["paper"] = {"state": "status_unavailable"}
    summary["diagnostics_ok"] = (
        audit["integrity_ok"] and indexed != "failed"
        and summary.get("prospective", {}).get("state") != "replay_error"
        and summary.get("backup", {}).get("state") != "error")
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(summary, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
    os.replace(f.name, path)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["tick", "plist", "once", "report"])
    parser.add_argument("sport", choices=capture.SPORTS)
    args = parser.parse_args()
    if args.action == "report":
        result = diagnostics("manual_report")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["diagnostics_ok"] else 2
    if args.action == "once":
        state = collect(args.sport, "once")
        print(state)
        return int(state not in {"duplicate", "ok", "offseason"})
    if args.action == "plist":
        sys.stdout.buffer.write(plist(args.sport))
        return 0
    now = capture.now()
    local = now.astimezone(capture.EAST).strftime("%H:%M")
    late = propwatch.due(now)
    state = _tick(args.sport, now, late)
    if local in capture.SLOTS or late:
        result = diagnostics(state, archive=late or local == capture.SLOTS[-1], late=late)
        if not result["diagnostics_ok"]:
            state = "diagnostics_failed"
    if state not in {"idle", "duplicate", "not_due"}:
        print(state, flush=True)
    return int(state not in {"idle", "duplicate", "not_due", "ok", "offseason"})


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        pass
