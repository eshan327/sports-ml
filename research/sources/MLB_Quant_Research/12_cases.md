# 12 · Synthetic tests for a baseball research system

The accompanying `cases.jsonl` contains 28 independent, fabricated examples. Each line has an `id`, an operation in `op`, an `input` object and the required `expected` result under the assumptions below. Treat these as small, portable acceptance tests. They contain no historical prices, evidence of edge, recommendations or real operator rules. Replace a test's assumptions with the actual market terms when validating a venue adapter.

An implementation can translate the fixtures into any internal representation. Feed only the input to the function being tested. Compare output fields with the expected object. Preserve array order, booleans, absent values and explicit nulls. Compare calculated numbers with absolute tolerance \(10^{-9}\). The examples avoid ambiguous currency rounding. Real settlement may require a particular rounding convention.

## Rules used by the fixtures

| Cases | Operation | Convention |
|---|---|---|
| C01–C03 | `devig` | Decimal prices include principal. Convert nonzero American prices to decimal first. Compute overround as the sum of reciprocal prices minus one. Normalize those reciprocals together in outcome order. A missing required outcome invalidates the whole market. |
| C04–C05 | `ev` | Win, loss and returned-stake probabilities are unconditional and sum to one. Net per dollar is win probability times net win multiple minus loss probability. Break-even probability **conditional on a decisive result** is reciprocal decimal odds. |
| C06–C09 | `grade` | F5 means exactly five complete innings. Require all ten half-innings under this synthetic contract. An abandoned game with no completed fifth is void. Grade only the first five. A tie pushes the two-way contract and wins the tie selection in the three-way contract. |
| C10–C13 | `grade` | Full-game run lines and totals count all innings including extras. Add the signed line to the chosen team's runs before comparison. A final total equal to a whole-number line pushes. |
| C14–C16 | `grade` | Under `both_listed`, both actual starters must match the specified pair. Under `action_fixed_price`, a change leaves the accepted odds unchanged. A starter strikeout prop requires the named pitcher to start. Entering in relief cannot rescue eligibility. |
| C17–C18 | `grade` | A batter needs at least one plate appearance. A walk qualifies even with zero official at-bats. A batter without a qualifying appearance is void. |
| C19–C21 | `innings` | Parse the innings string as whole innings followed by an out digit in 0, 1, 2. Compute outs before computing strikeouts per nine as \(27K/\mathrm{outs}\). A zero denominator gives null. Reject invalid digits explicitly. |
| C22–C24 | `asof` | One entity per case. Require event and local receipt times at or before the decision. Rank eligible records by latest event time, then highest revision within that event, then latest receipt. A newly delivered update to an old event cannot overwrite a later suspension. |
| C25–C26 | `latency` | For an intention already fixed at decision time, examine the most recent state received by arrival. A suspension invalidates old prices. An open market must still meet the original minimum decimal price. No retry or fill at a later reopening. |
| C27 | `join` | Accept the documented alias `gamePk` as a decimal string on one side and `game_pk` as an integer on the other. Normalize exactly, join on the stable identifier, and require one match. The same teams play twice on the same date. |
| C28 | `portfolio` | Three simultaneous tickets on a single game. Sum their signed net cash flows at each supplied score. Report total principal committed, the magnitude of the worst scenario loss and the number of distinct games. The given scores cover all materially different outcomes for these tickets. |

All scores and paired pitcher arrays use **home first, away second**. Moneyline outcomes in the portfolio assume action at the accepted price. Unless stated otherwise, the game is complete and the entry valid. Gross cash includes returned principal. A push and a void both return principal, with separate grade codes for tracking. A loss returns zero. The fixtures have no fees, promotions, caps, dead heats or currency conversions. Time strings are UTC on one synthetic date, precise to one second. Equality at the cutoff counts as observable for this exercise. In production use a receipt sequence or delay when the order of same-second events cannot be established.

## Minimal check for the pricing and replay fixtures

This optional Python snippet uses only the standard library. Run beside the JSONL file. It checks eight rows and the fixture IDs. For real regression tests, call the project's own implementation against these expected values. The check below illustrates the conventions and remains independent of the eventual architecture.

```python
import json
from math import isclose
from pathlib import Path

cases = [json.loads(line) for line in Path("cases.jsonl").read_text().splitlines()]
assert len(cases) == len({c["id"] for c in cases}) == 28

def decimal(a):
    assert a != 0
    return 1 + (a / 100 if a > 0 else 100 / abs(a))

def close(a, b):
    return isclose(a, b, rel_tol=0, abs_tol=1e-9)

checked = 0
for case in cases:
    op, x, y = case["op"], case["input"], case["expected"]
    if op == "devig":
        prices = x.get("decimal") or [decimal(a) for a in x["american"]]
        if None in prices or len(prices) != len(x["outcomes"]):
            assert y == {"error": "incomplete_market"}
        else:
            mass = sum(1 / d for d in prices)
            assert close(mass - 1, y["overround"])
            assert len(prices) == len(y["fair"])
            assert all(close(1 / d / mass, p) for d, p in zip(prices, y["fair"]))
    elif op == "ev":
        d = decimal(x["american"])
        assert close(x["p_win"] + x["p_loss"] + x["p_return"], 1)
        assert close(x["p_win"] * d + x["p_return"] - 1, y["net_per_unit"])
        assert close(1 / d, y["break_even_conditional_on_decisive"])
    elif op == "asof":
        eligible = [r for r in x["records"]
                    if max(r["event"], r["received"]) <= x["decision"]]
        r = max(eligible, key=lambda r: (r["event"], r["revision"], r["received"]))
        assert {k: r[k] for k in ("value", "revision")} == y
    else:
        continue
    checked += 1

assert checked == 8
print(f"{checked} reference checks passed")
```

For higher coverage, permute record order, append unobservable future revisions and rerun. Every past decision should remain unchanged. Flip home and away together with their identifiers, scores and picks. Equivalent cash flows should remain equal. In a production feed, retain unknown market types and conflicting IDs as reviewable errors. Silent coercion can turn an ingestion bug into a profitable-looking signal.
