"""Pricing, cash flows and time gates for research. No venue rules are implied.

Settlement uses the synthetic conventions in research/sources/MLB_Quant_Research/
12_cases.md. Prices include principal, scores and pitcher pairs are home-first.
"""

from datetime import datetime, timezone
from math import fsum, isclose, isfinite
import re


def _number(x):
    if type(x) not in (int, float) or not isfinite(x):
        raise ValueError("invalid_number")
    return x


def _count(x):
    if type(x) is not int or x < 0:
        raise ValueError("invalid_count")
    return x


def _pair(x):
    if not isinstance(x, (list, tuple)) or len(x) != 2 or None in x:
        raise ValueError("incomplete_pair")
    return tuple(x)


def _pitchers(x):
    home, away = _pair(x)
    if not home or not away or home == away:
        raise ValueError("invalid_pitchers")
    return home, away


def _price(x):
    if _number(x) <= 1:
        raise ValueError("invalid_decimal")
    return x


def american_to_decimal(american: float) -> float:
    if not _number(american):
        raise ValueError("invalid_american")
    return _price(1 + (american / 100 if american > 0 else -100 / american))


def _decimal(american, decimal):
    if (american is None) == (decimal is None):
        raise ValueError("provide_exactly_one_price")
    return _price(decimal) if american is None else american_to_decimal(american)


def _implied(decimal):
    if len(decimal) < 2 or None in decimal:
        raise ValueError("incomplete_market")
    return [1 / _price(d) for d in decimal]


def overround(decimal: list[float]) -> float:
    return fsum(_implied(decimal)) - 1


def devig(decimal: list[float], *, outcomes=None, method="proportional") -> list[float]:
    """Remove margin within an exhaustive market. Pair by book, contract and clock first.

    Pass the required outcomes to check cardinality. Additive and power methods
    offer sensitivity checks on how the margin is allocated.
    """
    if outcomes is not None and (len(outcomes) != len(decimal) or len(set(outcomes)) != len(decimal)):
        raise ValueError("incomplete_market")
    probs = _implied(decimal)
    mass = fsum(probs)
    if method == "proportional":
        return [p / mass for p in probs]
    if method == "additive":
        fair = [p - (mass - 1) / len(probs) for p in probs]
        if any(p <= 0 or p >= 1 for p in fair):
            raise ValueError("invalid_additive_probabilities")
        return fair
    if method == "power":
        # Sum of p**k decreases continuously from n to zero.
        lo, hi = 0.0, 1.0
        while fsum(p**hi for p in probs) > 1:
            hi *= 2
        for _ in range(60):
            k = (lo + hi) / 2
            if fsum(p**k for p in probs) > 1:
                lo = k
            else:
                hi = k
        return [p**hi for p in probs]
    raise ValueError("unknown_devig_method")


def ev(*, p_win, p_loss, p_return=0, american=None, decimal=None):
    """Expected net units per unit submitted, before costs, with refunds."""
    probs = [p_win, p_loss, p_return]
    if not all(0 <= _number(p) <= 1 for p in probs) or not isclose(
        fsum(probs), 1, rel_tol=0, abs_tol=1e-10
    ):
        raise ValueError("invalid_probabilities")
    d = _decimal(american, decimal)
    return {
        "net_per_unit": p_win * (d - 1) - p_loss,
        "break_even_conditional_on_decisive": 1 / d if p_win + p_loss else None,
    }


def innings(ip: str, strikeouts: int):
    """Parse baseball innings notation without converting fractional outs to tenths."""
    if not isinstance(ip, str) or not re.fullmatch(r"[0-9]+\.[012]", ip):
        raise ValueError("invalid_out_digit")
    outs = int(ip[:-2]) * 3 + int(ip[-1])
    k = _count(strikeouts)
    return {"outs": outs, "strikeouts_per_nine": 27 * k / outs if outs else None}


def _compare(margin):
    return "win" if margin > 0 else "loss" if margin < 0 else "push"


