"""C01. Reconcile historical simulations and audit their concentration and risk."""

from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import json
from math import fsum, isclose
from pathlib import Path
from random import Random

from .baseball import CREDIT
from .contracts import grade
from .fetch import checksum

OUT = Path("data/economics")
FILES = {
    "replay": Path("data/replay/primary.jsonl"),
    "history": Path("data/history/h03.csv"),
    "props": Path("data/props/events.jsonl"),
    "reversal": Path("data/reversal/games.jsonl"),
    "runline": Path("data/runline/decisions.json"),
}
FORECASTS = Path("data/runline/forecasts.json")
PROTOCOL = Path("research/protocol-v12.md")
DRAWS = 4000


def gameday(gid):
    return date.fromisoformat(gid[3:11])


@dataclass(frozen=True)
class Ticket:
    game: str
    net: float

    @property
    def day(self):
        return gameday(self.game)

    @property
    def stressed(self):
        return self.net - 0.01 - 0.02 * max(self.net, 0)


def load_rows(name):
    with FILES[name].open() as f:
        for line in f:
            yield json.loads(line)


def check(actual, expected):
    if not isclose(actual, expected, rel_tol=0, abs_tol=1e-8):
        raise ValueError(f"Unreconciled result {actual} versus {expected}")


def delayed(streams, expected):
    # H01 and H09 award the original price only if the later quote met its limit.
    for seconds in ("60", "300"):
        key = "H01_" + seconds
        subset = streams[key]
        refreshed = streams[key + "_refreshed"]
        for row in load_rows("replay"):
            order = row["order"]
            if not order or row["arrivals"][seconds]["state"] != "survived":
                continue
            result = row["label"]
            ticket = grade(market="moneyline", pick=order["pick"], stake=1,
                           decimal=order["price"], score_final=result["scores"])
            subset.append(Ticket(result["game_id"], ticket["net"]))
            updates = row["arrivals"][seconds]["board"]["ts"]
            if datetime.fromisoformat(updates[int(order["pick"] == "away")]) > datetime.fromisoformat(order["at"]):
                refreshed.append(subset[-1])
        frozen = expected["replay"]["variants"]["primary"]["delays"][seconds]
        check(len(refreshed), frozen["new_picked_side_tick"])
        check(len(subset), frozen["roi"]["n"])
        check(fsum(t.net for t in subset), frozen["total_net"])

    for direction in ("follow", "opposite"):
        key = "H09_" + direction
        for row in load_rows("props"):
            pair = row.get("strict")
            if not pair or pair["first"]["state"] != "ok":
                continue
            if row["status"] != "graded":
                raise ValueError("Unexpected ungraded first pair")
            over = (row["pick"] == "over") == (direction == "follow")
            side = int(not over)
            price = pair["first"]["prices"][side]
            win = (row["bases"] > 1.5) == over
            ticket = Ticket(row["gid"], price - 1 if win else -1)
            streams[key + "_initial"].append(ticket)
            later = pair["repeat"]
            if later["state"] == "ok" and later["prices"][side] >= price:
                streams[key + "_delayed"].append(ticket)
        for stage in ("initial", "delayed"):
            tickets = streams[key + "_" + stage]
            frozen = expected["props"]["strict"][direction][stage]
            check(len(tickets), frozen["positions"])
            check(fsum(t.net for t in tickets), frozen["net"])

    unresolved = []
    for row in load_rows("reversal"):
        if not row["day"].startswith("2026") or row["status"] != "entered":
            continue
        if row["label"]["state"] != "matched":
            unresolved.append(row["fade"])
        else:
            streams["H10"].append(Ticket(row["label"]["game_id"], row["fade_net"]))
    frozen = expected["reversal"]["periods"]["2026"]
    check(len(streams["H10"]) + len(unresolved), frozen["entered"])
    check(len(streams["H10"]), frozen["policies"]["fade_net"]["roi"]["n"])
    check(fsum(t.net for t in streams["H10"]), frozen["policies"]["fade_net"]["total"])
    return unresolved


def closing(streams, expected):
    with FILES["history"].open() as f:
        rows = list(csv.DictReader(f))
    frame = {r["retro_id"]: r for r in rows}
    check(len(frame), len(rows))
    check(len(frame), expected["history"]["h03"]["full"]["games"])
    check(len(frame), expected["runline"]["close"]["games"])
    forecasts = [r for r in json.loads(FORECASTS.read_text()) if r["year"] == 2026]
    check(len(forecasts), len(frame))
    if {r["game"] for r in forecasts} != set(frame):
        raise ValueError("Closing studies have different opportunity sets")
    for game, r in frame.items():
        if gameday(game).isoformat() != r["date"]:
            raise ValueError("Conflicting game date")
        if r["fade"]:
            payout = grade(market="moneyline", pick=r["fade"], stake=1,
                           american=float(r[r["fade"] + "_close"]),
                           score_final=[int(r["hs"]), int(r["aws"])])
            check(payout["net"], float(r["fade_net"]))
            streams["H03"].append(Ticket(game, payout["net"]))
    for r in json.loads(FILES["runline"].read_text()):
        if r["model"] != "joint":
            continue
        base = frame[r["game"]]
        payout = grade(market="run_line", pick=r["side"], stake=1, line=r["line"],
                       american=r["american"], score_final=[int(base["hs"]), int(base["aws"])])
        check(payout["net"], r["net"])
        streams["H11"].append(Ticket(r["game"], r["net"]))
    h03 = expected["history"]["h03"]["triggered"]
    h11 = expected["runline"]["closing_proxy"]["joint"]
    check(len(streams["H03"]), h03["games"])
    check(len(streams["H11"]), h11["counts"]["games"])
    check(fsum(t.net for t in streams["H03"]), h03["fade"]["net"])
    check(fsum(t.net for t in streams["H11"]), h11["net"])
    return frame


