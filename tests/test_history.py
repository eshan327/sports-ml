import itertools
import unittest

from sportsml import history as h


class HistoricalTests(unittest.TestCase):
    def test_latest_at_cutoff_never_revives_older_price(self):
        series = {10: {(-125, 110)}, 20: {(-115, 105), (-120, 105)}, 30: {(110, -125)}}
        self.assertEqual(h.snapshot(series, 9), (None, "missing"))
        self.assertEqual(h.snapshot(series, 10), ((10, (-125, 110)), None))
        self.assertEqual(h.snapshot(series, 20), (None, "conflict"))
        self.assertEqual(h.snapshot(series, 30), ((30, (110, -125)), None))
        series[30] = {(110, None)}
        self.assertEqual(h.snapshot(series, 30), (None, "invalid"))

    def test_join_requires_single_standard_result_and_exact_scores(self):
        g = dict(game_number="0", home_score="2", away_score="4", forfeit="",
                 outs="54", date="2026-07-01", completed="2026-07-01")
        key = (g["date"], "LAN", "ANA")
        self.assertIsNone(h.join_reason(key, 1, [g], 2, 4, "Final"))
        self.assertEqual(h.join_reason(key, 2, [g], 2, 4, "Final"), "ambiguous")
        self.assertEqual(h.join_reason(key, 1, [g, g], 2, 4, "Final"), "ambiguous")
        self.assertEqual(h.join_reason(key, 1, [g], 4, 2, "Final"), "score_missing_or_mismatch")
        for change in (dict(outs="51"), dict(completed="2026-07-02"), dict(forfeit="H")):
            self.assertEqual(h.join_reason(key, 1, [g | change], 2, 4, "Final"), "nonstandard")

    def test_fade_moves_both_directions_at_raw_payout(self):
        r = dict(p_open=0.50, p_close=0.53, home_close=-135, away_close=112, hs=4, aws=5)
        self.assertAlmostEqual(h.ticket(r)["fade_net"], 1.12)
        self.assertEqual(h.ticket(r)["follow_net"], -1)
        opposite = h.ticket(r | dict(p_close=0.46))
        self.assertEqual(opposite["fade"], "home")
        self.assertEqual(opposite["fade_net"], -1)
        self.assertIsNone(h.ticket(r | dict(p_close=0.529))["fade_net"])

    def test_annual_expansion_ignores_evaluation_and_future_labels(self):
        rows = []
        for p, elo, earlier in itertools.product([0.40, 0.60], [0.46, 0.54], [0.45, 0.55]):
            # Each cell has identical home-win frequency. The fitted intercept
            # should recover it even with three varying logit regressors.
            for y in [0, 1, 1]:
                rows.append(dict(year=2020, y=y, p_60=p, elo=elo, p_180=earlier))
        target = rows[0] | dict(year=2021)
        test, meta = h.expanding(rows + [target, target | dict(year=2022)], 2021)
        changed, meta2 = h.expanding(rows + [target | dict(y=1)], 2021)
        self.assertEqual(meta, meta2)
        self.assertEqual(meta["train_games"], 24)
        for name in h.MODELS:
            self.assertAlmostEqual(test[0][name], 2 / 3)
            self.assertEqual(test[0][name], changed[0][name])

    def test_cluster_resampling_keeps_paired_game_differences(self):
        rows = [dict(date=d) for d in ("2026-04-06", "2026-04-07", "2026-04-13")]
        result = h.paired(rows, [1, -1, 0])
        self.assertEqual(result["week_ci95"], [0, 0])
        self.assertEqual(h.paired(rows, [1, 1, -1])["mean"], 1 / 3)
