"""Append one public read-only MLB observation. No account, signing or execution."""
import argparse
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
import gzip
import hashlib
import json
import os
from pathlib import Path
import signal
import time
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1] / "data/kalshi"
BASE = "https://external-api.kalshi.com/trade-api/v2/"
SERIES = {
    "games": ("KXMLBGAME", "KXMLBTOTAL", "KXMLBSPREAD", "KXMLBF5", "KXMLBF5TOTAL", "KXMLBF5SPREAD"),
    "props": ("KXMLBKS", "KXMLBTB"),
    "spring": ("KXMLBSTGAME",),
    "futures": ("KXMLB", "KXMLBAL", "KXMLBNL", "KXMLBALEAST", "KXMLBALCENT", "KXMLBALWEST",
                "KXMLBNLEAST", "KXMLBNLCENT", "KXMLBNLWEST"),
}


def now():
    return datetime.now(UTC).isoformat()


def write_new(path, data):
    with path.open("xb") as f:
        f.write(data)


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Capture:
    def __init__(self):
        self.started = now()
        key = datetime.fromisoformat(self.started).strftime("%Y%m%dT%H%M%S.%fZ") + "-" + uuid4().hex[:8]
        self.folder = ROOT / key
        self.folder.mkdir(mode=0o700, parents=True)
        self.requests = []
        self.last = 0.
        self.deadline = time.monotonic() + 75

    def get(self, route, **args):
        if route not in ("markets", "markets/orderbooks", "markets/trades"):
            raise ValueError("Unexpected public endpoint")
        time.sleep(max(0., self.last + .25 - time.monotonic()))
        self.last = time.monotonic()
        if self.deadline - self.last < 1:
            raise TimeoutError("Capture budget exhausted")
        name = f"{len(self.requests):03}.json.gz"
        url = BASE + route + "?" + urlencode(args, doseq=True)
        record = dict(url=url, sent=now())
        self.requests.append(record)
        with urlopen(url, timeout=min(8., self.deadline-self.last)) as response:
            raw = response.read(16_000_001)
            if len(raw) > 16_000_000:
                raise ValueError("Response too large")
            record.update(received=now(), http_status=response.status,
                          server_date=response.headers.get("Date"), bytes=len(raw), sha256=digest(raw))
        write_new(self.folder / name, gzip.compress(raw, mtime=0))
        record["file"] = name
        return json.loads(raw), record["received"]

    def save(self, summary):
        manifest = encoded(dict(started=self.started, finished=now(), requests=self.requests,
                                summary=summary))
        write_new(self.folder / "manifest.json", manifest)
        write_new(self.folder / "sha256", digest(manifest).encode())


def levels(values):
    """Fixed-point prices and contract quantities. Best bid first."""
    pairs = [(Decimal(p), Decimal(q)) for p, q in values]
    if len({p for p, _ in pairs}) != len(pairs) or any(
            not p.is_finite() or not q.is_finite() or not 0 < p < 1 or q <= 0 for p, q in pairs):
        raise ValueError("Invalid book level")
    return sorted(pairs, reverse=True)


def depth(book):
    bids = {side: levels(book[side + "_dollars"]) for side in ("yes", "no")}
    valid = all(bids.values())
    state = "two_sided" if valid else ("one_sided" if any(bids.values()) else "empty")
    if valid and bids["yes"][0][0] + bids["no"][0][0] >= 1:
        state = "crossed_or_locked"
    result = {"state": state}
    for side, other in (("yes", "no"), ("no", "yes")):
        prices = bids[side]
        asks = [(1-p, q) for p, q in bids[other]]
        result[side] = dict(bids=[[str(p), str(q)] for p, q in prices],
                            asks=[[str(p), str(q)] for p, q in asks])
    return result


def discover(session, summary):
    markets = {}
    for kind, tickers in SERIES.items():
        for series in tickers:
            cursor = ""
            count = 0
            for _ in range(3):
                params = dict(series_ticker=series, status="open", limit=1000)
                if cursor:
                    params["cursor"] = cursor
                data, received = session.get("markets", **params)
                for m in data["markets"]:
                    if (m["status"] != "active" or m["market_type"] != "binary"
                            or Decimal(m["notional_value_dollars"]) != 1
                            or not m["event_ticker"].startswith(series + "-")
                            or not m["ticker"].startswith(m["event_ticker"] + "-")):
                        summary["rejected"] += 1
                        continue
                    if m["ticker"] in markets:
                        summary["duplicates"] += 1
                        continue
                    markets[m["ticker"]] = dict(kind=kind, series=series, event=m["event_ticker"],
                        title=m["title"], market_received=received, updated=m.get("updated_time"),
                        close=m["close_time"], volume_24h=m["volume_24h_fp"])
                    count += 1
                cursor = data.get("cursor")
                if not cursor:
                    break
            summary["series"][series] = count
            if cursor:
                summary["page_cap"].append(series)
    return markets


def ranked(markets, kind):
    tickers = [t for t, m in markets.items() if m["kind"] == kind]
    return sorted(tickers, key=lambda t: (-Decimal(markets[t]["volume_24h"]), t))


