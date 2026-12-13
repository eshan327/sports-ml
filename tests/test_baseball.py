import csv
import io
import tempfile
import unittest
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from sportsml import baseball as bb


def game(day, **kwargs):
    d = date(2026, 6, day)
    return replace(bb.Game(d, "ATL", "SFN", "0", 4, 2, d, 51, ""), **kwargs)


def row():
    return ["20260616", "0", "Tue", "SFN", "NL", "73", "ATL", "NL", "72",
            "7", "2", "54", "D", "20260617,ATL03,3,2,9", "", ""] + [""] * 145


class BenchmarkTests(unittest.TestCase):
    def test_fields_and_schema(self):
        parsed = bb.parse(row(), 2026)
        self.assertEqual(parsed.game_id, "ATL202606160")
        self.assertEqual(parsed.completed, date(2026, 6, 17))
        self.assertEqual((parsed.home_score, parsed.away_score), (2, 7))
        with self.assertRaises(ValueError):
            bb.parse(row()[:-1], 2026)
        invalid = row()
        invalid[13] = "20260615,ATL03,3,2,9"
        with self.assertRaises(ValueError):
            bb.parse(invalid, 2026)

    def test_completion_delays_update(self):
        games = [game(1, completed=date(2026, 6, 4)), game(2, home_score=2),
                 game(5, home_score=2), game(6)]
        predictions = [p for _, p in bb.forecasts(reversed(games))]
        self.assertEqual(predictions[:3], [bb.HOME_PRIOR] * 3)
        self.assertGreater(predictions[3], bb.HOME_PRIOR)
        games[0] = replace(games[0], away_score=8)
        changed = [p for _, p in bb.forecasts(games)]
        self.assertEqual(changed[:3], predictions[:3])
        self.assertLess(changed[3], bb.HOME_PRIOR)

    def test_doubleheader_and_duplicate(self):
        games = [game(1, number="1"), game(1, number="2"), game(2), game(3)]
        run = list(bb.forecasts(games))
        self.assertEqual([p for _, p in run[:3]], [bb.HOME_PRIOR] * 3)
        self.assertGreater(run[3][1], bb.HOME_PRIOR)
        with self.assertRaises(ValueError):
            list(bb.forecasts([games[0], games[0]]))

    def test_carry_and_team_aliases(self):
        first = game(1, home="OAK")
        later = first.day + timedelta(days=365)
        other = replace(first, day=later, completed=later, home="ATH")
        p_same = list(bb.forecasts([first, game(3, home="OAK")]))[1][1]
        p_next = list(bb.forecasts([first, other]))[1][1]
        self.assertLess(bb.HOME_PRIOR, p_next)
        self.assertLess(p_next, p_same)

    def test_exclusions_and_metrics(self):
        seq = [game(1, forfeit="V"), game(2, home_score=2), game(6)]
        run = list(bb.forecasts(seq))
        self.assertEqual(run[-1][1], bb.HOME_PRIOR)
        summary = bb.scores(run)
        self.assertEqual(summary["games"], 1)
        self.assertEqual(summary["excluded"], 2)
        self.assertEqual(summary["paired_delta"], 0)
        self.assertIsNone(summary["week_cluster_se"])

    def test_cold_cache_offline_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(bb, "FILES", {"test.zip": [2026]}):
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                bb.build(root, offline=True)
            buf = io.StringIO()
            csv.writer(buf).writerow(row())
            with ZipFile(root / "raw/test.zip", "w") as archive:
                archive.writestr("gl2026.txt", buf.getvalue())
            first = bb.build(root, offline=True)
            self.assertEqual(first, bb.build(root, offline=True))
            with (root / "forecasts.csv").open() as fh:
                result = list(csv.DictReader(fh))
            self.assertEqual(result[0]["date"], "2026-06-16")
            self.assertEqual(result[0]["home"], "ATL")
            self.assertEqual(result[0]["completed"], "2026-06-17")
