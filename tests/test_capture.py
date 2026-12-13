"""No network access, real credentials or persistent database needed."""
import hashlib
from contextlib import closing
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from sportsml import capture as c

STAMP = datetime(2026, 7, 11, 22, 0, tzinfo=UTC)
KEY = "testSecretMarker"
SPORTS = json.dumps([{"key": k, "active": True} for k in c.SPORTS.values()]).encode()
PROBE = (200, dict(last=0, used=0, remaining=500), SPORTS)
QUOTA = dict(last=1, used=1, remaining=499)


def game(sport="mlb"):
    return dict(id="game", home_team="H", away_team="A", sport_key=c.SPORTS[sport],
                commence_time="2026-07-11T23:00:00Z", bookmakers=[
                    dict(key="fanduel", last_update="2026-07-11T21:59:15Z", markets=[
                        dict(key="h2h", outcomes=[dict(name="A", price=2.1),
                                                  dict(name="H", price=1.8)])])])


class CaptureTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(c, "DB", Path(directory) / "capture.sqlite3"))
        self.clock = self.enterContext(patch.object(c, "now", return_value=STAMP))
        self.transport = c.fetch
        self.fetch = self.enterContext(patch.object(c, "fetch"))
        self.enterContext(patch.dict(c.os.environ, {"ODDS_API_KEY": KEY}))

    def test_storage_and_identity(self):
        raw = json.dumps([game()]).encode()
        self.fetch.side_effect = [PROBE, (200, QUOTA, raw)]
        result = c.capture("mlb", "tick")
        self.assertEqual(result["state"], "ok")
        self.assertEqual(result["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(c.capture("mlb", "once")["state"], "duplicate")
        self.assertEqual(self.fetch.call_count, 2)
        self.assertNotIn(KEY, str(c.status()))
        with closing(sqlite3.connect(c.DB)) as db:
            self.assertEqual(db.execute("SELECT raw FROM receipts").fetchone()[0], raw)
            self.assertEqual(db.execute(
                "SELECT sport,received,home_decimal,away_decimal,age_seconds FROM quotes"
            ).fetchall(), [("mlb", STAMP.isoformat(), 1.8, 2.1, 45.0)])
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM receipts")
        self.assertEqual(c.status()["mlb"]["slots_left"], 99)

    def test_isolated_and_bounded(self):
        raw = json.dumps([game("nba")]).encode()
        self.fetch.side_effect = [PROBE, (200, QUOTA, raw), PROBE, (200, QUOTA, raw)]
        with patch.object(c, "MONTH_LIMIT", 1):
            self.assertEqual(c.capture("nba", "once")["state"], "ok")
            self.assertEqual(c.capture("mlb", "once")["state"], "no_pairs")
            self.clock.return_value = STAMP + timedelta(minutes=5)
            self.assertEqual(c.capture("nba", "tick")["state"], "monthly_limit")
        self.assertEqual(self.fetch.call_count, 4)

    def test_fails_closed_on_quota_or_permission(self):
        self.fetch.side_effect = [(200, {}, SPORTS), (200, dict(last=0, used=475, remaining=25), SPORTS),
                                  (401, {}, KEY.encode()), (200, dict(last=0, used=0, remaining=20000), SPORTS)]
        for offset, state in enumerate(["unexpected_quota", "reserve_reached", "http_error", "unexpected_quota"]):
            self.clock.return_value = STAMP + timedelta(minutes=offset)
            self.assertEqual(c.capture("mlb", "once")["state"], state)
        self.assertEqual(self.fetch.call_count, 4)
        self.assertNotIn(KEY.encode(), c.DB.read_bytes())

    def test_unrecoverable_slot(self):
        self.fetch.side_effect = [PROBE, TimeoutError(KEY)]
        self.assertEqual(c.capture("mlb", "once")["state"], "network_error")
        self.assertEqual(c.capture("mlb", "once")["state"], "duplicate")
        self.assertNotIn(KEY.encode(), c.DB.read_bytes())
        self.assertEqual(c.status()["mlb"]["slots_left"], 99)

    def test_credential_echo(self):
        self.fetch.side_effect = [PROBE, (200, QUOTA, KEY.encode())]
        self.assertEqual(c.capture("mlb", "once")["state"], "credential_echo")
        self.assertNotIn(KEY.encode(), c.DB.read_bytes())

    def test_rejects_bad_data_retains_raw(self):
        self.fetch.side_effect = [PROBE, (200, QUOTA, b"bad schema")]
        self.assertEqual(c.capture("mlb", "once")["state"], "schema_error")
        self.assertIn(b"bad schema", c.DB.read_bytes())

    def test_scheduling(self):
        self.assertEqual(c.status()["state"], "no_history")
        self.clock.return_value = STAMP + timedelta(minutes=2)
        self.assertEqual(c.capture("mlb", "tick")["state"], "not_due")
        self.clock.return_value = datetime(2026, 12, 11, 23, 5, tzinfo=UTC)
        self.fetch.return_value = (200, PROBE[1], b"[]")
        self.assertEqual(c.capture("mlb", "tick")["state"], "offseason")
        self.fetch.assert_called_once()
        with patch.dict(c.os.environ, {"ODDS_API_KEY": ""}):
            self.assertEqual(c.capture("nba", "once")["state"], "missing_or_invalid_key")
        self.fetch.assert_called_once()

    def test_gap_audit(self):
        self.fetch.side_effect = [PROBE, (200, QUOTA, json.dumps([game()]).encode())]
        c.capture("mlb", "tick")
        self.clock.return_value = STAMP + timedelta(minutes=7)
        result = c.status()["mlb"]
        self.assertEqual(result["missing_last_24h"], ["2026-07-11T22:05+00:00"])
        self.assertEqual(result["next_slot"], "2026-07-11T22:50+00:00")
        self.assertEqual(c.status()["nba"]["missing_last_24h"], [])

    def test_bad_pairs(self):
        def rejected(event):
            self.assertEqual(c.normalize([event], "mlb", STAMP)[0], [])

        for timestamp in ("2026-07-11T21:00:00Z", "2026-07-11T22:00:01Z", "2026-07-11"):
            event = game()
            event["bookmakers"][0]["markets"][0]["last_update"] = timestamp
            rejected(event)
        for price in (None, 1.0, float("nan"), float("inf"), -110):
            event = game()
            event["bookmakers"][0]["markets"][0]["outcomes"][0]["price"] = price
            rejected(event)
        event = game()
        event["bookmakers"][0]["markets"][0]["outcomes"].pop()
        rejected(event)
        event = game()
        event["bookmakers"] *= 2
        rejected(event)
        self.assertEqual(c.normalize([game(), game()], "mlb", STAMP)[0], [])
        rejected(dict(game(), commence_time=(STAMP + timedelta(minutes=1)).isoformat()))

    def test_header_only(self):
        with patch.object(c, "HTTPSConnection") as conn:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b"[]"
            response.getheader.side_effect = ["499", "1", "1"]
            self.assertEqual(self.transport("/v4/sports/", KEY), (200, QUOTA, b"[]"))
            conn.return_value.request.assert_called_once_with(
                "GET", "/v4/sports/", headers={"x-api-key": KEY})
