"""Supplemental MLB book and prop observations. Kept outside the P01 forecast."""
from collections import Counter
from contextlib import closing
from datetime import timedelta
from hashlib import sha256
from http.client import HTTPException
import json
import re
import sqlite3

from . import capture as c

OTHER = {"betus", "bovada", "lowvig", "mybookieag", "betanysports",
         "betsson", "coolbet", "unibet_nl", "williamhill", "onexbet"}
PROPS = ("batter_total_bases", "pitcher_strikeouts")
BASE = "/v4/sports/baseball_mlb/"
HALT = {"unexpected_quota", "credential_echo", "denied", "schema_error"}
MINUTE = timedelta(minutes=1)


def pick_event(payload, slot):
    """Nearest game an hour or more away this evening, breaking ties by ID."""
    choices = []
    for event, row in c.indexed(payload, "id", Counter()):
        try:
            start = c.parse(row["commence_time"])
            if (row["sport_key"] == c.SPORTS["mlb"] and re.fullmatch("[A-Za-z0-9_-]{1,80}", event)
                    and slot+60*MINUTE <= start <= slot+300*MINUTE):
                choices.append((start, event))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    return min(choices)[1] if choices else None


def plan(db, slot, raw):
    local = slot.astimezone(c.EAST).strftime("%H:%M")
    if local == c.SLOTS[1]:
        return BASE+"odds/?bookmakers="+",".join(sorted(OTHER))+"&markets=h2h&oddsFormat=decimal", 1
    if local == c.SLOTS[0]:
        event = pick_event(json.loads(raw), slot)
        markets = PROPS
    else:
        initial = (slot-50*MINUTE).isoformat(timespec="minutes")
        first = db.execute("SELECT path FROM extra_reads JOIN attempts USING(id) "
                           "WHERE sport='mlb' AND slot=?", (initial,)).fetchone()
        if not first or not first[0].startswith(BASE+"events/"):
            return None
        event = first[0].split("/events/")[1].split("/")[0]
        markets = PROPS[:1]
        if not any(e == event for e, row in c.indexed(json.loads(raw), "id", Counter())):
            return None
    if event and re.fullmatch("[A-Za-z0-9_-]{1,80}", event):
        path = BASE+f"events/{event}/odds/?bookmakers="+",".join(sorted(c.BOOKS))
        return path+"&markets="+",".join(markets)+"&oddsFormat=decimal", len(markets)


def read(path, key, sent, clock, fetch, cost):
    meta = dict(path=path, state="network_error")
    raw = None
    try:
        status, quota, body = fetch(path, key)
        received = clock()
        meta.update(http=status, received=received.isoformat(), quota=quota)
        if status != 200:
            meta["state"] = "denied" if status in (400, 401, 402, 403) else "http_error"
        elif key.encode() in body:
            meta["state"] = "credential_echo"
        else:
            raw = body
            meta["sha256"] = sha256(body).hexdigest()
            if (set(quota) != {"last", "remaining", "used"} or quota["last"] > cost or
                    quota["used"] + quota["remaining"] != 500):
                meta["state"] = "unexpected_quota"
            elif not sent <= received < sent+MINUTE:
                meta["state"] = "clock_error"
            else:
                meta["state"] = "schema_error"
                payload = json.loads(body)
                if "/events/" in path:
                    if (isinstance(payload, dict) and payload.get("sport_key") == c.SPORTS["mlb"]
                            and payload.get("id") == path.split("/events/")[1].split("/")[0]
                            and isinstance(payload.get("bookmakers"), list)):
                        meta["state"] = "ok"
                elif isinstance(payload, list):
                    meta["state"] = "ok"
    except (OSError, HTTPException, ValueError, RecursionError):
        pass
    return meta, raw


def collect(db, ident, slot, odds, raw, key, clock, fetch):
    last = db.execute("SELECT metadata FROM extra_receipts ORDER BY id DESC LIMIT 1").fetchone()
    if last and json.loads(last[0])["state"] in HALT:
        return
    request = plan(db, slot, raw)
    if not request:
        return
    path, cost = request
    header = odds["odds"]
    score = db.execute("SELECT metadata FROM score_receipts WHERE id=?", (ident,)).fetchone()
    if score:
        header = json.loads(score[0])
        if header["state"] != "ok":
            return
    sent = clock()
    # Protect the rest of this month's primary schedule and score checks.
    tomorrow = slot.date()+timedelta(days=1)
    next_month = (slot.date().replace(day=28)+timedelta(days=4)).replace(day=1)
    future = (next_month-tomorrow).days * 11
    idx = c.SLOTS.index(slot.astimezone(c.EAST).strftime("%H:%M"))
    protected = c.RESERVE + future + (8, 5, 0)[idx]
    if (header["quota"]["remaining"] < protected+cost or
            not slot <= c.parse(header["received"]) <= sent < slot+MINUTE):
        return
    with db:
        db.execute("INSERT INTO extra_reads VALUES(?,?,?)", (ident, sent.isoformat(), path))
    meta, body = read(path, key, sent, clock, fetch, cost)
    with db:
        db.execute("INSERT INTO extra_receipts VALUES(?,?,?)", (ident, json.dumps(meta), body))


def report(path=c.DB):
    states, quoted, latest = Counter(), Counter(), None
    if not path.exists():
        return {"state": "no_history"}
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='extra_reads'").fetchone():
            return {"state": "awaiting_first_tick"}
        for sent, request, text, raw in db.execute("""
            SELECT sent,path,metadata,raw FROM extra_reads LEFT JOIN extra_receipts USING(id)
            ORDER BY sent
        """):
            meta = json.loads(text) if text else {"state": "unfinished"}
            states[meta["state"]] += 1
            latest = dict(sent=sent, state=meta["state"], remaining=meta.get("quota", {}).get("remaining"))
            if raw is not None and sha256(raw).hexdigest() != meta["sha256"]:
                raise ValueError("Supplement digest mismatch")
            if meta["state"] != "ok":
                continue
            if (meta["path"] != request or not c.parse(sent) <= c.parse(meta["received"]) <
                    c.parse(sent)+MINUTE):
                raise ValueError("Supplement request mismatch")
            payload = json.loads(raw)
            for game in ([payload] if isinstance(payload, dict) else payload):
                for book, row in c.indexed(game.get("bookmakers", []), "key", Counter()):
                    for market, data in c.indexed(row.get("markets", []), "key", Counter()):
                        quoted[book+"/"+market] += len(data.get("outcomes", []))
    return dict(states=states, latest=latest, raw_outcome_counts=quoted)


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
