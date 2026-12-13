from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
from unittest.mock import patch

from sportsml import schedule as scheduler

DUE = datetime(2026, 7, 1, 22, tzinfo=UTC)
MARKER = "fabricatedKey"


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("ODDS_API_KEY", None)
        self.enterContext(patch.object(scheduler, "SECRET", root / "test-key"))
        self.enterContext(patch.object(scheduler.capture, "DB", root / "test.sqlite3"))
        self.now = self.enterContext(patch.object(scheduler.capture, "now", return_value=DUE))
        self.fetch = self.enterContext(patch.object(scheduler.capture, "fetch"))

    def test_render(self):
        os.environ["ODDS_API_KEY"] = MARKER
        raw = scheduler.plist("nba")
        self.assertNotIn(MARKER.encode(), raw)
        job = plistlib.loads(raw)
        self.assertEqual(job["ProgramArguments"], [
            sys.executable, "-B", "-m", "sportsml.schedule", "tick", "nba"])
        self.assertTrue(Path(job["WorkingDirectory"]).is_absolute())
        minutes = {row["Minute"] for row in job["StartCalendarInterval"]}
        for slot in scheduler.capture.SLOTS:
            self.assertIn(int(slot.split(":")[1]), minutes)
        self.assertNotIn("StandardOutPath", job)

    def test_idle(self):
        self.now.return_value = DUE + timedelta(minutes=2)
        with patch.object(scheduler, "file_key") as read, patch("builtins.print") as output:
            with patch.object(sys, "argv", ["schedule", "tick", "mlb"]):
                self.assertEqual(scheduler.main(), 0)
            read.assert_not_called()
            output.assert_not_called()
        self.fetch.assert_not_called()

    def test_file_access(self):
        path = scheduler.SECRET
        path.write_text(MARKER)
        path.chmod(0o644)
        self.assertEqual(scheduler.tick("nba"), "missing_or_unsafe_key_file")
        path.chmod(0o600)
        alias = path.with_name("symlink")
        alias.symlink_to(path)
        with patch.object(scheduler, "SECRET", alias):
            self.assertEqual(scheduler.tick("nba"), "missing_or_unsafe_key_file")
        self.fetch.assert_not_called()
        self.fetch.return_value = 401, {}, MARKER.encode()
        self.assertEqual(scheduler.tick("nba"), "http_error")
        self.fetch.assert_called_once_with("/v4/sports/", MARKER)
        self.assertNotIn("ODDS_API_KEY", os.environ)
        self.now.return_value = DUE + timedelta(minutes=5)
        with patch.object(scheduler, "file_key") as read:
            self.assertEqual(scheduler.tick("nba"), "paused")
            read.assert_not_called()
        self.assertEqual(self.fetch.call_count, 1)

    def test_quota_pause_and_recovery(self):
        os.environ["ODDS_API_KEY"] = MARKER
        self.fetch.return_value = 200, {}, b"[]"
        self.assertEqual(scheduler.tick("mlb"), "unexpected_quota")
        self.now.return_value = DUE + timedelta(minutes=5)
        self.assertEqual(scheduler.tick("mlb"), "paused")
        self.fetch.assert_called_once()
        self.fetch.return_value = 200, dict(last=0, used=0, remaining=500), b"[]"
        self.assertEqual(scheduler.capture.capture("mlb", "once")["state"], "offseason")
        self.now.return_value = DUE + timedelta(minutes=50)
        self.assertEqual(scheduler.tick("mlb"), "offseason")
        self.assertEqual(scheduler.tick("mlb"), "duplicate")
        self.assertEqual(self.fetch.call_count, 3)
        reserve = dict(state="reserve_reached", slot=DUE.isoformat())
        self.assertTrue(scheduler.paused(reserve, "2026-07"))
        self.assertFalse(scheduler.paused(reserve, "2026-08"))
