import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from sportsml import capture, coverage, replay
from sportsml.replay import Tick, TARGET, REFERENCES

START = datetime(2026, 7, 2, 1)
AT = START - timedelta(hours=2)


def simulated():
    quotes = {}
    for name in (TARGET, *REFERENCES):
        for side, odds in zip(("home", "away"), [2.10, 1.8] if name == TARGET else [1.91, 1.91]):
            quotes[name, side] = [Tick(AT, odds, "open")]
    return quotes


class ReplayTest(unittest.TestCase):
    def test_conflict_and_late_reopening(self):
        streams = simulated()
        streams[TARGET, "home"] = replay.collapse([
            (AT, 1.95, False, False), (AT, 2., False, False),
            (AT + timedelta(seconds=1), None, True, False),
            (AT + timedelta(seconds=2), 2.1, False, False)])
        for t, expected in enumerate(["conflict", "deleted", "open"]):
            state = replay.board(streams, TARGET, AT + timedelta(seconds=t))
            self.assertEqual(state["state"], expected)

    def test_no_lookahead_or_retry(self):
        streams = simulated()
        original = replay.decide(streams, START)
        self.assertAlmostEqual(original["order"]["proxy_edge"], .05)
        streams[TARGET, "home"].extend([
            Tick(AT + timedelta(seconds=60), None, "suspended"),
            Tick(AT + timedelta(seconds=61), 2.05, "open")])
        result = replay.decide(streams, START)
        self.assertEqual(result["order"], original["order"])
        self.assertEqual(result["arrivals"]["60"]["state"], "suspended")
        self.assertEqual(result["arrivals"]["300"]["state"], "below_limit")

    def test_both_sides_and_three_independent_references_required(self):
        streams = simulated()
        self.assertEqual(replay.board(streams, TARGET, AT + timedelta(seconds=7201))["state"], "stale")
        for ref in REFERENCES[:2]:
            del streams[ref, "home"]
        self.assertIsNone(replay.decide(streams, START)["order"])
        streams[TARGET, "home"] = [Tick(AT, 3.0, "open")]
        self.assertEqual(replay.board(streams, TARGET, AT)["state"], "margin")

    def test_dates_and_ambiguous_games(self):
        ids = [(i, "oakland athletics", "new york mets", START, START, 10, 0) for i in range(2)]
        event = next(replay.universe(ids))
        self.assertEqual(event["day"], "2026-07-01")
        self.assertEqual(event["home"], "ATH")
        self.assertEqual(event["eligibility"], "duplicate_matchup")
        key = event["day"], event["home"], event["away"]
        self.assertEqual(replay.label(event, {key: [{}, {}]})["state"], "missing_or_doubleheader")

    def test_sparse_schedule_with_local_receipts(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "test.sqlite3"
            with patch.object(capture, "DB", path), patch.dict(os.environ, ODDS_API_KEY="testkey"):
                for minute in (0, 5, 50):
                    at = datetime.fromisoformat(f"2026-07-01T22:{minute:02d}:00+00:00")
                    books = []
                    for name in coverage.BOOKS:
                        h, a = (2.1, 1.8) if name == TARGET else (1.91, 1.91)
                        books.append(dict(key=name, last_update=at.isoformat(), markets=[
                            dict(key="h2h", outcomes=[dict(name="H", price=h), dict(name="A", price=a)])]))
                    event = dict(id="e", sport_key="baseball_mlb", home_team="H", away_team="A",
                                 commence_time="2026-07-01T23:10:00Z", bookmakers=books)
                    quota = dict(last=0, remaining=500, used=0)
                    calls = [(200, quota, b'[{"key":"baseball_mlb","active":true}]'),
                             (200, dict(last=1, remaining=499, used=1), json.dumps([event]).encode())]
                    with patch.object(capture, "now", return_value=at), patch.object(
                            capture, "fetch", side_effect=calls):
                        self.assertEqual(capture.capture("mlb", "tick")["state"], "ok")
            self.assertFalse(list(coverage.receipts("nba", path)))
            rows = list(coverage.receipts("mlb", path))
            result = coverage.report(rows)
            self.assertEqual(result["counts"]["survived"], 1)
            self.assertEqual(result["median_delay_seconds"], 300)
            rows[0][1][1] = None
            self.assertEqual(coverage.report(rows)["counts"]["missing_after_signal"], 1)

    def test_cluster_counts(self):
        self.assertEqual(replay.interval([("a", 1)] * 20)["days"], 1)
        sample = [(str(i), i % 2) for i in range(12)]
        self.assertEqual(replay.interval(sample), replay.interval(sample[::-1]))