def combine(streams, frame):
    # A fixed scarcity scenario, using listed start as an ordering convention.
    streams["both"] = streams["H03"] + streams["H11"]
    committed = set()
    daily = Counter()
    for t in sorted(streams["both"], key=lambda x: (frame[x.game]["start"], x.game)):
        if t.game not in committed and daily[t.day] < 3:
            streams["capped"].append(t)
            committed.add(t.game)
            daily[t.day] += 1
    a, b = [{t.game: t.net for t in streams[k]} for k in ("H03", "H11")]
    overlap = sorted(a.keys() & b.keys())
    return dict(shared_games=len(overlap), shared_net=fsum(a[g]+b[g] for g in overlap),
                same_sign=sum(a[g]*b[g] > 0 for g in overlap),
                both_lose=sum(max(a[g], b[g]) < 0 for g in overlap))


def drawdown(values):
    cumulative = peak = largest = 0
    for x in values:
        cumulative += x
        peak = max(peak, cumulative)
        largest = max(largest, peak - cumulative)
    return largest


def audit(tickets):
    daily = defaultdict(list)
    for t in tickets:
        daily[t.day].append(t)
    days = sorted(daily)
    values = [fsum(t.net for t in daily[d]) for d in days]
    adverse = [fsum(t.stressed for t in daily[d]) for d in days]
    games = Counter(t.game for t in tickets)
    n, net = len(tickets), fsum(values)
    best = max(values, default=None)
    return dict(stakes=n, games=len(games), days=len(days),
                weeks=len({d.isocalendar()[:2] for d in days}),
                peak_game=max(games.values(), default=0),
                peak_day=max(map(len, daily.values()), default=0),
                effective_dates=n*n/sum(len(chunk)**2 for chunk in daily.values()) if n else None,
                best_day=best, worst_day=min(values, default=None),
                excluding_best_day=net-best if n else None,
                net=net, roi=net/n if n else None, after_cost=net-.01*n,
                stress_net=fsum(adverse), drawdown=drawdown(values),
                stress_drawdown=drawdown(adverse))


def blocks(frame, policies, weeks):
    """Keep both strategies and all their shared game outcomes in each sampled block."""
    first = min(map(gameday, frame))
    origin = first - timedelta(days=first.weekday())

    def slot(gid):
        return (gameday(gid) - origin).days // (7*weeks)

    opportunities = Counter(slot(gid) for gid in frame)
    count = max(opportunities) + 1
    rng = Random(1201)
    indices = [rng.choices(range(count), k=count) for _ in range(DRAWS)]
    denominators = [sum(opportunities[b] for b in sample) for sample in indices]
    profits = {}
    results = {}

    def estimate(numerators, denominators, active):
        ratios = sorted(x/y for x, y in zip(numerators, denominators, strict=True) if y)
        return dict(empty=DRAWS-len(ratios),
                    ci95=[ratios[int(.025*len(ratios))], ratios[int(.975*len(ratios))]]
                    if active >= 10 and ratios else None)

    for key, tickets in policies.items():
        stake, net = [0]*count, [0.0]*count
        for t in tickets:
            index = slot(t.game)
            stake[index] += 1
            net[index] += t.net
        active = sum(n > 0 for n in stake)
        profits[key] = [fsum(net[b] for b in sample) for sample in indices]
        turnover = [sum(stake[b] for b in sample) for sample in indices]
        results[key] = dict(active=active, net_per_game=fsum(net)/len(frame),
                            roi=estimate(profits[key], turnover, active),
                            per_game=estimate(profits[key], denominators, active))
    for x, y in (("H11", "H03"), ("capped", "both")):
        deltas = [a-b for a,b in zip(profits[x], profits[y], strict=True)]
        active = min(results[x]["active"], results[y]["active"])
        results[x + "_minus_" + y] = dict(net_per_game=results[x]["net_per_game"]-results[y]["net_per_game"],
                                          per_game=estimate(deltas, denominators, active))
    return dict(weeks=weeks, blocks=count, draws=DRAWS, seed=1201, results=results)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    reports = {key: Path("research/runs") / (key+".json") for key in FILES}
    expected = {key: json.loads(p.read_text()) for key, p in reports.items()}
    streams = defaultdict(list)
    unresolved = delayed(streams, expected)
    frame = closing(streams, expected)
    overlap = combine(streams, frame)
    risk = {k: audit(v) for k, v in streams.items()}
    known = risk["H10"]["net"]
    combined = {k: streams[k] for k in ("H03", "H11", "both", "capped")}
    report = dict(credit=CREDIT, universe=len(frame), overlap=overlap, risk=risk,
                  H10_unresolved=dict(count=len(unresolved),
                                      net_range=[known-len(unresolved), known+fsum(d-1 for d in unresolved)]),
                  bootstrap=[blocks(frame, combined, n) for n in (1,2)],
                  sha256={str(p): checksum(p) for p in [PROTOCOL, FORECASTS, *FILES.values(), *reports.values()]})
    (OUT/"report.json").write_text(json.dumps(report, sort_keys=True, allow_nan=False, indent=2)+"\n")
    print(json.dumps(report["overlap"]), "Reconciled", len(streams), "policy streams and scenarios.")


if __name__ == "__main__":
    main()
