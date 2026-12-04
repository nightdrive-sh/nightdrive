#!/usr/bin/env python3
"""How long ago, as Inbox's and Notes' lists show it (Dates.js age, Regional.age, #4404): "now", minutes, hours through
today and the last 12 hours, then relative()'s Yesterday, weekday and day; a time a little ahead is "now".

Dates.js is QML's JavaScript, so it runs in Quickshell (offscreen), as listedit_test.py runs ListEdit.js."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# The region's time and day patterns (regions.json's Finnish ones), so relative()'s answers are known here
REGION = {"time": "H:mm", "day": "d.M.", "short": "d.M.yyyy", "weekStart": 1}

RUNNER = """
import QtQuick
import Quickshell
import "%s" as D
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const region = %s, out = {}
            for (const [name, c] of Object.entries(%s))
                out[name] = D.age(new Date(c.at), region, new Date(c.now))
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

# name: (when it happened, now, what the list says); local times, as the apps' Date objects are
CASES = {
    "just_now": ("2026-12-04T09:00:30", "2026-12-04T09:01:00", "now"),
    "ahead": ("2026-12-04T09:02:00", "2026-12-04T09:01:00", "now"),
    "minutes": ("2026-12-04T08:55:00", "2026-12-04T09:01:00", "6 min"),
    "under_an_hour": ("2026-12-04T08:01:30", "2026-12-04T09:01:00", "59 min"),
    "hours": ("2026-12-04T06:00:00", "2026-12-04T09:01:00", "3 h"),
    "this_morning_late": ("2026-12-04T00:10:00", "2026-12-04T23:50:00", "23 h"),
    "last_night": ("2026-12-03T23:50:00", "2026-12-04T00:50:00", "1 h"),
    "yesterday": ("2026-12-03T08:00:00", "2026-12-04T09:01:00", "Yesterday"),
    "weekday": ("2026-12-01T08:00:00", "2026-12-04T09:01:00", "Tue"),
    "this_year": ("2026-11-17T08:00:00", "2026-12-04T09:01:00", "17.11."),
    "last_year": ("2025-10-28T08:00:00", "2026-12-04T09:01:00", "28.10.2025"),
}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Age(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases = {name: {"at": at, "now": now} for name, (at, now, _) in CASES.items()}
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "Dates.js").as_uri(), json.dumps(REGION), json.dumps(cases)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("Dates.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_cases(self):
        for name, (_, _, said) in CASES.items():
            with self.subTest(name):
                self.assertEqual(self.out[name], said)


if __name__ == "__main__":
    unittest.main()
