# Contract and replay audit

The [reference rules](sources/MLB_Quant_Research/12_cases.md) and [28 examples](sources/MLB_Quant_Research/cases.jsonl) specify synthetic contracts. The [regression tests](../tests/test_contracts.py) pass each input to [the library](../sportsml/contracts.py), then compare fields, array order, booleans, nulls and numbers within an absolute tolerance of 1e-9. Run from the project root with `python3 -m unittest discover -s tests -p test_contracts.py -v`.

## What the helpers assume

- Pair all required outcomes from one book at one time with matching periods, lines, refund rules and participants. Pass the required labels to `devig` to check cardinality. The default proportional estimate divides implied probabilities by their sum. Compare additive and power methods to see whether margin allocation changes a conclusion. An invalid additive result raises an error.
- Use unconditional win, loss and refund probabilities with `ev`. A price of 2.30 with probabilities 0.35, 0.40 and 0.25 gives 0.055 expected units per unit submitted before costs. The break-even win fraction among decisive results is about 43.48%. A wholly refunded contract has no decisive fraction.
- Supply reconciled facts to `grade`. Scores and pitcher pairs run home first. Complete games and fixed-price action are defaults. Pin the actual operator, date, jurisdiction, ticket rules, game length, starter eligibility and resumption policy before using a result as a settlement label. Keep unsupported or unresolved cases in the coverage report. The library has no currency rounding or fee policy.
- Use `asof` separately per stable entity. Pass offset-aware timestamps. Receipt time determines when a message became knowable. Event time, revision and receipt rank the eligible messages. A tied conflict raises an error, missing coverage returns `None`, and equality at the cutoff counts. In a feed with coarse timestamps, impose a delay or establish ordering before relying on equality.
- `latency` checks the latest observable state at intent and arrival at the original minimum price. It assumes a complete change stream. A sparse snapshot feed needs separate staleness and missingness rules. Do not infer continuous availability between scans, acceptance, or size from this proxy.
- `join_game` assumes normalized metadata and IDs in one namespace. Preserve conflicting records for reconciliation. `portfolio` prices same-game tickets jointly over supplied scores. Its worst loss covers those scores alone.

## Checks required when adding a new contract

Record a dated rule source, define its payoff on exceptional states and add at least one fixture where a plausible alternate rule changes cash flow. For example, a tied fifth pushes the two-way home ticket but loses the three-way home ticket. Reconcile outcomes independently of the price feed. Keep voids, pushes, missing labels, and failed entries distinguishable even when the immediate cash effect is identical.
