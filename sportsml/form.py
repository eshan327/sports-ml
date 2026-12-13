"""Historical and prospective features from completed player-games, with no price inputs."""

from collections import defaultdict
from datetime import date, datetime, timedelta
from math import log1p
from zoneinfo import ZoneInfo

import duckdb
import numpy as np

from .studydata import OUT

EAST = ZoneInfo("America/New_York")
GROUPS = {
    "ability": "single extra k walk pa_log rate bases_rate",
    "form": "short_single short_extra short_k short_walk recent_volume rest",
    "opportunity": "pa_per_start recent_slot slot_variance start_fraction home team_pa opp_k opp_extra "
    "opp_single relief_recent environment left switch opp_side_xbh",
    "contact": "ev_upper lifted_hard coverage ev_n",
}
NAMES = " ".join(GROUPS.values()).split()
IDX = {name: i for i, name in enumerate(NAMES)}
# PA, singles, XBH, K, BB, TB, starts, overs, starter PA, games, slot sum and squared slot sum.
PRIOR = np.array(
    [1.0, 0.15, 0.075, 0.225, 0.085, 0.37, 0.22, 0.075, 0.92, 0.26, 1.1, 6.97]
)


def groups_without(skip=None):
    return [
        IDX[x]
        for group, names in GROUPS.items()
        if group != skip
        for x in names.split()
    ]


class Form:
    """Exponential sufficient statistics. Querying a state never mutates it."""

    def __init__(self, contact):
        self.contact = contact
        self.values = {}
        self.hands = {}
        self.last = {}
        self.through = 0

    def _read(self, key, day, half):
        state = self.values.get(key)
        if state is None:
            return np.zeros(12)
        last, vector = state
        if day < last:
            raise ValueError("history from the future")
        return vector * (2 ** ((last - day) / half))

    def add(
        self,
        day,
        team,
        opp,
        player,
        hand,
        started,
        slot,
        pa,
        hits,
        xbh,
        k,
        bb,
        tb,
        home,
        park_ok,
    ):
        if day < self.through:
            raise ValueError("out of order")
        self.through = day
        if not pa:
            return
        self.last[player] = (day, team)
        if hand:
            self.hands[player] = hand
        hand = self.hands.get(player)
        slot = (slot or 5) if started else 0
        stats = np.array(
            (
                pa,
                hits - xbh,
                xbh,
                k,
                bb,
                tb,
                started,
                int(started and tb >= 2),
                pa if started else 0,
                1,
                slot,
                slot**2,
            ),
            dtype=float,
        )
        keys = [
            (player, 300),
            (("recent", player), 35),
            ("league", 180),
            (("team", team), 90),
            (("allowed", opp), 90),
            (("match", opp, hand), 120),
        ]
        if park_ok:
            keys.append((("park", team if home else opp), 365))
        for key, half in keys:
            self.values[key] = (day, self._read(key, day, half) + stats)

    def relief(self, day, team, bf):
        key = ("pen", team)
        self.values[key] = (day, self._read(key, day, 2) + float(bf))

    def features(self, cutoff, player, team, opp, home):
        day = cutoff.toordinal()
        if self.through > day:
            raise ValueError("features exceed completion cutoff")
        pop = self._read("league", day, 180) + PRIOR * 1000
        pop /= pop[0]
        long = self._read(player, day, 300)
        fast = self._read(("recent", player), day, 35)
        skill = (long + pop * 150) / (long[0] + 150)
        trend = (fast + skill * 70) / (fast[0] + 70) - skill
        role = fast + skill * 12 + pop * 3
        slot = role[10] / role[6]
        club = self._read(("team", team), day, 90) + pop * 500
        allowed = self._read(("allowed", opp), day, 90) + pop * 500
        park = self._read(("park", team if home else opp), day, 365) + pop * 2000
        hand = self.hands.get(player)
        by_side = self._read(("match", opp, hand), day, 120) + pop * 500
        n, ev, hard, coverage = self.contact.get(
            (cutoff.year - 1, player), (0, 97, 0, 0)
        )
        return [
            *skill[1:5],
            log1p(long[0]),
            (long[7] + pop[7] * 25 / pop[6]) / (long[6] + 25),
            skill[5],
            *trend[1:5],
            log1p(fast[0]),
            min(120, day - self.last.get(player, (0, None))[0]),
            role[8] / role[6],
            slot,
            role[11] / role[6] - slot**2,
            role[6] / role[9],
            int(home),
            club[8] / club[6],
            allowed[3] / allowed[0],
            allowed[2] / allowed[0],
            allowed[1] / allowed[0],
            self._read(("pen", opp), day, 2)[0],
            park[5] / park[0],
            int(hand == "L"),
            int(hand == "B"),
            by_side[2] / by_side[0],
            (ev - 97) * n / (n + 50),
            (hard + 5) / (n + 50),
            coverage,
            log1p(n),
        ]


