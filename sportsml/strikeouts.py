"""H12. Evaluate historical starter strikeout lines using only prior start lengths."""
from collections import Counter, defaultdict
import csv
from datetime import UTC, date, datetime
from io import BufferedReader, TextIOWrapper
import json
import math
from pathlib import Path
from statistics import fmean
from zipfile import ZipFile

import duckdb

from . import baseball, deployment, fetch, history, props, workload
from .teams import TEAMS

OUT = Path("data/strikeouts")
MIN = props.MIN


def load_quotes(db):
    db.read_parquet(props.prepare(offline=True)).create_view("quotes")
    db.sql("""CREATE TEMP TABLE k AS
        SELECT game_id, player, start_time, ts, side, line, odds, result, won
        FROM quotes WHERE book='draftkings' AND market='player strikeouts'""")
    names, starts = defaultdict(set), defaultdict(set)
    for game, player, start in db.sql("SELECT DISTINCT game_id,player,start_time FROM k").fetchall():
        names[game, props.normalize(player)].add(player)
        starts[game].add(start)
    # Earlier of schedule and feed can move the cutoff at most 15 minutes.
    ticks = defaultdict(lambda: defaultdict(list))
    for game, player, line, ts, side, odds in db.sql("""
        SELECT game_id,player,line,ts,side,odds FROM k
        WHERE ts >= start_time - INTERVAL 135 MINUTE AND ts < start_time - INTERVAL 45 MINUTE
          AND side IN ('over','under') AND line IS NOT NULL
    """).fetchall():
        ticks[game, player][line].append((ts, side, odds))
    schedules = defaultdict(list)
    for day, home, away, stamp in db.sql("""
        SELECT date,home_team,away_team,epoch(start_time_utc) FROM 'data/raw/games.parquet'
        WHERE season='2026' AND season_type='regular'
    """).fetchall():
        if home in TEAMS and away in TEAMS and stamp is not None:
            teams = TEAMS[home], TEAMS[away]
            for club in teams:
                schedules[day, club].append((teams, datetime.fromtimestamp(stamp, UTC).replace(tzinfo=None)))
    return names, starts, ticks, schedules


def archives():
    fixtures, directory, clubs = defaultdict(list), defaultdict(set), defaultdict(set)
    logs, starters = {}, {}
    with ZipFile(props.OUT / "2026csvs.zip") as archive:
        with archive.open("2026allplayers.csv") as stream:
            for row in csv.DictReader(TextIOWrapper(stream, encoding="latin1")):
                directory[props.normalize(row["first"]+" "+row["last"])].add(row["id"])
                clubs[row["id"]].add(row["team"])
    for name, years in baseball.FILES.items():
        with ZipFile(workload.ROOT / "raw" / name) as z:
            for year in years:
                if year not in (2025, 2026):
                    continue
                with z.open(f"gl{year}.txt") as stream:
                    for row in csv.reader(TextIOWrapper(stream, encoding="latin1")):
                        g = baseball.parse(row, year)
                        gid = g.game_id
                        logs[gid] = g
                        starters[gid] = row[103], row[101]
                        for club in (g.home, g.away):
                            fixtures[g.day, club].append(g)
    by_id, pitchers = defaultdict(list), defaultdict(list)
    path = deployment.OUT / "pitching.zip"
    if fetch.checksum(path) != deployment.SHA:
        raise ValueError("Pitching archive changed")
    # Buffer decompression across rows and decode only the relevant seasons.
    with ZipFile(path) as z, BufferedReader(z.open("pitching.csv"), 1 << 20) as stream:
        text = (b.decode("latin1") for b in stream if b[3:7] in (b"2025", b"2026") or b.startswith(b"gid,"))
        for r in csv.DictReader(text):
            if r["stattype"] != "value" or r["gametype"] != "regular":
                continue
            gid = r["gid"]
            g = logs[gid]
            if g.day != g.completed or g.forfeit:
                continue
            outing = dict(day=g.day, game=gid, team=r["team"], start=r["p_gs"] == "1",
                          bf=int(r["p_bfp"]), k=int(r["p_k"]))
            by_id[r["id"]].append(outing)
            pitchers[gid, r["id"]].append(outing)
    return fixtures, directory, clubs, by_id, logs, starters, pitchers


def prior(outings, day):
    rows = sorted([r for r in outings if 1 <= (day-r["day"]).days <= 365],
                  key=lambda r: (r["day"], r["game"]), reverse=True)
    if sum(r["start"] for r in rows[:3]) < 2:
        return None
    starts = [r for r in rows if r["start"]][:10]
    if len(starts) < 10 or not sum(r["bf"] for r in starts):
        return None
    ks = sum(r["k"] for r in starts)
    bf = [r["bf"] for r in starts]
    return dict(club=rows[0]["team"], last=rows[0]["game"], ks=ks, bf=bf,
                recent=fmean(bf[:3]), mean_bf=fmean(bf),
                length_change=(fmean(bf[:3])-fmean(bf[3:]))*ks/sum(bf))


