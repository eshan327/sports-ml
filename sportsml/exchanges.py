"""Independent sampling of public MLB prediction markets on the Mac."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import plistlib
import sqlite3
import subprocess
import sys

from . import kalshi, polymarket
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


DB = OUT / "clean.sqlite3"
SCHEMA = """
CREATE TABLE IF NOT EXISTS receipts (
  capture TEXT PRIMARY KEY, venue TEXT, status TEXT, snapshots INTEGER,
  trade_rows INTEGER, unidentified_trades INTEGER
);
CREATE TABLE IF NOT EXISTS snapshots (
  venue TEXT, scope TEXT, event_id TEXT, market_id TEXT, asset_id TEXT, outcome TEXT,
  source TEXT, received_utc TEXT, exchange_utc TEXT, clock_flag TEXT,
  bid REAL, bid_size REAL, ask REAL, ask_size REAL, state TEXT, restricted INTEGER, capture TEXT
);
CREATE INDEX IF NOT EXISTS snapshot_clock ON snapshots(venue, asset_id, received_utc);
CREATE TABLE IF NOT EXISTS trades (
  venue TEXT, scope TEXT, event_id TEXT, market_id TEXT, asset_id TEXT, outcome TEXT,
  source TEXT, received_utc TEXT, exchange_utc TEXT, clock_flag TEXT,
  trade_id TEXT, price REAL, size REAL, block_trade INTEGER, capture TEXT,
  last_seen_utc TEXT, observations INTEGER, conflicting INTEGER,
  PRIMARY KEY (venue, trade_id)
);
CREATE VIEW IF NOT EXISTS unique_trades AS
  SELECT * FROM trades WHERE conflicting=0 AND clock_flag!='future';
