"""Rebuild the historical day-level MLB benchmark from Retrosheet game logs."""

import argparse
import csv
import hashlib
import io
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from heapq import heappop, heappush
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import ZipFile

CREDIT = ('The information used here was obtained free of charge from and is copyrighted '
          'by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".')
SOURCE = "https://www.retrosheet.org/gamelogs/"
# The index labels gl2020_25.zip through 2026, but the archive ends at 2025.
FILES = {"gl2010_19.zip": range(2010, 2020),
         "gl2020_25.zip": range(2020, 2026),
         "gl2026.zip": range(2026, 2027)}
HOME_PRIOR = 0.535
K = 5.5
CARRY = 0.55
LAG = timedelta(days=2)
FIELDS = ("date", "home", "away", "game_number", "home_score", "away_score",
          "p_home", "p_baseline", "completed", "outs", "forfeit", "game_id")


@dataclass(frozen=True)
class Game:
    day: date
    home: str
    away: str
    number: str
    home_score: int
    away_score: int
    completed: date
    outs: int
    forfeit: str

    @property
    def game_id(self):
        return f"{self.home}{self.day.isoformat().replace('-', '')}{self.number}"

    @property
    def decisive(self):
        return not self.forfeit and self.home_score != self.away_score


def parse(row, year):
    if len(row) != 161:
        raise ValueError(f"Retrosheet format changed: {len(row)} fields")
    day = date.fromisoformat(row[0])
    completed = date.fromisoformat(row[13].split(",")[0]) if row[13] else day
    game = Game(day, row[6], row[3], row[1], int(row[10]), int(row[9]),
                completed, int(row[11]), row[14])
    if (day.year != year or completed < day or completed.year != year
            or game.home == game.away or len(game.home) != 3 or len(game.away) != 3
            or game.number not in ("0", "1", "2", "3", "A", "B")
            or min(game.home_score, game.away_score, game.outs) < 0):
        raise ValueError(f"Invalid game: {game}")
    return game


def write_atomic(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(data)
    Path(temp.name).replace(path)


def load(raw, offline):
    raw.mkdir(parents=True, exist_ok=True)
    games, sources = [], {}
    for name, years in FILES.items():
        path = raw / name
        url = SOURCE + name
        if not path.exists():
            if offline:
                raise FileNotFoundError(path)
            with urlopen(url, timeout=60) as response:
                data = response.read(16_000_001)
            if len(data) > 16_000_000:
                raise ValueError(f"Oversize archive: {url}")
        else:
            data = path.read_bytes()
        with ZipFile(io.BytesIO(data)) as z:
            members = {}
            for year in years:
                member = f"gl{year}.txt"
                if z.getinfo(member).file_size > 8_000_000:
                    raise ValueError(f"Oversize member: {member}")
                rows = csv.reader(io.StringIO(z.read(member).decode("latin-1")))
                season = [parse(row, year) for row in rows]
                if not season:
                    raise ValueError(f"Empty log: {member}")
                members[member] = len(season)
                games.extend(season)
        if not path.exists():
            write_atomic(path, data)
        sources[url] = dict(sha256=hashlib.sha256(data).hexdigest(), rows=members)
    return games, sources


def franchise(team):
    return {"FLO": "MIA", "OAK": "ATH"}.get(team, team)


def forecasts(games):
    """Use only results completed by the end of day D-2 for forecasts on D."""
    ratings = defaultdict(float)
    pending = []
    seen = set()
    season = None
    for game in sorted(games, key=lambda g: (g.day, g.game_id)):
        if game.game_id in seen:
            raise ValueError(f"Duplicate game: {game.game_id}")
        seen.add(game.game_id)
        while pending and pending[0][0] <= game.day:
            _, _, home, away, delta = heappop(pending)
            ratings[home] += delta
            ratings[away] -= delta
        if season is not None and season != game.day.year:
            if pending:
                raise ValueError("Overlapping seasons")
            for team in ratings:
                ratings[team] *= CARRY ** (game.day.year - season)
        season = game.day.year
        home, away = franchise(game.home), franchise(game.away)
        odds_ratio = 10 ** ((ratings[home] - ratings[away]) / 400)
        p = HOME_PRIOR * odds_ratio / (1 - HOME_PRIOR + HOME_PRIOR * odds_ratio)
        yield game, p
        if game.decisive:
            delta = K * (int(game.home_score > game.away_score) - p)
            heappush(pending, (game.completed + LAG, game.game_id, home, away, delta))


def logloss(p, y):
    return -math.log(p if y else 1 - p)


def scores(records):
    values = [(g.day, p, int(g.home_score > g.away_score))
              for g, p in records if g.decisive]
    n = len(values)
    if not n:
        raise ValueError("No decisive games")
    weeks = defaultdict(list)
    for day, p, y in values:
        weeks[day.isocalendar()[:2]].append(logloss(p, y) - logloss(HOME_PRIOR, y))
    gap = sum(map(sum, weeks.values())) / n
    m = len(weeks)
    # Paired difference of means with the ISO week as the cluster.
    se = (math.sqrt(m / (m - 1) * sum((sum(w) - len(w) * gap) ** 2
                                      for w in weeks.values())) / n if m > 1 else None)
    return dict(games=n, excluded=len(records) - n, weeks=m,
                home_rate=sum(y for _, _, y in values) / n,
                mean_p=sum(p for _, p, _ in values) / n,
                brier=sum((p - y) ** 2 for _, p, y in values) / n,
                baseline_brier=sum((HOME_PRIOR - y) ** 2 for _, _, y in values) / n,
                log_loss=sum(logloss(p, y) for _, p, y in values) / n,
                baseline_log_loss=sum(logloss(HOME_PRIOR, y) for _, _, y in values) / n,
                paired_delta=gap, week_cluster_se=se)


def build(root, offline=False):
    games, sources = load(root / "raw", offline)
    seasons = defaultdict(list)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(FIELDS)
    for g, p in forecasts(games):
        seasons[g.day.year].append((g, p))
        writer.writerow([g.day, g.home, g.away, g.number, g.home_score, g.away_score,
                         p, HOME_PRIOR, g.completed, g.outs, g.forfeit, g.game_id])
    table = buf.getvalue().encode()
    test = [pair for year, rows in seasons.items() if year >= 2016 for pair in rows]
    report = dict(credit=CREDIT, sources=sources, forecasts_sha256=hashlib.sha256(table).hexdigest(),
                  model=dict(home_prior=HOME_PRIOR, elo_k=K, carry=CARRY, lag_days=LAG.days),
                  seasons={year: scores(rows) for year, rows in seasons.items()},
                  since_2016=scores(test))
    write_atomic(root / "forecasts.csv", table)
    write_atomic(root / "benchmark.json", (json.dumps(report, indent=2) + "\n").encode())
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/baseball"))
    parser.add_argument("--offline", action="store_true", help="Require cached archives")
    args = parser.parse_args()
    print(CREDIT)
    report = build(args.root, args.offline)
    print("Historical scores from 2016 onward")
    print(json.dumps(report["since_2016"], indent=2))
    print(f"See {args.root}/benchmark.json and {args.root}/forecasts.csv")


if __name__ == "__main__":
    main()