def identify(event, starts, schedules, retro):
    fixtures, directory, clubs, by_id = retro[:4]
    if len(starts) != 1 or None in starts:
        return "unstable_start"
    listed = next(iter(starts))
    local = listed.replace(tzinfo=UTC).astimezone(props.EAST)
    day = local.date()
    event["date"] = day.isoformat()
    if not date(2026, 3, 1) <= day <= date(2026, 6, 30) or local.hour < 13:
        return "date_or_time"
    matches = directory[event["key"]]
    if len(matches) != 1:
        return "unresolved_name"
    pid = next(iter(matches))
    record = prior(by_id[pid], day)
    if record is None:
        return "insufficient_start_history"
    club = record["club"]
    if club not in clubs[pid]:
        return "prior_team_conflict"
    games, schedule = fixtures[day, club], schedules[day.isoformat(), club]
    if len(games) != 1 or len(schedule) != 1:
        return "ambiguous_fixture"
    g = games[0]
    teams, scheduled = schedule[0]
    start = min(scheduled, listed)
    if (g.number != "0" or (g.home, g.away) != teams or abs(scheduled-listed) > 15*MIN
            or start.replace(tzinfo=UTC).astimezone(props.EAST).hour < 13):
        return "schedule_conflict"
    event.update(record, pitcher=pid, gid=g.game_id, start=start)
    return None


def price(event, lines):
    stop = event["start"] - 60*MIN
    eligible = []
    for line, ticks in sorted(lines.items()):
        pair = props.pair(ticks, stop-60*MIN, stop, 10, final=True)
        if pair["state"] == "ok":
            eligible.append((abs(pair["p_over"]-.5), line, pair))
    if not eligible:
        return "no_pair"
    _, line, first = min(eligible)
    gap = abs(first["labels"][0]-first["labels"][1]) / MIN
    event.update(line=line, first=first, gap=gap, market=first["p_over"],
                 repeat=props.pair(lines[line], stop, stop+15*MIN, 10, final=True))
    return None


def settle(e, retro, labels):
    logs, starters, pitchers = retro[4:]
    game, pid = e["gid"], e["pitcher"]
    g = logs[game]
    if not g.decisive or g.completed != g.day or g.outs < (51 if g.home_score > g.away_score else 54):
        return "nonstandard"
    lines = pitchers[game, pid]
    starter = starters[game][int(e["club"] == g.away)]
    if not starter or len(lines) > 1 or (lines and lines[0]["team"] != e["club"]):
        return "role_conflict"
    if pid != starter:
        return "role_conflict" if lines and lines[0]["start"] else "void"
    if len(lines) != 1 or not lines[0]["start"]:
        return "role_conflict"
    k = lines[0]["k"]
    reported = {v for _, v, _ in labels if v is not None}
    e.update(actual_bf=lines[0]["bf"], strikeouts=k, reported=sorted(reported))
    if not reported:
        return "missing_result"
    if reported != {k}:
        return "conflicting_result"
    if k == e["line"]:
        return "push"
    e["y"] = int(k > e["line"])
    if any(won is not None and won != (e["y"] == (side == "over")) for side, _, won in labels):
        return "conflicting_flags"
    return "graded"


def events(db):
    names, starts, ticks, schedules = load_quotes(db)
    retro = archives()
    rows, to_gid, to_game = [], defaultdict(set), defaultdict(set)
    for (game, key), spellings in sorted(names.items()):
        e = dict(game=game, key=key)
        rows.append(e)
        if len(spellings) != 1:
            e["status"] = "name_conflict"
            continue
        e["name"] = next(iter(spellings))
        e["status"] = identify(e, starts[game], schedules, retro)
        if not e["status"]:
            to_gid[game].add(e["gid"])
            to_game[e["gid"]].add(game)
    for e in rows:
        if e["status"]:
            continue
        if len(to_gid[e["game"]]) > 1 or len(to_game[e["gid"]]) > 1:
            e["status"] = "fixture_collision"
            continue
        e["status"] = price(e, ticks[e["game"], e["name"]])
    labels = defaultdict(list)
    for game, name, line, side, stat, won in db.sql("""
        SELECT DISTINCT game_id,player,line,side,result,won FROM k
        WHERE side IN ('over','under')
    """).fetchall():
        labels[game, name, line].append((side, stat, won))
    for e in rows:
        if not e["status"]:
            e["status"] = settle(e, retro, labels[e["game"], e["name"], e["line"]])
    return rows


def vector(e, width):
    return [1, e["ks"]/10-e["line"], e["length_change"]][:width]


def correction(e, beta):
    eta = history.logit(e["market"]) + sum(x*b for x, b in zip(vector(e, len(beta)), beta))
    return 1 / (1 + math.exp(-eta))