def asof(item):
    at = datetime.fromisoformat(item["at"]).astimezone(EAST).date()
    return min(at, date.fromisoformat(item["day"])) - timedelta(days=2)


def contact_data():
    with duckdb.connect() as db:
        return {
            (yr, pid): (n, ev, hard, cover)
            for yr, pid, n, ev, hard, cover in db.sql("""
             SELECT c.*, least(1.,tracked/pa) FROM 'data/study/contact.parquet' c JOIN
                (SELECT year(game_date) yr, player_id,sum(plate_appearances) pa
                 FROM 'data/study/history.parquet' GROUP BY ALL HAVING sum(plate_appearances)>0)
             USING(yr,player_id)""").fetchall()
        }


def assemble(quotes=(), *, train=True):
    """Sweep once in completion order. Query before adding any later result."""
    state = Form(contact_data())
    if quotes and train:
        raise ValueError("assemble one sample at a time")
    tasks = defaultdict(list)
    for i, item in enumerate(quotes):
        tasks[asof(item)].append(
            (i, item["player"], item["team"], item["opponent"], item["home"])
        )
    if train:
        with duckdb.connect() as db:
            labels = db.sql("""
                SELECT game_date,game_id,player_id,team,opponent,is_home,sequence FROM 'data/study/history.parquet'
                WHERE year(game_date)>=2019 AND lineup_starter AND plate_appearances>0
                ORDER BY game_date,game_id,team,player_id
            """).fetchall()
        for i, (day, gid, pid, club, opp, home, seq) in enumerate(labels):
            tasks[day - timedelta(days=2)].append((i, pid, club, opp, home))
    x = np.empty((len(labels) if train else len(quotes), len(NAMES)), dtype=np.float32)
    with duckdb.connect() as db:
        result = db.execute("""
          SELECT completed_date,game_id,team,player_id,opponent,bats,lineup_starter,lineup_slot,
                 plate_appearances,hits,xbh,strikeouts,walks,total_bases,is_home,park_verified,relief_bf
          FROM 'data/study/history.parquet' ORDER BY completed_date,game_id,team,player_id
        """)
        rows = (r for batch in iter(lambda: result.fetchmany(5000), []) for r in batch)
        row, last = next(rows, None), None
        for cutoff in sorted(set(tasks) | {date(2026, 12, 31)}):
            while row is not None and row[0] <= cutoff:
                done, gid, team, pid, opp, *rest = row
                day = done.toordinal()
                if last != (gid, team):
                    state.relief(day, team, rest[-1])
                    last = gid, team
                state.add(day, team, opp, pid, *rest[:-1])
                row = next(rows, None)
            for i, pid, club, opp, home in tasks[cutoff]:
                x[i] = state.features(cutoff, pid, club, opp, home)
    if not np.isfinite(x).all():
        raise ValueError("nonfinite design")
    if train:
        seq = np.full((len(labels), 6), -1, dtype=np.int8)
        for i, (*_, hits) in enumerate(labels):
            seq[i, : min(5, len(hits))] = np.minimum(hits[:5], 2)
            if len(hits) > 5:
                seq[i, 5] = min(2, sum(hits[5:]))
        np.savez(
            OUT / "baseball.npz",
            x=x,
            seq=seq,
            pa=np.array([len(r[-1]) for r in labels]),
            day=np.array([r[0].toordinal() for r in labels]),
            year=np.array([r[0].year for r in labels]),
            gid=np.array([r[1] for r in labels]),
            player=np.array([r[2] for r in labels]),
        )
    else:
        np.savez(
            OUT / "quote_features.npz", x=x, ids=np.array([r["id"] for r in quotes])
        )
    return state
