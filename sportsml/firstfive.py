"""H13. Infer first-five leads from paired half-run lines and compare relief exposure."""
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta
import json
from pathlib import Path
from random import Random
from statistics import fmean

import duckdb

from . import baseball, fetch, replay, workload
from .contracts import devig, overround

OUT = Path("data/firstfive")
EVENTS = Path("data/replay/primary.jsonl")
REST = Path("data/depletion/games.csv")
PROTOCOL = Path("research/protocol-v14.md")


def read_prices():
    paths = []
    for name, meta in fetch.inputs().items():
        if name.endswith(".parquet"):
            fetch.acquire((name, meta), offline=True)
            paths.append(str(fetch.RAW / name))
    with duckdb.connect(config={"threads": 3}) as db:
        db.read_parquet(paths).create_view("prices")
        # Without a tie policy the first-half moneyline cannot be graded.
        excluded = db.sql("""
            SELECT side, count(*), count(contract_id), count(line)
            FROM prices WHERE market='1st half moneyline' GROUP BY side ORDER BY side
        """).fetchall()
        # RANK preserves every conflicting latest quote in a single scan.
        rows = db.sql("""
            SELECT game_id, side, line, ts, odds, is_deleted, is_suspended
            FROM prices WHERE book='fanduel' AND side IN ('home','away')
            AND ((market='1st half run line' AND abs(line)=0.5)
                 OR (market='moneyline' AND line IS NULL AND NOT is_alt))
            AND ts <= start_time - INTERVAL 60 MINUTE
            QUALIFY rank() OVER (PARTITION BY game_id, side, line ORDER BY ts DESC) = 1
        """).fetchall()
    prices = defaultdict(lambda: defaultdict(list))
    for gid, side, line, *tick in rows:
        prices[gid][side, line].append(tuple(tick))
    audit = {k: dict(rows=n, contract_ids=c, lines=l) for k, n, c, l in excluded}
    return prices, audit


def pair(quotes, at, side, line):
    other = "away" if side == "home" else "home"
    legs = [(side, line), (other, -line if line is not None else None)]
    ticks = []
    for leg in legs:
        latest = replay.collapse(quotes.get(leg, []))
        if not latest:
            return dict(state="absent")
        tick = latest[-1]
        if tick.state != "open":
            return dict(state=tick.state)
        if not 0 <= (at-tick.ts).total_seconds() <= 1800:
            return dict(state="stale")
        ticks.append(tick)
    if abs((ticks[0].ts-ticks[1].ts).total_seconds()) > 120:
        return dict(state="asynchronous")
    odds = [t.odds for t in ticks]
    if not 0 <= overround(odds) <= .15:
        return dict(state="overround")
    return dict(state="open", p=devig(odds)[0], odds=odds, times=[t.ts for t in ticks])


def board(quotes, at):
    pairs = dict(home=pair(quotes, at, "home", -.5), away=pair(quotes, at, "away", -.5),
                 full=pair(quotes, at, "home", None))
    if any(v["state"] != "open" for v in pairs.values()):
        return dict(pairs=pairs, state="incomplete")
    h, a = pairs["home"]["p"], pairs["away"]["p"]
    if h+a >= 1:
        return dict(pairs=pairs, state="incoherent")
    return dict(pairs=pairs, state="ok", probs=[h, 1-h-a, a],
                conditional=h/(h+a), full=pairs["full"]["p"])


def scores():
    prior, labels = Counter(), {}
    for g, _, lines in workload.logs(years=(*range(2018, 2024), 2026)):
        if (not g.decisive or g.day != g.completed or g.number != "0"
                or g.outs < (51 if g.home_score > g.away_score else 54)):
            continue
        home, away = [workload.linescore(s)[:5] for s in lines]
        if len(home) != 5 or len(away) != 5 or None in home+away:
            continue
        h, a = sum(home), sum(away)
        result = 0 if h > a else 1 if h == a else 2
        if g.day.year == 2026:
            labels[g.game_id] = dict(outcome=result, score5=[h, a], won=int(g.home_score > g.away_score))
        else:
            prior[result] += 1
    return [prior[i]/prior.total() for i in range(3)], prior.total(), labels


def brier(probs, result):
    return sum((p-int(i == result))**2 for i, p in enumerate(probs))


