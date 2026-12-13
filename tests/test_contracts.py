"""Use only fabricated inputs for calls. Compare with the reference file afterwards."""

import json
from itertools import permutations
from pathlib import Path
import unittest

from sportsml import contracts as c

CASES = Path(__file__).resolve().parents[1] / "research/sources/MLB_Quant_Research/cases.jsonl"


def utc(clock):
    # The supplied time-of-day examples all fall on one synthetic UTC date.
    return f"2000-01-01T{clock}Z"


def timestamped(row):
    return {k: utc(v) if k in ("event", "received") else v for k, v in row.items()}


def evaluate(op, x):
    if op == "devig":
        prices = x.get("decimal")
        if prices is None:
            prices = [c.american_to_decimal(a) for a in x["american"]]
        return {"fair": c.devig(prices, outcomes=x["outcomes"]), "overround": c.overround(prices)}
    if op == "grade":
        # Incidental box score details are deliberately excluded.
        ignored = {"score_after_nine", "score_at_stop", "walks", "at_bats", "strikeouts_as_reliever"}
        return c.grade(**{k: v for k, v in x.items() if k not in ignored})
    if op == "asof":
        row = c.asof(utc(x["decision"]), map(timestamped, x["records"]))
        return {"value": row["value"], "revision": row["revision"]}
    if op == "latency":
        return c.latency(utc(x["decision"]), utc(x["arrival"]), x["min_decimal"],
                         map(timestamped, x["states"]))
    if op == "join":
        result = c.join_game(**x)
        return {"matched_game_pk": result["game_pk"], "score_final": result["score_final"]}
    return {"portfolio": c.portfolio, "innings": c.innings, "ev": c.ev}[op](**x)


