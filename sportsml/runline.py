"""H11. Does moneyline and total information improve run-line probabilities?"""
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path

import duckdb

from . import history
from .baseball import CREDIT, logloss
from .contracts import american_to_decimal, grade, overround
from .fetch import checksum

ROOT = Path("data/runline")
MODELS = {"recal": 2, "sign": 3, "joint": 5}


def vector(row):
    sign = 1 if row["line"] < 0 else -1
    adjusted = row["total"] - 8.5 + row["p_over"] - .5
    return [1, history.logit(row["raw"]), sign, history.logit(row["ml"]), sign * adjusted]


def price(rows, cutoff):
    t = max((t for t in rows if t <= cutoff), default=None)
    if t is None or cutoff-t > 6*3600 or len(rows[t]) != 1:
        return None
    line, first, second = next(iter(rows[t]))
    if any(v is None or abs(v) < 100 for v in (first, second)):
        return None
    if not 0 <= overround([american_to_decimal(v) for v in (first, second)]) <= .15:
        return None
    return line, first, second, cutoff-t


def data():
    games, _, _ = history.load()
    markets = defaultdict(lambda: defaultdict(set))
    with duckdb.connect() as db:
        records = db.sql("""
            SELECT game_id, market, epoch(quote_time_utc), line, home_american, away_american,
                   over_american, under_american FROM 'data/raw/line_history.parquet'
            WHERE bookmaker='TeamRankings consensus'
            UNION ALL
            SELECT game_id, market, 0, line, home_american, away_american, over_american, under_american
            FROM 'data/raw/bookmaker_odds.parquet'
            WHERE bookmaker='DraftKings' AND price_type='close'
        """).fetchall()
    for gid, market, t, line, h, a, over, under in records:
        pair = (over, under) if market == "total" else (h, a)
        markets[gid, market][t].add((line, *pair))
    counts = defaultdict(Counter)
    eligible = []
    for game in games:
        year, gid = game["year"], game["source_id"]
        counts[year]["input"] += 1
        cutoff = 0 if year == 2026 else datetime.fromisoformat(game["start"]).timestamp()-3600
        parts = [price(markets[gid, k], cutoff) for k in ("moneyline", "spread", "total")]
        if not all(parts):
            counts[year]["incomplete"] += 1
            continue
        (empty, mh, ma, mage), (line, h, a, sage), (total, over, under, tage) = parts
        if empty is not None or line not in (-1.5, 1.5) or not total or total <= 0:
            counts[year]["bad_line"] += 1
            continue
        ml, raw, p_over = map(history.home_prob, [(mh, ma), (h, a), (over, under)])
        if (raw - ml) * line < 0:
            counts[year]["order_violation"] += 1
        counts[year]["kept"] += 1
        hs, aws = game["hs"], game["aws"]
        ages = (None,)*3 if year == 2026 else (mage, sage, tage)
        eligible.append(dict(year=year, date=game["date"], game=game["retro_id"], hs=hs, aws=aws,
                             y=int(hs + line > aws), ml=ml, line=line, home=h, away=a, raw=raw,
                             total=total, p_over=p_over, ml_age_s=ages[0], spread_age_s=ages[1],
                             total_age_s=ages[2]))
    return eligible, counts


def ticket(row, model):
    p = row[model]
    offers = [(p * american_to_decimal(row["home"]) - 1, "home", row["line"]),
              ((1-p) * american_to_decimal(row["away"]) - 1, "away", -row["line"])]
    edge, side, line = max(offers)
    if edge < .01:
        return None
    result = grade(market="run_line", pick=side, line=line, american=row[side],
                   score_final=[row["hs"], row["aws"]], stake=1)
    return dict(model=model, game=row["game"], date=row["date"], side=side,
                line=line, american=row[side], edge=edge, **result)


def summary(rows):
    stats = history.evaluate(rows, ["raw", *MODELS], "sign")
    stats["joint_minus_raw"] = history.paired(rows, [
        logloss(r["joint"], r["y"]) - logloss(r["raw"], r["y"]) for r in rows])
    return stats


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    rows, counts = data()
    predictions, annual = [], {}
    for year in (2021, 2022, 2023, 2026):
        train = [r for r in rows if r["year"] < min(year, 2024)]
        test = [dict(r) for r in rows if r["year"] == year]
        betas = {m: history.fit(train, k, feature_fn=vector) for m, k in MODELS.items()}
        for r in test:
            for name, coef in betas.items():
                r[name] = history.predict(vector(r), coef)
        annual[year] = dict(train=len(train), betas=betas,
                            **history.evaluate(test, ["raw", *MODELS], "sign", False))
        predictions.extend(test)
    close = [r for r in predictions if r["year"] == 2026]
    report = dict(credit=CREDIT, protocol=checksum(Path("research/protocol-v10.md")),
                  coverage=counts, annual=annual,
                  consensus=summary([r for r in predictions if r["year"] < 2026]),
                  close=summary(close), closing_proxy={})
    orders = []
    for model in ("sign", "joint"):
        selected = [t for row in close if (t := ticket(row, model))]
        orders.extend(selected)
        values = [r["net"] for r in selected]
        report["closing_proxy"][model] = dict(
            counts=history.counts(selected), grades=Counter(t["grade"] for t in selected),
            net=sum(values), net_after_cost=sum(values)-.01*len(values),
            roi=history.paired(selected, values) if values else None,
            monthly=Counter(r["date"][:7] for r in selected))
    for name, table in [("forecasts", predictions), ("decisions", orders)]:
        if table:
            with (ROOT / (name + ".json")).open("w") as f:
                json.dump(table, f, allow_nan=False)
    (ROOT / "report.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False)+"\n")
    for name in ("consensus", "close"):
        item = report[name]
        print(name, item["games"], item["metrics"]["joint"]["delta_log_loss"], item["joint_minus_raw"])
    print(report["closing_proxy"])


if __name__ == "__main__":
    main()
