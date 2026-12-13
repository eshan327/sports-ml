"""H16. Compare the pregame home YES midpoint with two matched sportsbook pairs."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, UTC
from hashlib import sha256
import json
from pathlib import Path
from statistics import fmean, median
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

import duckdb

from .baseball import CREDIT
from .capture import EAST
from .contracts import devig
from .fetch import checksum
from .replay import interval

ROOT = Path("data/exchange_history")
BASE = "https://external-api.kalshi.com/trade-api/v2/"
CODES = dict(ARI="AZ", CHA="CWS", CHN="CHC", KCA="KC", NYA="NYY", NYN="NYM", TBA="TB",
             LAN="LAD", ANA="LAA", WAS="WSH", SDN="SD", SLN="STL", SFN="SF")
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def request(path, name, download, hashes):
    dest = ROOT/(name+".json")
    meta = dest.with_suffix(".meta")
    if not dest.exists() and download:
        for i in range(5):
            try:
                time.sleep(1)
                with urlopen(BASE+path, timeout=30) as response:
                    raw = response.read()
                break
            except HTTPError as exc:
                if exc.code not in {429, 500, 502, 503} or i == 4:
                    raise
                time.sleep(max(8*2**i, int(exc.headers.get("Retry-After") or 0)))
        json.loads(raw)
        with dest.open("xb") as f:
            f.write(raw)
        meta.write_text(json.dumps(dict(path=path, sha256=sha256(raw).hexdigest(),
                                        received=datetime.now(UTC).isoformat())))
    record = json.loads(meta.read_bytes())
    hashes[name] = checksum(dest)
    if record["sha256"] != hashes[name] or record["path"] != path:
        raise ValueError(f"Archive mismatch for {name}")
    return json.loads(dest.read_bytes())


def inventory(download, hashes):
    groups = defaultdict(list)
    for kind, path in (("live", "markets"), ("historical", "historical/markets")):
        params = dict(limit=1000, series_ticker="KXMLBGAME")
        if kind == "live":
            params["status"] = "settled"
        for n in range(50):
            data = request(path+"?"+urlencode(params), f"{kind}-{n:02d}", download, hashes)
            for m in data["markets"]:
                if not m["ticker"].startswith("KXMLBGAME-"):
                    raise ValueError("Unexpected series")
                groups[m["ticker"]].append(m)
            if not data.get("cursor"):
                break
            params["cursor"] = data["cursor"]
        else:
            raise ValueError("Incomplete pagination")
    return groups


def identify(row):
    h, a = [CODES.get(row[k], row[k]) for k in ("home", "away")]
    t = datetime.fromisoformat(row["start"]).astimezone(EAST)
    stamp = f"{t:%y}{MONTHS[t.month-1]}{t:%d%H%M}"
    return f"KXMLBGAME-{stamp}{a}{h}-{h}", int(t.timestamp())-3600


def price(row, markets, download, hashes):
    ticker, edge = identify(row)
    out = dict(ticker=ticker, cutoff=edge)
    if len(markets.get(ticker, [])) != 1:
        return out | dict(state="identity")
    path = f"historical/markets/{ticker}/candlesticks?start_ts={edge-300}&end_ts={edge}&period_interval=1"
    bars = request(path, ticker, download, hashes)
    if bars["ticker"] != ticker:
        raise ValueError("Candle ticker changed")
    eligible = [q for q in bars["candlesticks"] if edge-300 < q["end_period_ts"] <= edge]
    if not eligible:
        return out | dict(state="no_bar")
    last = max(q["end_period_ts"] for q in eligible)
    q, = [q for q in eligible if q["end_period_ts"] == last]
    try:
        b, a = [float(q[k]["close"]) for k in ("yes_bid", "yes_ask")]
        if not 0 < b < a < 1:
            raise ValueError()
    except (KeyError, TypeError, ValueError):
        return out | dict(state="invalid_pair")
    out.update(age=edge-last, volume=float(q["volume"]), bid=b, ask=a, spread=a-b, midpoint=(a+b)/2)
    label = row["label"]
    if label["state"] != "matched":
        return out | dict(state="ungraded")
    h, a = label["scores"]
    if h == a or markets[ticker][0]["result"] != ("yes" if h > a else "no"):
        return out | dict(state="disputed")
    return out | dict(state="graded", y=int(h > a))


def run(download=False):
    ROOT.mkdir(exist_ok=True, parents=True)
    hashes = {}
    markets = inventory(download, hashes)
    books = defaultdict(dict)
    with duckdb.connect("data/catalog/mlb.duckdb", read_only=True) as db:
        db.execute("set enable_progress_bar=false")
        for gid, book, home, away in db.execute("""
            SELECT game_id, book, first_price, second_price FROM smart_pairs_60m
            WHERE market='moneyline' AND book IN ('draftkings','fanduel')
        """).fetchall():
            if book in books[gid]:
                raise ValueError("Repeated book")
            books[gid][book] = devig([home, away])[0]
    rows = []
    source = Path("data/replay/primary.jsonl")
    for row in map(json.loads, source.read_text().splitlines()):
        pair = books[row["id"]]
        if len(pair) < 2:
            continue
        r = price(row, markets, download, hashes)
        r.update(game=row["id"], day=row["day"], books=fmean(pair.values()), **pair)
        if "midpoint" in r:
            r["blend"] = (r["midpoint"]+r["books"])/2
        rows.append(r)
    if len(rows) != 191 or len({r["ticker"] for r in rows}) != len(rows):
        raise ValueError("Crosswalk changed")
    audit = ROOT/"paired.jsonl"
    audit.write_text("".join(json.dumps(r, sort_keys=True)+"\n" for r in rows))
    matched = [r for r in rows if "midpoint" in r]
    graded = [r for r in matched if r["state"] == "graded"]
    scores = {key: fmean((r[key]-r["y"])**2 for r in graded)
              for key in ("midpoint", "draftkings", "fanduel", "books", "blend")}
    report = dict(credit=CREDIT, series="KXMLBGAME", source=BASE, unique=len(markets),
                  raw=sum(map(len, markets.values())), status=Counter(r["state"] for r in rows),
                  median_spread=median(r["spread"] for r in matched),
                  median_abs_gap=median(abs(r["midpoint"]-r["books"]) for r in matched),
                  zero_volume=sum(r["volume"] == 0 for r in matched),
                  bar_age_seconds=Counter(r["age"] for r in matched), brier=scores,
                  delta=interval([(r["day"], (r["midpoint"]-r["y"])**2-(r["books"]-r["y"])**2)
                                  for r in graded]),
                  raw_digest=sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest(),
                  inputs={str(p): checksum(p) for p in (source, audit, Path("research/protocol-v17.md"),
                                                        Path("research/runs/catalog.json"))})
    (ROOT/"report.json").write_text(json.dumps(report, sort_keys=True, indent=2)+"\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Fetch missing public market history")
    run(parser.parse_args().download)
