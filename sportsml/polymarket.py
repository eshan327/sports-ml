"""Capture public MLB prediction-market data. No account, trading or private channels."""

import argparse
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
import gzip
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.parse import urlencode
from uuid import uuid4

from .fetch import checksum

ROOT = Path(__file__).resolve().parents[1] / "data/polymarket"
EVENTS = "https://gamma-api.polymarket.com/events/keyset"
BOOKS = "https://clob.polymarket.com/books"
WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
TAG = "100381"  # Gamma /sports, sport=mlb, primaryTagId
EXCLUDED = {"gaming", "video-games", "esports"}


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def request(url, deadline, assets=None):
    remaining = deadline-time.monotonic()
    if remaining < 1:
        raise TimeoutError
    cmd = ["curl", "-q", "-sS", "--compressed", "--proto", "=https",
           "--max-time", str(round(min(10, remaining), 2)), "--write-out", "%{http_code}", url]
    body = None
    if assets is not None:
        if url != BOOKS:
            raise ValueError("Unknown data endpoint")
        # POST /books is the documented batch read for public depth.
        cmd.extend(["-H", "Content-Type: application/json", "--data-binary", "@-"])
        body = json.dumps([{"token_id": x} for x in assets]).encode()
    sent = now()
    reply = subprocess.run(cmd, input=body, capture_output=True, timeout=min(12, remaining))
    received = now()
    if reply.returncode:
        raise RuntimeError(f"curl_{reply.returncode}")
    if reply.stdout[-3:] != b"200":
        raise RuntimeError("http_" + reply.stdout[-3:].decode("ascii", errors="replace"))
    return dict(sent=sent, received=received), json.loads(reply.stdout[:-3])


def classify(event):
    tags = event.get("tags") or []
    if not any(str(t["id"]) == TAG and t.get("slug") == "mlb" for t in tags):
        return None
    if EXCLUDED.intersection(t.get("slug") for t in tags) or not event.get("active") or event.get("closed"):
        return None
    if (event.get("gameId") or (event.get("seriesSlug") == "mlb" and event.get("startTime"))
            or any(m.get("gameStartTime") and m.get("sportsMarketType")
                   for m in event.get("markets", []))):
        return "game"
    return "future"


def array(items):
    values = json.loads(items) if isinstance(items, str) else items
    if not isinstance(values, list):
        raise ValueError("Malformed token list")
    return values


def discover(write, stats, deadline):
    assets, seen = {}, set()
    params = dict(tag_id=TAG, active="true", closed="false", limit=50)
    for _ in range(8):
        times, page = request(EVENTS+"?"+urlencode(params), deadline)
        stats["pages"] += 1
        for event in page["events"]:
            kind = classify(event)
            if not kind:
                stats["excluded"] += 1
                continue
            eid = str(event["id"])
            if eid in seen:
                stats["duplicate_events"] += 1
                continue
            seen.add(eid)
            stats[kind+"_events"] += 1
            write(dict(source="gamma", kind=kind, **times, event=event))
            for market in event["markets"]:
                if (not market.get("active") or market.get("closed") or market.get("archived")
                        or not market.get("enableOrderBook")):
                    stats["inactive_markets"] += 1
                    continue
                try:
                    ids = array(market.get("clobTokenIds"))
                    outcomes = array(market.get("outcomes"))
                    if (len(ids) != len(outcomes) or len(ids) < 2 or not market.get("conditionId")
                            or any(not isinstance(t,str) or not t.isdigit() for t in ids)
                            or len(set(ids)) != len(ids)):
                        raise ValueError
                except (ValueError, TypeError):
                    stats["bad_mappings"] += 1
                    continue
                stats[kind+"_markets"] += 1
                if market.get("restricted") or event.get("restricted"):
                    stats["restricted_markets"] += 1
                for token, outcome in zip(ids, outcomes, strict=True):
                    mapping = dict(kind=kind, event_id=eid, market_id=market["id"],
                                   condition=market["conditionId"], outcome=outcome)
                    if token in assets and assets[token] != mapping:
                        raise ValueError("Conflicting token mapping")
                    assets[token] = mapping
        cursor = page.get("next_cursor")
        if not cursor:
            break
        params["after_cursor"] = cursor
    else:
        stats["page_limit"] += 1
    return dict(sorted(assets.items(), key=lambda pair: pair[1]["kind"] != "game"))