def collect(session, summary):
    markets = discover(session, summary)
    sample = []
    trades = []
    for kind in SERIES:
        tickers = ranked(markets, kind)
        selected = tickers[:{"games": 600, "props": 200, "futures": 180, "spring": 60}[kind]]
        stats = dict(open=len(tickers), events=len({markets[t]["event"] for t in tickers}),
                     sampled=len(selected), books=Counter(), trade_markets=0, trades=0,
                     partial_trade_pages=0)
        summary["groups"][kind] = stats
        sample.extend(selected)
        trades.extend(tickers[:{"games": 8, "props": 3, "futures": 6, "spring": 3}[kind]])
    with (session.folder / "books.jsonl").open("xb") as f:
        for i in range(0, len(sample), 30):
            batch = sample[i:i+30]
            data, received = session.get("markets/orderbooks", tickers=batch)
            returned = {o["ticker"]: o for o in data["orderbooks"]}
            if len(returned) != len(data["orderbooks"]) or set(returned) - set(batch):
                raise ValueError("Unexpected book identities")
            for ticker in batch:
                m = markets[ticker]
                if ticker in returned:
                    levels_for_market = depth(returned[ticker]["orderbook_fp"])
                else:
                    levels_for_market = {"state": "missing"}
                summary["groups"][m["kind"]]["books"][levels_for_market["state"]] += 1
                f.write(encoded(dict(ticker=ticker, **m, received=received, **levels_for_market)))
    since = int(datetime.fromisoformat(session.started).timestamp()) - 86400
    with (session.folder / "trades.jsonl").open("xb") as f:
        for ticker in trades:
            data, received = session.get("markets/trades", ticker=ticker, limit=100, min_ts=since)
            kind = markets[ticker]["kind"]
            stats = summary["groups"][kind]
            stats["trade_markets"] += 1
            stats["partial_trade_pages"] += int(bool(data.get("cursor")))
            for r in data["trades"]:
                if (r["ticker"] != ticker or not r["trade_id"]
                        or datetime.fromisoformat(r["created_time"]).tzinfo is None
                        or Decimal(r["count_fp"]) <= 0):
                    raise ValueError("Unexpected trade identity, clock or size")
                f.write(encoded(dict(kind=kind, received=received, trade=r)))
                stats["trades"] += 1
    summary["files"] = {p.name: digest(p.read_bytes()) for p in session.folder.glob("*.jsonl")}


def verified(folder):
    """Only consume completed files named by this receipt's local digests."""
    manifest = (folder / "manifest.json").read_bytes()
    if digest(manifest) != (folder / "sha256").read_text():
        raise ValueError("Stored manifest digest mismatch")
    record = json.loads(manifest)
    for request in record["requests"]:
        if "file" in request and digest(gzip.decompress((folder / request["file"]).read_bytes())) != request["sha256"]:
            raise ValueError("Stored response digest mismatch")
    files = record["summary"].get("files", {})
    if record["summary"]["status"] == "complete" and set(files) != {"books.jsonl", "trades.jsonl"}:
        raise ValueError("Incomplete derived manifest")
    for name, expected in files.items():
        if digest((folder / name).read_bytes()) != expected:
            raise ValueError("Derived file digest mismatch")
    return record["summary"]


def latest():
    folder = max((p.parent for p in ROOT.glob("*/sha256")), default=None)
    if not folder:
        raise FileNotFoundError("No archived MLB snapshots")
    return verified(folder)


def normalized(folder):
    """Canonical outcomes with complementary asks. The listing update is not a book clock."""
    markets = {}
    with (folder / "books.jsonl").open() as f:
        for line in f:
            r = json.loads(line)
            if (r["series"] not in SERIES[r["kind"]] or not r["event"].startswith(r["series"]+"-")
                    or not r["ticker"].startswith(r["event"]+"-") or r["ticker"] in markets):
                raise ValueError("Invalid Kalshi market identity")
            meta = dict(scope=r["kind"], event=r["event"], market=r["ticker"])
            markets[r["ticker"]] = meta
            for outcome in ("yes", "no"):
                side = r.get(outcome, {})
                yield dict(**meta, asset=r["ticker"]+":"+outcome, outcome=outcome,
                           source="rest", received=r["received"], timestamp=None,
                           missing=r["state"]=="missing", restricted=None,
                           bid=next(iter(side.get("bids", [])), None),
                           ask=next(iter(side.get("asks", [])), None))
    with (folder / "trades.jsonl").open() as f:
        for line in f:
            r = json.loads(line)
            trade = r["trade"]
            meta = markets[trade["ticker"]]
            outcome = trade["taker_side"]
            if (r["kind"] != meta["scope"] or outcome not in ("yes","no")
                    or Decimal(trade["yes_price_dollars"])+Decimal(trade["no_price_dollars"]) != 1):
                raise ValueError("Invalid Kalshi trade")
            yield dict(**meta, asset=trade["ticker"]+":"+outcome, outcome=outcome,
                       source="rest", received=r["received"], timestamp=trade["created_time"],
                       trade_id=trade["trade_id"], price=trade[outcome+"_price_dollars"],
                       size=trade["count_fp"], block=trade.get("is_block_trade"))


def timeout(*_):
    raise TimeoutError("Collection wall-clock limit exceeded")


def run():
    session = Capture()
    summary = dict(started=session.started, path=str(session.folder.relative_to(ROOT.parents[1])), groups={}, series={},
                   rejected=0, duplicates=0, page_cap=[], status="incomplete")
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(80)
    try:
        collect(session, summary)
        summary["status"] = "complete"
    except Exception as exc:
        summary["error"] = type(exc).__name__
        if hasattr(exc, "code"):
            summary["http_error"] = exc.code
        raise
    finally:
        signal.alarm(0)
        summary.update(finished=now(), requests=len(session.requests))
        session.save(summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Verify latest capture and print its summary")
    os.umask(0o077)
    result = latest() if parser.parse_args().offline else run()
    print(json.dumps(result, indent=2))
    if result["status"] != "complete":
        raise SystemExit(1)
