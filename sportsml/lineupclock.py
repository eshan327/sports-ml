"""H18. Own-club lineup clocks and a separate retrospective price diagnostic.

Only 'posted' is as of the quote minute. No batting slots or results are read.
"""

import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from . import fetch, lineups, props, studydata
from .contracts import devig
from .teams import SMARTSTAKE

CLOCK = Path("data/lineup_study/clock.json")


def _utc(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("Missing quote timezone")
    return stamp.astimezone(UTC).replace(tzinfo=None)


def _clocks(db, rows):
    # Each link first becomes visible at the later of publication and its first tick.
    own, links = defaultdict(list), defaultdict(list)
    for event, club, game, stamp, first in db.sql("""
        SELECT event_id, team, game_id, tweet_ts, min(ts)
        FROM reactions GROUP BY ALL
    """).fetchall():
        [team] = {code for name, code in SMARTSTAKE.items() if name.endswith(club)}
        day = stamp.replace(tzinfo=UTC).astimezone(props.EAST).date().isoformat()
        own[game, team, day].append((stamp, event, first))
        links[event].append((game, max(stamp, first) if first is not None else None))

    answer, wanted = {}, []
    for row in rows:
        key, game = row["id"], row["event"]
        if key in answer:
            raise ValueError("Repeated decision ID")
        minute = _utc(row["at"]) - props.MIN
        listed = _utc(row["start"])
        candidates = own[game, row["team"], row["day"]]
        posted = any(
            stamp < minute
            and first is not None
            and first < minute
            and not any(
                g != game and t is not None and t < minute for g, t in links[event]
            )
            for stamp, event, first in candidates
        )
        # For movement only, quarantine ambiguous links across the whole archive.
        post = min(
            (
                stamp
                for stamp, event, _ in candidates
                if stamp < listed and len(links[event]) == 1
            ),
            default=None,
        )
        answer[key] = {
            "posted": posted,
            "post": post.replace(tzinfo=UTC).isoformat() if post else None,
            "pre": None,
            "post_price": None,
        }
        if post is not None:
            wanted.append((key, game, row["name"], listed, post))
    return answer, wanted


def _movement(db, answer, wanted):
    if not wanted:
        return
    db.sql("""CREATE TEMP TABLE wanted(
        id VARCHAR, game VARCHAR, player VARCHAR, listed TIMESTAMP, post TIMESTAMP
    )""")
    db.execute(
        "INSERT INTO wanted SELECT unnest(?), unnest(?), unnest(?), unnest(?), unnest(?)",
        [list(col) for col in zip(*wanted, strict=True)],
    )
    for key, before, over, under in db.sql("""
        WITH pairs AS (
            SELECT w.id, w.listed, p.ts, p.ts+INTERVAL 1 MINUTE AS known, known < w.post AS before_post,
                   min(odds) FILTER (side='over') AS op, min(odds) FILTER (side='under') AS up
            FROM prices p JOIN wanted w ON p.game_id=w.game AND p.player=w.player
            WHERE book='draftkings' AND market='player bases' AND line=1.5 AND side IN ('over','under')
              AND date_trunc('minute',ts)=ts AND known<w.listed
              AND ts>=w.post-INTERVAL 15 MINUTE AND known<=w.post+INTERVAL 15 MINUTE
              AND (known<w.post OR ts>=w.post)
            GROUP BY ALL
            HAVING count(*)=2 AND count(start_time)=2 AND min(start_time)=w.listed AND max(start_time)=w.listed
        )
        SELECT id,before_post,op,up FROM pairs
        WHERE isfinite(op) AND isfinite(up) AND op>1.02 AND up>1.02 AND 1/op+1/up BETWEEN 1 AND 1.20
        ORDER BY ts
    """).fetchall():
        # Iterate forward. Keep replacing pre up to the last pair, take post only once.
        if before or answer[key]["post_price"] is None:
            answer[key]["pre" if before else "post_price"] = devig([over, under])[0]


def annotations(rows):
    """Build a SmartStake decision-ID mapping from pinned local files. No side effects."""
    rows = [r for r in rows if r["source"] == "smart"]
    if not rows:
        return {}
    with duckdb.connect(config={"threads": 2}) as db:
        for view, pins in [
            (
                "reactions",
                {lineups.ROOT / f"{m}.parquet": h for m, h in lineups.SHA.items()},
            ),
            (
                "prices",
                {props.OUT / k.replace("/", "-"): h for k, h in props.SHA.items()},
            ),
        ]:
            for p, digest in pins.items():
                if fetch.checksum(p) != digest:
                    raise ValueError(f"Unexpected H18 input {p}")
            db.read_parquet(list(map(str, pins))).create_view(view)
        answer, wanted = _clocks(db, rows)
        _movement(db, answer, wanted)
    return answer


if __name__ == "__main__":
    quotes = studydata.OUT / "quotes.jsonl"
    if (
        fetch.checksum(quotes)
        != json.loads((studydata.OUT / "tbquotes.json").read_text())["quotes_sha256"]
    ):
        raise ValueError("H17 quotes changed")
    with quotes.open() as file:
        studydata.save(CLOCK, annotations(map(json.loads, file)))
