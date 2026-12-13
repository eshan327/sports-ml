"""H10. Test separated windows of Pinnacle moneyline movement in 2016 and 2026."""

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
import csv
from datetime import UTC, datetime, timedelta
from itertools import groupby
import json
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

import duckdb

from .contracts import american_to_decimal, grade
from .fetch import PIN, RAW, acquire, checksum, curl, inputs
from .replay import EAST, LABELS, board, collapse, encode, interval, label, read_archive, universe
from .teams import TEAMS

OUT = Path("data/reversal")
RDA = OUT / "MLB2016.rda"
REVISION = "ae883e4cdc5eac7418b2b3c86d383205b1cdbe2c"
URL = f"https://raw.githubusercontent.com/marcoblume/pinnacle.data/{REVISION}/data/MLB2016.rda"
SHA = "eb711be4464e599e56d98f834b9720417ac566391bbf1a1b664b8ca68aad84c9"
BOOK = "pinnacle"
LEADS = (120, 60, 45, 5)


def extract(offline):
    with TemporaryDirectory(dir=OUT) as folder:
        if not RDA.exists() and not offline:
            temp = Path(folder) / RDA.name
            curl(URL, temp)
            if checksum(temp) != SHA:
                raise ValueError("Unexpected 2016 dataset digest")
            temp.replace(RDA)
        if checksum(RDA) != SHA:
            raise ValueError("Pinnacle archive changed")
        quotes = Path(folder) / "quotes.csv"
        subprocess.run(["Rscript", "--vanilla", "sportsml/pinnacle.R", RDA, quotes], check=True)
        quotes.replace(OUT / "quotes.csv")


def utc(epoch):
    # H01 and the Parquet files both use timezone-naive UTC.
    return datetime.fromtimestamp(float(epoch), UTC).replace(tzinfo=None)


def historical(audit):
    teams = {**TEAMS, "Los Angeles Angels of Anaheim": "ANA"}
    last_leads = []
    with (OUT / "quotes.csv").open() as f:
        for gid, ticks in groupby(csv.DictReader(f), key=lambda r: r["id"]):
            rows = list(ticks)
            audit["rows"] += len(rows)
            audit["games"] += 1
            g = rows[0]
            start = utc(g["start"])
            day = start.replace(tzinfo=UTC).astimezone(EAST).date().isoformat()
            home, away = teams.get(g["home"]), teams.get(g["away"])
            if not "2016-04-03" <= day <= "2016-10-02":
                audit["outside_regular_season"] += 1
                continue
            if g["game_number"] != "0":
                audit["doubleheader"] += 1
                continue
            if not home or not away or gid != home + day.replace("-", "") + "0":
                audit["identity"] += 1
                continue
            # Only the last timestamp in each interval can reach a decision.
            # Keep every tie, including invalid prices, and audit all rows.
            cutoffs = [start - timedelta(minutes=lead) for lead in LEADS]
            latest = [[] for _ in cutoffs]
            last = None
            for r in rows:
                stamp = utc(r["stamp"])
                if stamp >= start:
                    audit["rows_at_or_after_start"] += 1
                    continue
                if last is None or stamp > last:
                    last = stamp
                slot = bisect_left(cutoffs, stamp)
                if slot == len(cutoffs):
                    continue
                bucket = latest[slot]
                if bucket and stamp > bucket[0][0]:
                    bucket.clear()
                if not bucket or stamp == bucket[0][0]:
                    bucket.append((stamp, r))
            if last is not None:
                last_leads.append((start-last).total_seconds() / 60)
            states = defaultdict(list)
            for bucket in latest:
                for stamp, r in bucket:
                    for side in ("home", "away"):
                        price = float(r[side + "_us"] or 0)
                        decimal = american_to_decimal(price) if abs(price) >= 100 else None
                        states[BOOK, side].append((stamp, decimal, False, False))
            event = dict(id=gid, start=start, day=day, home=home, away=away)
            yield event, {key: collapse(records) for key, records in states.items()}


    # Added after seeing zero early-window coverage. No timestamp adjustment.
    audit["games_with_prestart_rows"] = len(last_leads)
    audit["median_last_lead_minutes"] = median(last_leads) if last_leads else None
    audit["last_lead_410_to_430"] = sum(410 <= lead <= 430 for lead in last_leads)
    audit["last_lead_at_most_150"] = sum(lead <= 150 for lead in last_leads)


def modern(offline, audit):
    pinned = inputs()
    files = [name for name in pinned if name.endswith(".parquet")]
    for name in files:
        acquire((name, pinned[name]), offline)
    ids, _, details = read_archive(books=())
    audit.update(raw_ids=details["raw_ids"], raw_rows=details["raw_rows"])
    # Preserve every tie at each latest timestamp. Only these states can be
    # visible at the four cutoffs. Missing windows carry the prior state.
    # Materialize once so the max/tie join does not scan Parquet twice.
    with duckdb.connect(config={"threads": 3}) as db:
        db.read_parquet([str(RAW / name) for name in files]).create_view("prices")
        rows = db.sql("""
            WITH cut AS MATERIALIZED (
                SELECT game_id, side, ts, odds, is_deleted, is_suspended,
                       CASE WHEN ts <= start_time - INTERVAL 120 MINUTE THEN 120
                            WHEN ts <= start_time - INTERVAL 60 MINUTE THEN 60
                            WHEN ts <= start_time - INTERVAL 45 MINUTE THEN 45
                            ELSE 5 END AS slot
                FROM prices WHERE book='pinnacle' AND market='moneyline'
                AND line IS NULL AND NOT is_alt AND side IN ('home', 'away')
                AND ts <= start_time - INTERVAL 5 MINUTE
            )
            SELECT * EXCLUDE(slot) FROM cut
            QUALIFY ts=max(ts) OVER (PARTITION BY game_id, side, slot)
        """).fetchall()
    states = defaultdict(lambda: defaultdict(list))
    for gid, side, *tick in rows:
        states[gid][BOOK, side].append(tuple(tick))
    for event in universe(ids):
        audit[event["eligibility"]] += 1
        if event["eligibility"] == "kept":
            yield event, {k: collapse(v) for k, v in states[event["id"]].items()}


