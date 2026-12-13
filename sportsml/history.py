"""Reproduce H02 and H03 from the local Parquet releases and Retrosheet benchmark."""

import csv
import json
import math
import random
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from statistics import fmean, median

import duckdb

from .baseball import CREDIT, logloss
from .contracts import american_to_decimal, devig, grade
from .fetch import checksum
from .teams import TEAMS

DATA = Path("data/history")
MODELS = {"recalibrated": 2, "plus_elo": 3, "plus_elo_drift": 4}
DRAWS = 2000


@lru_cache(maxsize=8192)
def iso_week(day):
    return date.fromisoformat(day).isocalendar()[:2]


def paired(rows, differences):
    """Game-weighted mean and percentile interval from whole ISO weeks."""
    groups = defaultdict(list)
    for r, d in zip(rows, differences, strict=True):
        groups[iso_week(r["date"])].append(d)
    chunks = [(sum(v), len(v)) for _, v in sorted(groups.items())]
    estimates = []
    rng = random.Random(241213)
    for _ in range(DRAWS):
        totals, counts = zip(*rng.choices(chunks, k=len(chunks)))
        estimates.append(sum(totals) / sum(counts))
    estimates.sort()
    return {"mean": fmean(differences), "week_ci95": [estimates[DRAWS // 40],
                                                       estimates[-DRAWS // 40 - 1]]}


def clock(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def join_reason(key, copies, matches, hs, aws, status):
    if None in key:
        return "unknown_team"
    if copies != 1 or len(matches) > 1:
        return "ambiguous"
    if not matches:
        return "unmatched"
    g = matches[0]
    if g["game_number"] != "0":
        return "doubleheader"
    if (int(g["home_score"]), int(g["away_score"])) != (hs, aws):
        return "score_missing_or_mismatch"
    if (not status.startswith("Final") or hs == aws or g["forfeit"]
            or g["completed"] != g["date"] or int(g["outs"]) < (51 if hs > aws else 54)):
        return "nonstandard"
    return None


def snapshot(series, cutoff):
    """Latest paired state at or before cutoff, rejecting conflicts and missing sides."""
    t = max((t for t in series if t <= cutoff), default=None)
    if t is None:
        return None, "missing"
    prices = series[t]
    if len(prices) != 1:
        return None, "conflict"
    pair = next(iter(prices))
    if any(x is None or abs(x) < 100 for x in pair):
        return None, "invalid"
    return (t, pair), None


def home_prob(pair):
    return devig([american_to_decimal(x) for x in pair])[0]


def load():
    retro = defaultdict(list)
    with open("data/baseball/forecasts.csv") as fh:
        for g in csv.DictReader(fh):
            retro[g["date"], g["home"], g["away"]].append(g)
    with duckdb.connect() as db:
        games = db.sql("""
            SELECT game_id, season::INT, date, home_team, away_team, home_score, away_score,
                   status, epoch(start_time_utc)
            FROM 'data/raw/games.parquet'
            WHERE season_type = 'regular' AND (season::INT BETWEEN 2018 AND 2023 OR season='2026')
            ORDER BY date, game_id
        """).fetchall()
        history = defaultdict(lambda: defaultdict(set))
        for gid, t, h, a in db.sql("""
            SELECT game_id, epoch(quote_time_utc), home_american, away_american
            FROM 'data/raw/line_history.parquet'
            WHERE bookmaker='TeamRankings consensus' AND market='moneyline' AND line IS NULL
        """).fetchall():
            history[gid][t].add((h, a))
        dk = defaultdict(lambda: defaultdict(set))
        for gid, kind, h, a in db.sql("""
            SELECT game_id, price_type, home_american, away_american
            FROM 'data/raw/bookmaker_odds.parquet'
            WHERE bookmaker='DraftKings' AND market='moneyline' AND line IS NULL
              AND price_type IN ('open','close')
        """).fetchall():
            dk[gid][kind].add((h, a))
    if len({g[0] for g in games}) != len(games):
        raise ValueError("Repeated source game IDs")
    keys = [(d, TEAMS.get(h), TEAMS.get(a)) for _, _, d, h, a, *_ in games]
    copies = Counter(keys)
    rows, exclusions = [], []
    coverage = defaultdict(Counter)
    for game, key in zip(games, keys):
        gid, year, day, home, away, hs, aws, status, start = game
        audit = coverage[year]
        audit["regular_rows"] += 1
        why = join_reason(key, copies[key], retro[key], hs, aws, status)
        base = dict(source_id=gid, year=year, date=day, home=home, away=away)
        fields = {}
        if not why:
            g = retro[key][0]
            fields = dict(retro_id=g["game_id"], hs=hs, aws=aws, y=int(hs > aws),
                          elo=float(g["p_home"]), start=clock(start))
            if year < 2026 and not history[gid]:
                why = "no_consensus_history"
            else:
                for k in (("open", "close") if year == 2026 else ("180", "60")):
                    if year == 2026:
                        obs, error = snapshot({0: dk[gid][k]} if dk[gid][k] else {}, 0)
                    else:
                        obs, error = snapshot(history[gid], start - int(k) * 60)
                    if error:
                        why = f"{error}_{k}"
                        break
                    t, pair = obs
                    if year < 2026:
                        fields[f"time_{k}"] = clock(t)
                        fields[f"age_minutes_{k}"] = (start - t) / 60 - int(k)
                    fields[f"home_{k}"], fields[f"away_{k}"] = pair
                    fields[f"p_{k}"] = home_prob(pair)
        if why:
            audit[why] += 1
            exclusions.append(dict(**base, reason=why))
        else:
            audit["eligible"] += 1
            rows.append(base | fields)
    return rows, exclusions, coverage


def logit(p):
    return math.log(p / (1 - p))


def features(r):
    market = logit(r["p_60"])
    return [1.0, market, logit(r["elo"]) - market, market - logit(r["p_180"])]


def predict(x, beta):
    return 1 / (1 + math.exp(-sum(a * b for a, b in zip(x, beta))))


def solve(matrix, vector):
    """Pivoted elimination for the two to four coefficient logistic fits."""
    n = len(vector)
    aug = [row + [v] for row, v in zip(matrix, vector)]
    for i in range(n):
        pivot = max(range(i, n), key=lambda j: abs(aug[j][i]))
        aug[pivot], aug[i] = aug[i], aug[pivot]
        if abs(aug[i][i]) < 1e-10:
            raise ValueError("Singular design matrix")
        aug[i] = [a / aug[i][i] for a in aug[i]]
        for j in range(n):
            if i != j:
                aug[j] = [b - aug[j][i] * a for a, b in zip(aug[i], aug[j])]
    return [row[-1] for row in aug]


def fit(training, width, feature_fn=features):
    data = [(feature_fn(r)[:width], r["y"]) for r in training]
    beta = [0.0] * width
    if width > 1:
        beta[1] = 1.0
    for _ in range(25):
        grad = [0.0] * width
        info = [[0.0] * width for _ in range(width)]
        for x, y in data:
            p = predict(x, beta)
            for i, xi in enumerate(x):
                grad[i] += xi * (y - p)
                for j, xj in enumerate(x):
                    info[i][j] += xi * xj * p * (1 - p)
        delta = solve(info, grad)
        beta = [b + d for b, d in zip(beta, delta)]
        if max(map(abs, delta)) < 1e-9:
            return beta
    raise ValueError("Logistic fit failed to converge")


def expanding(rows, year):
    train = [r for r in rows if 2018 <= r["year"] < year]
    test = [dict(r) for r in rows if r["year"] == year]
    betas = {name: fit(train, width) for name, width in MODELS.items()}
    for r in test:
        for name, b in betas.items():
            r[name] = predict(features(r), b)
    return test, {"train_games": len(train), "betas": betas}


def counts(rows):
    dates = {r["date"] for r in rows}
    weeks = {iso_week(d) for d in dates}
    return dict(games=len(rows), dates=len(dates), weeks=len(weeks))


def evaluate(rows, names, baseline, intervals=True):
    metrics = {}
    for name in names:
        loss = [logloss(r[name], r["y"]) for r in rows]
        brier = [(r[name] - r["y"]) ** 2 for r in rows]
        result = dict(log_loss=fmean(loss), brier=fmean(brier), mean_p=fmean(r[name] for r in rows))
        if intervals and name != baseline:
            result["delta_log_loss"] = paired(rows, [
                v - logloss(r[baseline], r["y"]) for v, r in zip(loss, rows)])
            result["delta_brier"] = paired(rows, [
                v - (r[baseline] - r["y"]) ** 2 for v, r in zip(brier, rows)])
        metrics[name] = result
    return counts(rows) | dict(home_rate=fmean(r["y"] for r in rows), metrics=metrics)


def h02(rows):
    out, annual = [], {}
    methods = ["p_60", "elo", *MODELS]
    for year in (2021, 2022, 2023):
        test, model = expanding(rows, year)
        annual[year] = model | evaluate(test, methods, "recalibrated", False)
        out.extend(test)
    summary = evaluate(out, methods, "recalibrated")
    summary["annual"] = annual
    summary["unchanged"] = sum(r["p_180"] == r["p_60"] for r in out)
    for k in ("180", "60"):
        ages = [r[f"age_minutes_{k}"] for r in out]
        summary[f"age_minutes_{k}"] = dict(median=median(ages), over_six_hours=sum(a > 360 for a in ages))
    return out, summary


def ticket(r):
    move = r["p_close"] - r["p_open"]
    fade = "away" if move > 0 else "home"
    follow = "home" if move > 0 else "away"
    net = {side: grade(market="moneyline", pick=side, score_final=[r["hs"], r["aws"]],
                       stake=1, american=r[side + "_close"])["net"] for side in ("home", "away")}
    triggered = abs(move) >= 0.03
    return r | dict(move=move, halfway=(r["p_close"] + r["p_open"]) / 2,
                    fade=fade if triggered else "", fade_net=net[fade] if triggered else None,
                    follow_net=net[follow] if triggered else None, home_net=net["home"])


def payoff(rows, name):
    values = [r[name] for r in rows]
    return dict(net=sum(values), wins=sum(v > 0 for v in values), roi=paired(rows, values))


def h03(rows):
    out = [ticket(r) for r in rows if r["year"] == 2026]
    subset = [r for r in out if r["fade"]]
    methods = ["p_open", "p_close", "halfway"]
    full = evaluate(out, methods, "p_close")
    full["home"] = payoff(out, "home_net")
    triggered = evaluate(subset, methods, "p_close")
    for side in ("fade", "follow", "home"):
        triggered[side] = payoff(subset, side + "_net")
    triggered["fade_minus_follow"] = paired(subset, [r["fade_net"] - r["follow_net"] for r in subset])
    triggered["fade_minus_home"] = paired(subset, [r["fade_net"] - r["home_net"] for r in subset])
    triggered["net_after_1pct_cost"] = triggered["fade"]["net"] - 0.01 * len(subset)
    return out, {"full": full, "triggered": triggered}


def save_csv(name, rows):
    with (DATA / name).open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    rows, exclusions, coverage = load()
    out2, summary2 = h02(rows)
    out3, summary3 = h03(rows)
    DATA.mkdir(exist_ok=True, parents=True)
    save_csv("h02.csv", out2)
    save_csv("h03.csv", out3)
    save_csv("excluded.csv", exclusions)
    inputs = ["data/raw/" + name + ".parquet" for name in ("games", "bookmaker_odds", "line_history")]
    inputs += ["data/baseball/forecasts.csv", "research/protocol-v1.md"]
    report = dict(credit=CREDIT, source="archangel0x01/mlb-sportsbook-odds-and-results v4",
                  sha256={p: checksum(Path(p)) for p in inputs},
                  coverage=coverage, h02=summary2, h03=summary3)
    (DATA / "summary.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(CREDIT)
    print("H02 paired log loss difference", summary2["metrics"]["plus_elo_drift"]["delta_log_loss"])
    print("H03 simulated close fade", summary3["triggered"]["fade"])
    print("Full report and audit CSVs in", DATA)


if __name__ == "__main__":
    main()
