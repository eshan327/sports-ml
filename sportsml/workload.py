"""H05. Separate a late-inning workload mechanism from any price advantage."""
from collections import Counter
import csv
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from . import baseball, history
from .contracts import american_to_decimal, grade
from .fetch import checksum

ROOT = Path("data/baseball")
OUT = Path("data/workload")
EAST = ZoneInfo("America/New_York")


def linescore(s):
    tokens = re.findall(r"\(\d+\)|[0-9x]", s)
    if "".join(tokens) != s:
        raise ValueError("Unknown line score format")
    return [None if t == "x" else int(t.strip("()")) for t in tokens]


def logs(years=None):
    for filename, seasons in baseball.FILES.items():
        with ZipFile(ROOT / "raw" / filename) as z:
            for year in seasons:
                if years is not None and year not in years:
                    continue
                with z.open(f"gl{year}.txt") as fp:
                    for row in csv.reader(io.TextIOWrapper(fp, encoding="latin-1")):
                        g = baseball.parse(row, year)
                        yield g, (int(row[66])-1, int(row[38])-1), (row[20], row[19])


def prior(games):
    """Known calendar-day workloads. No inference about pitcher identities."""
    work = Counter()
    unknown = set()
    for g, counts, _ in games:
        for team, count in zip([g.home, g.away], counts):
            if g.completed != g.day or g.forfeit or count < 0:
                unknown.update([(team, g.day), (team, g.completed)])
            else:
                work[team, g.day] += count
    result = {}
    for g, *_ in games:
        keys = [(team, g.day - timedelta(days=lag))
                for team in (g.home, g.away) for lag in (1, 2)]
        if not unknown.intersection(keys):
            result[g.game_id] = (sum(work[k] for k in keys[:2]), sum(work[k] for k in keys[2:]))
    return result


def mechanism(games, load):
    rows = []
    for g, _, scores in games:
        if (g.day.year < 2016 or g.number != "0" or not g.decisive or g.completed != g.day
                or g.outs < (51 if g.home_score > g.away_score else 54) or g.game_id not in load):
            continue
        home, away = load[g.game_id]
        if abs(home - away) < 3:
            continue
        h, a = map(linescore, scores)
        if any(len(v) < 8 or None in v[:8] for v in [h, a]):
            continue
        # A heavier away bullpen concedes the home team's runs.
        sign = 1 if away > home else -1
        early = sign * (sum(h[:3]) - sum(a[:3]))
        late = sign * (sum(h[5:8]) - sum(a[5:8]))
        rows.append(dict(date=str(g.day), game=g.game_id, home_load=home, away_load=away,
                         early=early, late=late, difference=late-early))
    summary = {}
    for start, end in [(2016, 2026), (2016, 2023), (2024, 2026)]:
        sample = [r for r in rows if start <= int(r["date"][:4]) <= end]
        summary[f"{start}-{end}"] = dict(history.counts(sample),
            **{k: history.paired(sample, [r[k] for r in sample])
               for k in ["early", "late", "difference"]})
    return rows, summary


def prices(load):
    rows, _, _ = history.load()
    for r in rows:
        local = datetime.fromisoformat(r["start"]).astimezone(EAST)
        if str(local.date()) != r["date"] or local.hour < 13 or r["retro_id"] not in load:
            continue
        home, away = load[r["retro_id"]]
        key = "close" if r["year"] == 2026 else "60"
        yield dict(date=r["date"], year=r["year"], game=r["retro_id"], y=r["y"],
                   p=r["p_" + key], workload=away-home, home=r["home_" + key],
                   away=r["away_" + key], hs=r["hs"], aws=r["aws"])


def vector(r):
    return [1, history.logit(r["p"]), r["workload"]]


def test_period(rows, year):
    training = [r for r in rows if 2018 <= r["year"] < min(year, 2024)]
    model = {k: history.fit(training, size, feature_fn=vector)
             for k, size in [("recal", 2), ("augmented", 3)]}
    output = []
    for row in rows:
        if row["year"] == year:
            pred = {k: history.predict(vector(row), beta) for k, beta in model.items()}
            output.append(row | pred)
    return output, dict(n_train=len(training), **model)


def economics(rows, key):
    chosen, values = [], []
    for row in rows:
        for side, p in [("home", row[key]), ("away", 1 - row[key])]:
            if p * american_to_decimal(row[side]) - 1 >= .01:
                ticket = grade(market="moneyline", pick=side, score_final=[row["hs"], row["aws"]],
                               american=row[side], stake=1)
                chosen.append(row)
                values.append(ticket["net"])
                break
    return dict(history.counts(chosen), net=sum(values),
                roi=history.paired(chosen, values) if chosen else None)


def comparison(rows):
    result = history.evaluate(rows, ["p", "recal", "augmented"], "recal")
    result["augmented_minus_raw"] = history.paired(rows, [
        baseball.logloss(r["augmented"], r["y"]) - baseball.logloss(r["p"], r["y"])
        for r in rows])
    return result


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    games = list(logs())
    load = prior(games)
    contrasts, performance = mechanism(games, load)
    rows = list(prices(load))
    fits, predictions = {}, []
    for year in [2021, 2022, 2023, 2026]:
        evaluation, fits[year] = test_period(rows, year)
        predictions.extend(evaluation)
    early = [r for r in predictions if r["year"] != 2026]
    late = [r for r in predictions if r["year"] == 2026]
    for name, table in [("contrasts", contrasts), ("predictions", predictions)]:
        with (OUT / f"{name}.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(table[0]))
            writer.writeheader()
            writer.writerows(table)
    result = dict(credit=baseball.CREDIT, protocol=checksum(Path("research/protocol-v3.md")),
                  mechanism=performance, fits=fits, consensus=comparison(early),
                  close=comparison(late), closing_proxy={key: economics(late, key)
                                                       for key in ("recal", "augmented")})
    (OUT / "report.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(performance, indent=2))
    print("2021-23 vs raw", result["consensus"]["augmented_minus_raw"])
    print("2026 vs raw", result["close"]["augmented_minus_raw"])
    print("2026 close diagnostic", result["closing_proxy"])


if __name__ == "__main__":
    main()
