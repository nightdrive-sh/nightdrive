#!/usr/bin/env python3
"""Today's events for the home's Today tile (calendarview.py, #4284), with a fake `calendar` command in a throwaway
home: the days it asks, the fields and the cut (no notes, no uid, meeting as {url, service}), the answer kept until a
change, a sync or the day, {installed: false} without the plugin, a failing command's 500, and the demo.

    .github/ci/check.py --test config/companion/lib/calendarview_test.py
"""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="calendarview-test-"))
os.environ["XDG_STATE_HOME"] = str(TMP / "state")
os.environ["XDG_CACHE_HOME"] = str(TMP / "cache")
sys.path.insert(0, str(HERE))
import calendarview  # noqa: E402
import calendarview_demo  # noqa: E402

EVENTS = [
    {"uid": "a", "calendar": "icloud/x", "title": "Stand-up", "start": "2026-12-03T09:00", "end": "2026-12-03T09:15",
     "all_day": False, "location": "", "notes": "secret notes", "url": "https://meet.google.com/abc",
     "recurring": True, "recurring_symbol": "⟳", "meeting": {"url": "https://meet.google.com/abc",
                                                             "service": "Google Meet"},
     "calendar_name": "Work", "color": "#4C8BF5", "reminder": 10, "repeat": {"every": "week"}},
    {"uid": "b", "calendar": "icloud/y", "title": "Holiday", "start": "2026-12-04", "end": "2026-12-04",
     "all_day": True, "location": "Lapland", "notes": "", "url": "", "recurring": False, "meeting": None,
     "calendar_name": "Family", "color": "#E6C800", "reminder": None},
]
FAKE = """#!/bin/sh
echo "$@" >> "{log}"
[ -f "{fail}" ] && {{ echo "khal broke" >&2; exit 1; }}
cat "{out}"
"""


class View(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(dir=TMP))
        self.log, self.fail, self.out = self.dir / "log", self.dir / "fail", self.dir / "out.json"
        self.out.write_text(json.dumps({"from": "x", "to": "y", "count": 2, "events": EVENTS}))
        cmd = self.dir / "calendar"
        cmd.write_text(FAKE.format(log=self.log, fail=self.fail, out=self.out))
        cmd.chmod(0o755)
        self.plugins = self.dir / "plugins"
        self.plugins.write_text("deck\ncalendar\n")
        self.synced = self.dir / "before-sync.json"
        self.view = calendarview.Computer(self.plugins, cmd, self.synced, listen=False)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_fields_and_cut(self):
        got = self.view.today()
        today = dt.date.today()
        self.assertEqual((got["installed"], got["from"], got["to"]),
                         (True, today.isoformat(), (today + dt.timedelta(days=2)).isoformat()))
        self.assertEqual(self.calls(), [f"events {got['from']} {got['to']} --json"])
        first, second = got["events"]
        self.assertEqual(set(first), set(calendarview.KEYS))
        self.assertNotIn("secret notes", json.dumps(got))
        self.assertEqual(first["meeting"], {"url": "https://meet.google.com/abc", "service": "Google Meet"})
        self.assertEqual((first["title"], first["start"], first["end"], first["all_day"], first["calendar_name"],
                          first["color"]), ("Stand-up", "2026-12-03T09:00", "2026-12-03T09:15", False, "Work", "#4C8BF5"))
        self.assertEqual((second["all_day"], second["location"], second["meeting"]), (True, "Lapland", None))

    def test_kept_until_a_change_a_sync_or_the_day(self):
        self.view.today()
        self.view.today()
        self.assertEqual(len(self.calls()), 1)
        self.view.changed()                     # a calendar.event.* heard on the bus
        self.view.today()
        self.assertEqual(len(self.calls()), 2)
        self.synced.write_text("{}")            # a sync ended
        self.view.today()
        self.assertEqual(len(self.calls()), 3)
        tomorrow = dt.date.today() + dt.timedelta(days=1)
        with mock.patch.object(calendarview.dt, "date", wraps=dt.date) as date:
            date.today.return_value = tomorrow
            self.assertEqual(self.view.today()["from"], tomorrow.isoformat())
        self.assertEqual(len(self.calls()), 4)
        with mock.patch.object(calendarview.time, "monotonic", return_value=1e12):   # MAX_AGE passed
            self.view.today()
        self.assertEqual(len(self.calls()), 5)

    def test_no_plugin(self):
        self.plugins.write_text("deck\n")
        self.assertEqual(calendarview.get(self.view, ["today"]), (200, {"installed": False}))
        self.plugins.unlink()
        self.assertEqual(self.view.today(), {"installed": False})
        self.assertEqual(self.calls(), [])

    def test_errors(self):
        self.fail.write_text("")
        status, body = calendarview.get(self.view, ["today"])
        self.assertEqual(status, 500)
        self.assertIn("khal broke", body["error"])
        self.assertEqual(calendarview.get(self.view, ["week"])[0], 404)

    def test_an_odd_answer_is_a_500(self):
        for odd in ([], {"events": "x"}, 5):
            self.out.write_text(json.dumps(odd))
            self.view.changed()
            self.assertEqual(calendarview.get(self.view, ["today"])[0], 500, odd)
        self.out.write_text(json.dumps({"events": [EVENTS[0], "x", None]}))
        self.view.changed()
        self.assertEqual([e["title"] for e in calendarview.get(self.view, ["today"])[1]["events"]], ["Stand-up"])

    def test_no_bus_without_runtime_dir(self):
        # The listener finds the bus only through XDG_RUNTIME_DIR (#3816): without it, nothing is reached
        with mock.patch.dict(os.environ), mock.patch.object(calendarview.follow.time, "sleep", side_effect=SystemExit):
            os.environ.pop("XDG_RUNTIME_DIR", None)
            with mock.patch.object(calendarview.follow.socket.socket, "connect") as connect:
                with self.assertRaises(SystemExit):
                    self.view._follow()
                connect.assert_not_called()
        self.assertFalse(self.view.heard)

    def test_demo(self):
        got = calendarview_demo.Demo().today()
        self.assertTrue(got["installed"])
        self.assertTrue(got["events"])
        today = dt.date.today().isoformat()
        self.assertTrue(any(e["start"].startswith(today) for e in got["events"]))
        for e in got["events"]:
            self.assertEqual(set(e), set(calendarview.KEYS))


if __name__ == "__main__":
    unittest.main()