def depth(book):
    """Validate the two sides independently. A sparse book can be one-sided."""
    if int(book["timestamp"]) <= 0:
        raise ValueError("Invalid exchange clock")
    tops = {}
    for side, best in (("bids",max), ("asks",min)):
        levels = {}
        for row in book[side]:
            price, size = Decimal(row["price"]), Decimal(row["size"])
            if (not price.is_finite() or not size.is_finite() or not 0 < price < 1
                    or size <= 0 or price in levels):
                raise ValueError("Invalid level")
            levels[price] = size
        if levels:
            p = best(levels)
            tops[side] = dict(price=str(p), size=str(levels[p]), levels=len(levels))
    if len(tops) == 2 and Decimal(tops["bids"]["price"]) >= Decimal(tops["asks"]["price"]):
        raise ValueError("Crossed or locked")
    return tops


def books(write, stats, assets, deadline):
    captured = set()
    tokens = list(assets)
    stats["assets"] = len(tokens)
    stats["game_assets"] = sum(a["kind"] == "game" for a in assets.values())
    for i in range(0, min(len(tokens), 2000), 100):
        batch = tokens[i:i+100]
        times, reply = request(BOOKS, deadline, batch)
        if not isinstance(reply,list):
            raise ValueError("Expected book list")
        counts = Counter(str(book["asset_id"]) for book in reply)
        for book in reply:
            token = str(book["asset_id"])
            if (token not in batch or counts[token] != 1
                    or book.get("market") != assets[token]["condition"]):
                stats["identity_errors"] += 1
                continue
            record = dict(source="clob", **times, **assets[token], book=book)
            try:
                tops = depth(book)
            except (KeyError, TypeError, ValueError, InvalidOperation):
                record["invalid"] = True
                stats["invalid_books"] += 1
            else:
                record["top"] = tops
                stats[("empty", "one_sided", "two_sided")[len(tops)]] += 1
                stats[record["kind"]+"_books"] += 1
                lag = datetime.fromisoformat(times["received"]).timestamp()-int(book["timestamp"])/1000
                if lag > 3600:
                    stats["book_clock_over_hour"] += 1
                if lag < 0:
                    stats["future_clock"] += 1
                captured.add(token)
            write(record)
    stats["unavailable_assets"] = len(tokens)-len(captured)
    return [token for token in tokens if token in captured]


def sample(write, stats, tokens, deadline, assets):
    from websockets.sync.client import connect
    remaining = deadline-time.monotonic()
    if remaining < 10:
        return "time_limit"
    chosen = tokens[:100]
    stats["ws_assets"] = len(chosen)
    with connect(WS, open_timeout=5, close_timeout=1, max_size=8*1024*1024) as ws:
        ws.send(json.dumps(dict(type="market", assets_ids=chosen, initial_dump=True)))
        stop = min(deadline-2, time.monotonic()+4)
        while time.monotonic() < stop and stats["ws_frames"] < 100:
            try:
                raw = ws.recv(timeout=max(.01, stop-time.monotonic()))
            except TimeoutError:
                break
            received = now()
            events = json.loads(raw)
            events = events if isinstance(events,list) else [events]
            stats["ws_frames"] += 1
            for event in events:
                ids = [event["asset_id"]] if "asset_id" in event else [
                    r["asset_id"] for r in event.get("price_changes", [])]
                if not ids or not all(t in chosen for t in ids):
                    stats["ws_skipped"] += 1
                    continue
                kinds = {assets[token]["kind"] for token in ids}
                if len(kinds) != 1:
                    stats["ws_skipped"] += 1
                    continue
                stats["ws_events"] += 1
                if event.get("event_type") == "book":
                    stats["ws_snapshots"] += 1
                write(dict(source="market_ws", kind=kinds.pop(), received=received, event=event))
    return "sampled" if stats["ws_events"] else "no_data"


