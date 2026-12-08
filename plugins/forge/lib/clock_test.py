#!/usr/bin/env python3
"""When a print is to be ready (#4584): the times as typed, the quiet hours, and the window's Times.js giving the same as clock.py: `.github/ci/check.py --test plugins/forge/lib/clock_test.py`."""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clock  # noqa: E402

NIGHT = ["23:00", "07:00"]
# finish (local), the hours, and when it is offered for
CASES = [("2026-12-08T03:10", NIGHT, "2026-12-08T07:00"), ("2026-12-08T23:30", NIGHT, "2026-12-09T07:00"),
         ("2026-12-08T23:00", NIGHT, None), ("2026-12-08T23:01", NIGHT, "2026-12-09T07:00"), ("2026-12-08T07:00", NIGHT, None),
         ("2026-12-08T14:00", NIGHT, None), ("2026-12-08T14:00", ["12:00", "15:30"], "2026-12-08T15:30"),
         ("2026-12-08T16:00", ["12:00", "15:30"], None), ("2026-12-08T03:10", None, None),
         ("2026-03-29T01:00", NIGHT, "2026-03-29T07:00"), ("2026-10-25T01:00", NIGHT, "2026-10-25T07:00")]   # the clocks change
RUNNER = """
import QtQuick
import Quickshell
import "%s" as Times
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: { console.warn("RESULT " + JSON.stringify(%s.map(c => Times.morning(c[0], c[1])))); Qt.quit() }
    }
}
"""


def unix(text):
    return int(datetime.datetime.fromisoformat(text).timestamp()) if text else None


class Clock(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"TZ": "Europe/Helsinki"})
        env.start()
        self.addCleanup(time.tzset)
        self.addCleanup(env.stop)
        time.tzset()

    def test_times_as_typed(self):
        for text, want in (("7", "07:00"), ("730", "07:30"), ("7:30", "07:30"), ("07.30", "07:30"), ("7 pm", "19:00"),
                           ("12am", "00:00"), ("24", None), ("7:60", None), ("", None), ("seven", None)):
            self.assertEqual(clock.parse(text), want, text)

    def test_the_quiet_hours_as_typed(self):
        self.assertEqual([clock.parse_quiet(t) for t in ("23-7", "22:30 – 6", "off", "")], ["23:00-07:00", "22:30-06:00", "off", "off"])
        for text in ("23", "7-7", "23-25", "1-2-3"):
            with self.assertRaises(clock.TimeError):
                clock.parse_quiet(text)
        for setting, want in ((None, NIGHT), ("off", None), ("22:00-06:00", ["22:00", "06:00"]), ("nonsense", NIGHT)):
            with mock.patch.object(clock.printer, "settings", return_value={"quiet": setting}):
                self.assertEqual(clock.quiet(), want)

    def test_the_morning(self):
        for finish, hours, want in CASES:
            self.assertEqual(clock.morning(unix(finish), hours), unix(want), finish)

    def test_the_time_wanted(self):
        finish = unix("2026-12-08T07:20")
        self.assertEqual(clock.wanted("7", finish), unix("2026-12-09T07:00"))       # it can't be ready today at 7
        self.assertEqual(clock.wanted("7:20", finish), finish)
        self.assertEqual(clock.wanted(str(finish), 0), finish)
        with self.assertRaises(clock.TimeError):
            clock.wanted("soon", finish)

    @unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
    def test_the_window_gives_the_same(self):
        with tempfile.TemporaryDirectory() as tmp:
            shell = os.path.join(tmp, "shell.qml")
            with open(shell, "w", encoding="utf-8") as f:
                f.write(RUNNER % ("file://" + os.path.join(os.path.dirname(HERE), "app", "Times.js"),
                                  json.dumps([[unix(c[0]) * 1000, c[1]] for c in CASES])))
            r = subprocess.run(["qs", "-p", shell], env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "NO_COLOR": "1"},
                               capture_output=True, text=True, timeout=30)
        found = re.search(r"RESULT (\[.*\])", r.stdout + r.stderr)
        self.assertTrue(found, r.stdout + r.stderr)
        self.assertEqual(json.loads(found[1]), [(unix(c[2]) or 0) * 1000 for c in CASES])


if __name__ == "__main__":
    unittest.main()
