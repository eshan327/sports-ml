"""Use only fabricated inputs for calls. Compare with the reference file afterwards."""

import json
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


if __name__ == "__main__":
    unittest.main()