"""


def timestamp(text):
    dt = datetime.fromisoformat(text)
    if dt.utcoffset() is None:
        raise ValueError("Missing timezone")
    return dt.astimezone(UTC)


def level(values):
    if values is None:
        return None, None
    price, size = map(Decimal, values)
    if (not price.is_finite() or not size.is_finite() or not 0 < price < 1 or size <= 0
            or not 0 < float(size) < float("inf")):
        raise ValueError("Invalid price or quantity")
    return float(price), float(size)


def insert(db, venue, capture, row):
    received = timestamp(row["received"])
    exchange = timestamp(row["timestamp"]) if row["timestamp"] else None
    flag = "unknown" if exchange is None else "future" if exchange > received else "ok"
    if exchange and "trade_id" not in row and (received-exchange).total_seconds() > 3600:
        flag = "over_hour"
    ids = (row["scope"], row["event"], row["market"], row["asset"], row["outcome"])
    if not all(ids) or row["scope"] not in kalshi.SERIES:
        raise ValueError("Missing identity or unknown scope")
    at = received.isoformat(timespec="microseconds")
    common = (venue, *ids, row["source"], at,
              exchange.isoformat(timespec="microseconds") if exchange else None, flag)
    if "trade_id" in row:
        if not row["trade_id"] or not exchange:
            return "unidentified"
        price, size = level((row["price"],row["size"]))
        # Preserve first observation for as-of work. Quarantine a reused ID
        # if any economic field changed instead of taking a later correction.
        db.execute("""
            INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,0)
            ON CONFLICT (venue, trade_id) DO UPDATE SET
              conflicting = conflicting OR
                (market_id,asset_id,exchange_utc,price,size,block_trade) IS NOT
                (excluded.market_id,excluded.asset_id,excluded.exchange_utc,
                 excluded.price,excluded.size,excluded.block_trade),
              capture = CASE WHEN excluded.received_utc < received_utc THEN excluded.capture ELSE capture END,
              clock_flag = CASE WHEN excluded.received_utc < received_utc THEN excluded.clock_flag ELSE clock_flag END,
              received_utc = min(received_utc,excluded.received_utc),
              last_seen_utc = max(last_seen_utc,excluded.received_utc),
              observations = observations+1
        """, (*common,row["trade_id"],price,size,row.get("block"),capture,at))
        return "trade"
    bid, qty_b = level(row.get("bid"))
    ask, qty_a = level(row.get("ask"))
    if row.get("invalid"):
        state = "invalid"
    elif row.get("missing"):
        state = "missing"
    elif bid is not None and ask is not None:
        state = "two_sided" if bid < ask else "crossed_or_locked"
    else:
        state = "empty" if bid is None and ask is None else "one_sided"
    db.execute("INSERT INTO snapshots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (*common,bid,qty_b,ask,qty_a,state,row.get("restricted"),capture))
    return "snapshot"


def inventory(db):
    return dict(receipts=db.execute("SELECT count(*) FROM receipts").fetchone()[0],
                snapshots=dict(db.execute("SELECT venue,count(*) FROM snapshots GROUP BY venue")),
                unique_trades=dict(db.execute("SELECT venue,count(*) FROM unique_trades GROUP BY venue")),
                conflicts=db.execute("SELECT count(*) FROM trades WHERE conflicting").fetchone()[0],
                unidentified=db.execute("SELECT coalesce(sum(unidentified_trades),0) FROM receipts").fetchone()[0])


def clean():
    """Incrementally import completed private receipts. Never access the network."""
    OUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    imported, failures = 0, {}
    with closing(sqlite3.connect(DB, timeout=10)) as db:
        db.executescript(SCHEMA)
        seen = {row[0] for row in db.execute("SELECT capture FROM receipts")}
        for venue, module, markers in [
            ("kalshi", kalshi, kalshi.ROOT.glob("*/sha256")),
            ("polymarket", polymarket, polymarket.ROOT.glob("????-??-??/*.json")),
        ]:
            for marker in sorted(markers):
                key = str(marker.relative_to(ROOT / "data"))
                if key in seen:
                    continue
                path = marker.parent if venue == "kalshi" else marker
                try:
                    meta = module.verified(path)
                    status = meta["status" if venue == "kalshi" else "result"]
                    counts = {"snapshot":0, "trade":0, "unidentified":0}
                    with db:
                        db.execute("BEGIN IMMEDIATE")
                        if db.execute("SELECT 1 FROM receipts WHERE capture=?", (key,)).fetchone():
                            continue
                        if status in ("complete","ok","partial"):
                            for row in module.normalized(path):
                                counts[insert(db, venue, key, row)] += 1
                        db.execute("INSERT INTO receipts VALUES (?,?,?,?,?,?)",
                                   (key, venue, status, *counts.values()))
                    imported += 1
                except (KeyError, TypeError, ValueError, ArithmeticError, OSError, OverflowError) as exc:
                    failures[key] = type(exc).__name__
        result = inventory(db)
        return dict(state="review" if failures or result["conflicts"] else "ok",
                    imported=imported, failures=failures, **result)


def execute(action):
    if action == "clean":
        return clean()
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
                  venues=dict(zip(VENUES, results)))
    if action != "status":
        report["clean"] = clean()
        if report["clean"]["state"] != "ok":
            report["state"] = "review"
    report["finished"] = datetime.now(UTC).isoformat()
    if action != "status":
        temp = slot.with_suffix(".tmp")
        temp.write_text(json.dumps(report, sort_keys=True, indent=2)+"\n")
        temp.rename(slot.with_suffix(".json"))
    else:
        if DB.exists():
            with closing(sqlite3.connect(DB.as_uri()+"?mode=ro", uri=True)) as db:
                report["clean"] = inventory(db)
                if report["clean"]["conflicts"]:
                    report["state"] = "review"
        latest = max(OUT.glob("*.started"), default=None)
        if latest:
            report["last_attempt"] = latest.stem
            report["last_report"] = (json.loads(latest.with_suffix(".json").read_text())["state"]
                                     if latest.with_suffix(".json").exists() else "unfinished")
    return report


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "tick", "once", "plist", "clean"))
    action = parser.parse_args().action
    if action == "plist":
        sys.stdout.buffer.write(plist())
    else:
        result = execute(action)
        print(json.dumps(result, sort_keys=True))
        raise SystemExit(int(result["state"] == "review"))