def _outcome(
    market, pick, *, line=None, score_final=None, score_5=None,
    pitcher_policy="action_fixed_price", listed=None, started=None,
    pitcher=None, strikeouts=None, plate_appearances=None, hits=None,
    final_status="final", half_innings_completed=None,
):
    f5 = market in ("f5_two", "f5_three")
    prop = market in ("batter_hits", "starter_strikeouts")
    if prop or market in ("total", "run_line"):
        if _number(line) % 0.5 != 0:
            raise ValueError("expected_whole_or_half_line")
    elif line is not None:
        raise ValueError("unexpected_line")

    if prop or market == "total":
        allowed = ("over", "under")
    elif f5 or market in ("run_line", "moneyline"):
        allowed = ("home", "away", "tie") if market == "f5_three" else ("home", "away")
    else:
        raise ValueError("unknown_market")
    if pick not in allowed:
        raise ValueError("invalid_pick")

    if pitcher_policy == "both_listed" and market == "moneyline":
        if _pitchers(listed) != _pitchers(started):
            return "void"
    elif pitcher_policy != "action_fixed_price":
        raise ValueError("unsupported_pitcher_policy")

    if half_innings_completed is not None:
        _count(half_innings_completed)
    if f5 and final_status == "abandoned":
        if score_5 is None and half_innings_completed is not None and half_innings_completed < 10:
            return "void"
    elif final_status != "final":
        raise ValueError("unresolved_game")

    if market == "starter_strikeouts":
        if not pitcher:
            raise ValueError("missing_pitcher")
        if pitcher not in _pitchers(started):
            return "void"
        value = _count(strikeouts)
    elif market == "batter_hits":
        if not _count(plate_appearances):
            return "void"
        value = _count(hits)
        if value > plate_appearances:
            raise ValueError("invalid_hits")
    else:
        if f5 and half_innings_completed is not None and half_innings_completed < 10:
            raise ValueError("incomplete_fifth")
        home, away = map(_count, _pair(score_5 if f5 else score_final))
        margin = home - away if pick == "home" else away - home
        if market == "f5_three":
            winner = "home" if home > away else "away" if away > home else "tie"
            return "win" if winner == pick else "loss"
        if market == "moneyline" and home == away:
            raise ValueError("undecided_moneyline")
        if market != "total":
            return _compare(margin + (line if market == "run_line" else 0))
        value = home + away
    return _compare(value - line if pick == "over" else line - value)


def grade(*, market, pick, stake, american=None, decimal=None, **facts):
    """Grade a single ticket using complete, already reconciled game facts."""
    if _number(stake) <= 0:
        raise ValueError("invalid_stake")
    d = _decimal(american, decimal)
    result = _outcome(market, pick, **facts)
    gross = stake * d if result == "win" else 0 if result == "loss" else stake
    return {"grade": result, "gross": gross, "net": gross - stake}


def portfolio(game_pk, tickets, scenario_scores):
    """Evaluate one game's tickets together. Worst loss covers supplied states only."""
    _game_id(game_pk)
    if not tickets or not scenario_scores:
        raise ValueError("empty_portfolio")
    net = [
        fsum(grade(**ticket, score_final=score)["net"] for ticket in tickets)
        for score in scenario_scores
    ]
    return {
        "net_by_scenario": net,
        "total_staked": fsum(t["stake"] for t in tickets),
        "worst_loss": max(0, -min(net)),
        "independent_games": 1,
    }


def _game_id(value):
    if isinstance(value, str) and re.fullmatch("[0-9]+", value):
        value = int(value)
    if type(value) is not int or value <= 0:
        raise ValueError("invalid_game_id")
    return value


def join_game(target, results):
    """Require a unique game ID. Team and date alone cannot resolve doubleheaders."""
    game_pk = _game_id(target["gamePk"])
    matches = [r for r in results if _game_id(r["game_pk"]) == game_pk]
    if len(matches) != 1:
        raise ValueError("missing_or_ambiguous_game")
    result = matches[0]
    for field in ("home", "away", "day"):
        if field in target and field in result and target[field] != result[field]:
            raise ValueError("game_metadata_conflict")
    return result


def _utc(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("timezone_required")
    return value.astimezone(timezone.utc)


def asof(decision, records):
    """Latest observable update for ONE entity. Return None before coverage.

    Use aware datetimes or ISO timestamps with offsets. Receipt-only feeds may
    omit event and revision. Conflicting top-ranked observations fail closed.
    """
    cutoff = _utc(decision)
    best = current = None
    ambiguous = False
    for row in records:
        received = _utc(row["received"])
        if received > cutoff:
            continue
        event = _utc(row["event"]) if "event" in row else received
        if event > cutoff:
            continue
        key = (event, _count(row.get("revision", 0)), received)
        if best is None or key > best:
            best, current, ambiguous = key, row, False
        elif key == best and row != current:
            ambiguous = True
    if ambiguous:
        raise ValueError("ambiguous_state")
    return current


def latency(decision, arrival, min_decimal, states):
    """Check a fixed limit at intent and arrival. A simulated entry is a proxy."""
    if _utc(arrival) < _utc(decision):
        raise ValueError("arrival_before_decision")
    limit = _price(min_decimal)
    states = list(states)
    for time in (decision, arrival):
        state = asof(time, states)
        if state is None:
            reason = "missing"
        elif state["status"] != "open":
            reason = state["status"]
        elif _price(state["decimal"]) < limit:
            reason = "below_limit"
        else:
            continue
        return {"simulated_entry": False, "reason": reason, "decimal": None}
    return {"simulated_entry": True, "reason": "open", "decimal": state["decimal"]}