class ContractTests(unittest.TestCase):
    def check_result(self, actual, expected):
        if isinstance(expected, dict):
            self.assertEqual(actual.keys(), expected.keys())
            for key, value in expected.items():
                self.check_result(actual[key], value)
        elif isinstance(expected, list):
            self.assertIsInstance(actual, list)
            self.assertEqual(len(actual), len(expected))
            for a, b in zip(actual, expected):
                self.check_result(a, b)
        elif type(expected) in (float, int):
            self.assertIn(type(actual), (float, int))
            self.assertAlmostEqual(actual, expected, delta=1e-9)
        else:
            self.assertIs(type(actual), type(expected))
            self.assertEqual(actual, expected)

    def test_all_reference_cases(self):
        rows = [json.loads(line) for line in CASES.read_text().splitlines()]
        self.assertEqual(sorted(r["id"] for r in rows), [f"C{i:02}" for i in range(1, 29)])
        for row in rows:
            with self.subTest(case=row["id"]):
                try:
                    actual = evaluate(row["op"], row["input"])
                except ValueError as exc:
                    actual = {"error": str(exc)}
                self.check_result(actual, row["expected"])

    def test_invalid_prices(self):
        for bad in (None, float("inf"), float("nan"), True, 1, 0, -3.5):
            with self.subTest(price=bad), self.assertRaises(ValueError):
                c.devig([2.0, bad])
        with self.assertRaises(ValueError):
            c.devig([2, 2], outcomes=["home", "tie", "away"])
        with self.assertRaises(ValueError):
            c.american_to_decimal(0)
        with self.assertRaises(ValueError):
            c.ev(decimal=2, p_win=0.8, p_loss=0.3)
        with self.assertRaises(ValueError):
            c.ev(decimal=2, american=100, p_win=0.5, p_loss=0.5)

    def test_margin_sensitivity(self):
        for prices in ([1.5, 2.7], [2, 3.5, 4], [2.1, 2.3]):
            for method in ("proportional", "power", "additive"):
                probs = c.devig(prices, method=method)
                self.assertAlmostEqual(sum(probs), 1)
                self.assertEqual(probs, sorted(probs, reverse=True))
                self.assertEqual(probs, c.devig(prices[::-1], method=method)[::-1])
        with self.assertRaises(ValueError):
            c.devig([1.1, 1.1, 100], method="additive")
        self.assertGreater(c.devig([1.5, 2.7], method="power")[0], c.devig([1.5, 2.7])[0])

    def test_refunds_only(self):
        outcome = c.ev(decimal=1.9, p_win=0, p_loss=0, p_return=1)
        self.assertEqual(outcome["net_per_unit"], 0)
        self.assertIsNone(outcome["break_even_conditional_on_decisive"])

    def test_mirrored_tickets(self):
        ticket = dict(market="run_line", line=-1.5, stake=2, decimal=2.25)
        for score in ([2, 3], [4, 3], [5, 3]):
            self.assertEqual(c.grade(**ticket, pick="home", score_final=score),
                             c.grade(**ticket, pick="away", score_final=score[::-1]))

    def test_incomplete_inputs_are_not_losses_or_refunds(self):
        for facts in (
            dict(market="f5_two", score_final=[4, 3]),
            dict(market="moneyline", score_final=[1, 1]),
            dict(market="moneyline", score_final=[1, 0], final_status="suspended"),
            dict(market="moneyline", score_final=[1, 0], pitcher_policy="both_listed"),
            dict(market="moneyline", score_final=[1, 0], pitcher_policy="reprice"),
            dict(market="run_line", score_final=[1, 0], line=0.25),
            dict(market="total", score_final=[1, 0], line=5),
        ):
            with self.subTest(facts=facts), self.assertRaises(ValueError):
                c.grade(**facts, stake=1, decimal=2, pick="home")

    def test_starter_strikeouts_count(self):
        ticket = dict(market="starter_strikeouts", pick="over", stake=1, decimal=2,
                      pitcher="P1", started=["P1", "P2"], line=5)
        self.assertEqual(c.grade(**ticket, strikeouts=5)["grade"], "push")
        with self.assertRaises(ValueError):
            c.grade(**ticket)

    def test_permutations_and_future_data(self):
        now = utc("12:00:00")
        suspended = dict(event=now, received=now, value="suspended")
        data = [
            suspended,
            dict(event=utc("11:00:00"), received=now, revision=7, value="open"),
            dict(event=now, received=utc("12:00:01"), revision=8, value="open"),
            dict(event=utc("12:00:01"), received=now, value="open"),
        ]
        for rows in permutations(data):
            self.assertEqual(c.asof(now, rows), suspended)
        self.assertIsNone(c.asof(utc("11:59:59"), data))
        self.assertEqual(c.asof("2000-01-01T07:00:00-05:00", data), suspended)
        with self.assertRaises(ValueError):
            c.asof("2000-01-01T12:00:00", data)

    def test_conflicting_records_and_recovery(self):
        now = utc("12:00:00")
        states = [dict(received=now, status=s) for s in ("open", "suspended")]
        with self.assertRaisesRegex(ValueError, "ambiguous_state"):
            c.asof(now, states)
        next_row = dict(received=utc("12:01:00"), status="open", decimal=2.05)
        self.assertEqual(c.asof(next_row["received"], states + [next_row]), next_row)
        self.assertEqual(c.asof(now, [states[0]] * 2), states[0])

    def test_price_must_qualify_at_both_clocks(self):
        now, later = utc("12:00:00"), utc("12:01:00")
        states = [dict(received=later, status="open", decimal=2.05)]
        self.assertFalse(c.latency(now, later, 2, states)["simulated_entry"])
        states.append(dict(received=now, status="open", decimal=2.1))
        self.assertEqual(c.latency(now, later, 2.05, states)["decimal"], 2.05)
        with self.assertRaises(ValueError):
            c.latency(later, now, 2, states)

    def test_join_rejects_ambiguity(self):
        game = {"game_pk": 1, "home": "A"}
        for rows in ([], [game, game], [{"game_pk": 1.0}], [{"game_pk": 1, "home": "B"}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                c.join_game({"gamePk": "1", "home": "A"}, rows)