def capture():
    deadline = time.monotonic()+72
    started = datetime.now(UTC)
    folder = ROOT / started.date().isoformat()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = started.strftime("%H%M%S%f")+"-"+uuid4().hex[:8]
    path = folder/(key+".jsonl.gz")
    stats = Counter()
    status = dict(started=started.isoformat(), file=path.name, counts=stats, websocket="not_attempted")
    with gzip.open(path,"xt",encoding="utf8") as f:
        def write(row):
            print(json.dumps(row, separators=(",",":"), allow_nan=False),file=f)
        try:
            assets = discover(write, stats, deadline)
            tokens = books(write, stats, assets, deadline)
            partial = any(stats[k] for k in ("identity_errors","page_limit","bad_mappings","unavailable_assets"))
            status["result"] = "partial" if partial else "ok" if assets else "no_open_books"
        except Exception as exc:
            status["result"] = "failed"
            status["error"] = str(exc) if type(exc) is RuntimeError else type(exc).__name__
        else:
            if tokens:
                try:
                    status["websocket"] = sample(write, stats, tokens, deadline, assets)
                except Exception as exc:
                    status["websocket"] = type(exc).__name__
    status.update(finished=now(), sha256=checksum(path))
    # Publish a completion marker only after the compressed receipt closes.
    temp = folder/(key+".tmp")
    with temp.open("x") as f:
        json.dump(status,f,indent=2,sort_keys=True)
    temp.rename(folder/(key+".json"))
    return status


def verified(path):
    status = json.loads(path.read_text())
    if checksum(path.with_suffix(".jsonl.gz")) != status["sha256"]:
        raise ValueError("Receipt digest mismatch")
    return status


def latest():
    path = max(ROOT.glob("????-??-??/*.json"),default=None)
    return verified(path) if path else {"result":"no_captures"}


def normalized(path):
    """Only full book snapshots and identified trade prints, never price-change deltas."""
    assets = {}
    with gzip.open(path.with_suffix(".jsonl.gz"), "rt") as f:
        for line in f:
            r = json.loads(line)
            if r["source"] == "gamma":
                event = r["event"]
                if classify(event) != r["kind"]:
                    raise ValueError("Invalid MLB event")
                for market in event["markets"]:
                    if not market.get("clobTokenIds") or not market.get("outcomes"):
                        continue
                    for token, outcome in zip(array(market["clobTokenIds"]), array(market["outcomes"]), strict=True):
                        meta = dict(scope=r["kind"]+"s", event=str(event["id"]), market=str(market["id"]),
                                    asset=token, outcome=outcome, restricted=event.get("restricted") or market.get("restricted"))
                        value = (market["conditionId"], meta)
                        if assets.setdefault(token, value) != value:
                            raise ValueError("Repeated asset identity")
                continue
            ws = r["source"] == "market_ws"
            book = r["event"] if ws else r["book"]
            kind = book.get("event_type") if ws else "book"
            if kind not in ("book", "last_trade_price"):
                continue
            condition, meta = assets[book["asset_id"]]
            if book["market"] != condition:
                raise ValueError("Mismatched condition")
            row = dict(**meta, source="ws" if ws else "rest", received=r["received"],
                       timestamp=datetime.fromtimestamp(int(book["timestamp"])/1000, UTC).isoformat())
            if kind == "last_trade_price":
                yield dict(row, trade_id=book.get("trade_id"), price=book["price"], size=book["size"])
                continue
            try:
                top = depth(book)
            except (KeyError, TypeError, ValueError, InvalidOperation):
                yield dict(row, invalid=True)
                continue
            def level(side):
                return (top[side]["price"], top[side]["size"]) if side in top else None
            yield dict(row, bid=level("bids"), ask=level("asks"))


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Read the latest completed receipt")
    args = parser.parse_args()
    result = latest() if args.offline else capture()
    print(json.dumps(result,sort_keys=True))
    if result["result"] in {"failed","partial","no_captures"}:
        raise SystemExit(1)