def partial(rows, outcome):
    """Coefficient of depletion after projecting out a constant and the F5 price."""
    x, z, y = ([r[k] for r in rows] for k in ("rest", "conditional", outcome))
    mx, mz, my = map(fmean, (x,z,y))
    x, z, y = ([v-m for v in values] for values, m in ((x,mx),(z,mz),(y,my)))
    zz = sum(v*v for v in z)
    if zz < 1e-12:
        return None
    beta = sum(a*b for a,b in zip(x,z))/zz
    residual = [v-beta*w for v,w in zip(x,z)]
    denom = sum(v*v for v in residual)
    return sum(v*w for v,w in zip(residual,y))/denom if denom > 1e-12 else None


def estimate(rows, key, slope=False):
    def statistic(sample):
        return partial(sample, key) if slope else fmean(r[key] for r in sample)
    days = defaultdict(list)
    for r in rows:
        days[r["day"]].append(r)
    output = dict(n=len(rows), days=len(days), estimate=statistic(rows) if rows else None)
    if len(rows) >= 30 and len(days) >= 10:
        rng = Random(1301)
        groups = [days[d] for d in sorted(days)]
        vals = [statistic([r for g in rng.choices(groups,k=len(groups)) for r in g])
                for _ in range(2000)]
        if None not in vals:
            vals.sort()
            output["date_ci95"] = [vals[49], vals[1949]]
    return output


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    prices, excluded = read_prices()
    prior, n, labels = scores()
    with REST.open() as f:
        rest = {r["game"]: float(r["rest"]) for r in csv.DictReader(f)}
    rows, ledger = [], OUT/"games.jsonl"
    with EVENTS.open() as source, ledger.open("w") as dest:
        for line in source:
            event = json.loads(line)
            at = datetime.fromisoformat(event["start"]).replace(tzinfo=None) - timedelta(minutes=60)
            row = dict(id=event["id"], day=event["day"], at=at, **board(prices[event["id"]], at))
            gid = event["label"].get("game_id")
            if gid in labels and row["state"] == "ok":
                row.update(game=gid, **labels[gid])
                row["score"] = brier(row["probs"], row["outcome"])
                row["base"] = brier(prior, row["outcome"])
                row["difference"] = row["score"] - row["base"]
                if row["outcome"] != 1:
                    home = int(row["outcome"] == 0)
                    row["f5_loss"] = (row["conditional"]-home)**2
                    row["full_loss"] = (row["full"]-home)**2
                    row["decisive_delta"] = row["f5_loss"]-row["full_loss"]
                if gid in rest:
                    row.update(rest=rest[gid], full_pp=100*row["full"],
                               residual_pp=100*(row["won"]-row["full"]))
            rows.append(row)
            print(json.dumps(row, default=replay.encode, sort_keys=True, allow_nan=False), file=dest)
    valid = [r for r in rows if "game" in r]
    decisive = [r for r in valid if "decisive_delta" in r]
    matched = [r for r in valid if "rest" in r]
    paths = [PROTOCOL, EVENTS, REST, ledger, fetch.PIN,
             *(Path("data/baseball/raw")/p for p in baseball.FILES)]
    report = dict(credit=baseball.CREDIT, excluded_moneylines=excluded,
                  inputs={str(p): fetch.checksum(p) for p in paths},
                  prior=prior, prior_games=n, eligible=len(rows),
                  states=Counter(r["state"] for r in rows),
                  pairs={k: Counter(r["pairs"][k]["state"] for r in rows)
                         for k in ("home","away","full")},
                  ties=sum(r["outcome"]==1 for r in valid),
                  mean_tie=fmean(r["probs"][1] for r in valid) if valid else None,
                  brier={k:fmean(r[k] for r in sample) if sample else None for k,sample in
                         [("score", valid),("base", valid),("f5_loss", decisive),("full_loss", decisive)]},
                  three_way_delta=estimate(valid, "difference"),
                  decisive_delta=estimate(decisive, "decisive_delta"),
                  full_slope=estimate(matched, "full_pp", True),
                  residual_slope=estimate(matched, "residual_pp", True))
    text = json.dumps(report, allow_nan=False, indent=2, sort_keys=True)
    (OUT/"report.json").write_text(text+"\n")
    print(text)


if __name__ == "__main__":
    main()