def fit(train, width):
    # Inverse prior variances for the offset regression.
    penalties = [16, 4, 4][:width]
    beta = [0.0] * width
    for _ in range(25):
        grad = [-a*b for a, b in zip(penalties, beta)]
        info = [[p if i == j else 0. for j in range(width)] for i, p in enumerate(penalties)]
        for e in train:
            p = correction(e, beta)
            values = vector(e, width)
            for i, x in enumerate(values):
                grad[i] += x * (e["y"]-p)
                for j, z in enumerate(values):
                    info[i][j] += x*z*p*(1-p)
        delta = history.solve(info, grad)
        beta = [b+d for b, d in zip(beta, delta)]
        if max(map(abs, delta)) < 1e-9:
            return beta
    raise ValueError("Correction failed to converge")


def selection(e, model):
    p = e[model]
    prices = e["first"]["prices"]
    edge = [prices[0]*p-1, prices[1]*(1-p)-1]
    if max(edge) < .01:
        return None
    side = int(edge[1] > edge[0])
    repeat = e["repeat"]
    survives = repeat["state"] == "ok" and repeat["prices"][side] >= prices[side]
    net = None
    if e["status"] == "graded":
        net = prices[side]*int(e["y"] == (side == 0))-1
    elif e["status"] in ("void", "push"):
        net = 0
    return dict(over=side == 0, edge=edge[side], survives=survives, net=net)


def economics(rows, model):
    chosen = [r for r in rows if r[model+"_order"]]
    def cash(orders):
        known = [r for r in orders if r[model+"_order"]["net"] is not None]
        values = [r[model+"_order"]["net"] for r in known]
        return dict(props.distribution(known, values), attempted=len(orders),
                    status=dict(Counter(r["status"] for r in orders)), net=math.fsum(values),
                    after_cost=math.fsum(values)-.01*len(known))
    return dict(initial=cash(chosen), repeated=sum(r["repeat"]["state"] == "ok" for r in chosen),
                delayed=cash([r for r in chosen if r[model+"_order"]["survives"]]))


def evaluate(rows):
    graded = [r for r in rows if r["status"] == "graded"]
    scores = {}
    for model in ("market", "history", "length"):
        ll = [baseball.logloss(r[model], r["y"]) for r in graded]
        bs = [(r[model] - r["y"])**2 for r in graded]
        scores[model] = dict(log_loss=fmean(ll), brier=fmean(bs), mean_p=fmean(r[model] for r in graded))
        if model != "history":
            scores[model]["ll_vs_history"] = props.distribution(graded, [
                loss-baseball.logloss(r["history"], r["y"]) for loss, r in zip(ll, graded)])
    bf = [r for r in rows if "actual_bf" in r]
    return dict(graded=props.sample(graded), pitchers=len({r["pitcher"] for r in graded}),
                rate=fmean(r["y"] for r in graded), scores=scores,
                bf_mse_recent_minus_ten=props.distribution(bf, [
                    (r["actual_bf"]-r["recent"])**2 - (r["actual_bf"]-r["mean_bf"])**2 for r in bf]),
                history=economics(rows, "history"), length=economics(rows, "length"))


def run():
    OUT.mkdir(exist_ok=True, parents=True)
    with duckdb.connect(config={"threads": 3}) as db:
        rows = events(db)
    eligible = [r for r in rows if "first" in r]
    train = [r for r in eligible if r["date"] < "2026-05" and r["status"] == "graded"]
    test = [r for r in eligible if r["date"] >= "2026-05"]
    betas = {"history": fit(train, 2), "length": fit(train, 3)}
    for r in test:
        for model, beta in betas.items():
            r[model] = correction(r, beta)
            r[model+"_order"] = selection(r, model)
    audit = OUT / "events.jsonl"
    with audit.open("w") as fh:
        for row in rows:
            print(json.dumps(row, sort_keys=True, default=str, allow_nan=False), file=fh)
    paths = [props.SCHEDULE, Path("research/protocol-v11.md"), audit,
             *[workload.ROOT / "raw" / name for name, years in baseball.FILES.items()
               if 2025 in years or 2026 in years]]
    report = dict(credit=baseball.CREDIT, attribution="SmartStake MLB Player Prop Odds and Results, "
                  "CC BY 4.0. Derived strikeout pair, forecast and grading summaries.",
                  source=f"{props.SOURCE}/tree/{props.REV}", quote_hashes=props.SHA,
                  directory=props.RETRO_SHA, pitching=deployment.SHA,
                  hashes={str(p): fetch.checksum(p) for p in paths},
                  candidates=len(rows), games=len({r["game"] for r in rows}),
                  status=dict(Counter(r["status"] for r in rows)), paired=props.sample(eligible),
                  train=props.sample(train), betas=betas, test=props.sample(test),
                  test_status=dict(Counter(r["status"] for r in test)),
                  repeat=dict(Counter(r["repeat"]["state"] for r in test)),
                  evaluation=evaluate(test), strict=evaluate([r for r in test if r["gap"] <= 2]),
                  months={m: evaluate([r for r in test if r["date"].startswith(m)])
                          for m in ("2026-05", "2026-06")})
    (OUT / "report.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False)+"\n")
    print(baseball.CREDIT)
    print(report["status"], report["train"], report["test"])
    print(report["evaluation"])


if __name__ == "__main__":
    run()
