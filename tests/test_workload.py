from datetime import date
import unittest

from sportsml.baseball import Game
from sportsml.workload import prior, linescore, economics


def log(day, number="0", count=3, end=None):
    g = Game(date(2026, 5, day), "NYA", "BOS", number, 1, 2,
             date(2026, 5, end or day), 54, "")
    return g, (count, 1), ()


class WorkloadTests(unittest.TestCase):
    def test_doubleheader_and_temporal_gate(self):
        games = [log(1, "1"), log(1, "2"), log(2), log(3), log(4, count=100)]
        work = prior(games)
        self.assertEqual(work["NYA202605012"], (0, 0))
        self.assertEqual(work["NYA202605020"], (6, 2))
        self.assertEqual(work["NYA202605030"], (9, 3))
        self.assertEqual(work["NYA202605040"], (6, 2))

    def test_delayed_completion(self):
        work = prior([log(1, end=7), log(3), log(5), log(8)])
        self.assertNotIn("NYA202605030", work)
        self.assertIn("NYA202605050", work)
        self.assertNotIn("NYA202605080", work)

    def test_missing_half_and_double_digit(self):
        self.assertEqual(linescore("010000(10)0x"), [0, 1, 0, 0, 0, 0, 10, 0, None])
        with self.assertRaises(ValueError):
            linescore("000?")

    def test_no_positions_has_no_roi(self):
        self.assertIsNone(economics([dict(p=.5, home=-110, away=-110)], "p")["roi"])