def intent(first, second):
    if first["state"] != "open" or second["state"] != "open":
        return "unavailable"
    move = second["home"] - first["home"]
    if abs(move) + 1e-12 < .01:
        return "small"
    return "away" if move > 0 else "home"


def observe(event, streams):
    marks = [board(streams, BOOK, event["start"] - timedelta(minutes=lead), max_age=5400)
             for lead in LEADS]
    first, signal, arrival, last = marks
    side = intent(first, signal)
    row = dict(**event, marks=marks, intention=side, status=side)
    if side in ("small", "unavailable"):
        return row
    if arrival["state"] != "open":
        return dict(row, status="arrival_" + arrival["state"])
    if min(arrival["ts"]) <= event["start"] - timedelta(minutes=60):
        return dict(row, status="no_refresh")
    row["status"] = "entered"
    row["pick"] = side
    i = int(side == "away")
    row["fade"] = arrival["prices"][i]
    row["follow"] = arrival["prices"][1-i]
    if last["state"] == "open":
        sign = -1 if i else 1
        row["separated"] = sign * (last["home"] - arrival["home"])
        row["shared"] = sign * (last["home"] - signal["home"])
        p = 1 - last["home"] if i else last["home"]
        row["mark_value"] = p * row["fade"] - 1
    return row


def settle(row, results):
    if row["status"] != "entered":
        return
    result = label(row, results)
    if (result["state"] == "matched" and row["day"].startswith("2016")
            and result["game_id"] != row["id"]):
        result = {"state": "id_conflict"}
    row["label"] = result
    if result["state"] != "matched":
        return
    opposite = "away" if row["pick"] == "home" else "home"
    for policy, side in [("fade", row["pick"]), ("follow", opposite)]:
        row[policy + "_net"] = grade(market="moneyline", pick=side, stake=1,
                                     decimal=row[policy], score_final=result["scores"])["net"]
    row["difference"] = row["fade_net"] - row["follow_net"]


def summary(rows):
    entered = [r for r in rows if r["status"] == "entered"]
    marked = [r for r in entered if "separated" in r]
    graded = [r for r in entered if "fade_net" in r]

    def stats(records, key, cost=0):
        return interval([(r["day"], r[key] - cost) for r in records])

    diagnostics = {}
    for key in ("separated", "shared"):
        estimates = stats(marked, key)
        if marked:
            estimates["reversal_fraction"] = sum(r[key] > 0 for r in marked) / len(marked)
            estimates["unchanged_fraction"] = sum(r[key] == 0 for r in marked) / len(marked)
        diagnostics[key] = estimates
    policies = {}
    for key in ("fade_net", "follow_net"):
        policies[key] = dict(total=sum(r[key] for r in graded), roi=stats(graded, key),
                             after_cost=stats(graded, key, .01))
    return dict(games=len(rows), intentions=dict(Counter(r["intention"] for r in rows)),
                status=dict(Counter(r["status"] for r in rows)), entered=len(entered),
                labels=dict(Counter(r["label"]["state"] for r in entered)),
                diagnostics=diagnostics, mark_value=stats(marked, "mark_value"),
                policies=policies, paired_difference=stats(graded, "difference"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    extract(args.offline)
    results = defaultdict(list)
    with LABELS.open() as f:
        for row in csv.DictReader(f):
            results[row["date"], row["home"], row["away"]].append(row)
    early, late = Counter(), Counter()
    periods = defaultdict(list)
    ledger = OUT / "games.jsonl"
    with ledger.open("w") as f:
        for source in (historical(early), modern(args.offline, late)):
            for event, streams in source:
                row = observe(event, streams)
                settle(row, results)
                period = ("2016_early" if row["day"] < "2016-07-01" else
                          "2016_late" if row["day"] < "2017" else "2026")
                periods[period].append(row)
                print(json.dumps(row, default=encode, sort_keys=True, allow_nan=False), file=f)
    report = dict(archive=URL, audit={"2016": early, "2026": late},
                  periods={key: summary(rows) for key, rows in periods.items()},
                  sha256={str(p): checksum(p) for p in [
                      Path("research/protocol-v9.md"), Path("sportsml/pinnacle.R"),
                      PIN, LABELS, RDA, ledger]})
    raw = json.dumps(report, sort_keys=True, indent=2, allow_nan=False)
    (OUT / "report.json").write_text(raw + "\n")
    print(raw)


if __name__ == "__main__":
    main()
