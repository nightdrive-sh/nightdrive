#!/usr/bin/env python3
"""The editor's start and end over a daylight-saving change (Form.js, #4740): run with `.github/ci/check.py --test
plugins/calendar/app/form_test.py`. Leaving Starts writes the end again as later(start, duration), the duration
between(start, end) as the event was opened, so the two must agree on the wall clock: in local time an all-day
28.–30.3.2026 in Helsinki came back as 28.–29.3., and 22:00–10:00 over the night as 22:00–09:00.

Form.js is QML's JavaScript, so it runs in Quickshell (offscreen), once in each time zone, as links_test.py does."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ZONES = ("Europe/Helsinki", "America/New_York")

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Form
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const out = []
            for (const c of %s) {
                const m = Form.between(c[0], c[1], c[2], c[3])
                out.push({ case: c, minutes: m, back: Form.later(c[0], c[1], m) })
            }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

# (start day, start time, end day, end time): across each zone's spring and autumn change, all day ("00:00") and timed,
# and the hour that is skipped or repeated itself
CASES = [
    ["2026-03-28", "00:00", "2026-03-30", "00:00"],   # Helsinki springs forward on the 29th
    ["2026-03-28", "22:00", "2026-03-29", "10:00"],
    ["2026-03-29", "02:30", "2026-03-29", "04:30"],
    ["2026-10-24", "00:00", "2026-10-26", "00:00"],   # and falls back on the 25th
    ["2026-10-24", "22:00", "2026-10-25", "10:00"],
    ["2026-03-07", "00:00", "2026-03-09", "00:00"],   # New York springs forward on 8.3
    ["2026-03-07", "23:00", "2026-03-08", "09:00"],
    ["2026-03-08", "01:30", "2026-03-08", "03:30"],
    ["2026-10-31", "00:00", "2026-11-02", "00:00"],   # and falls back on 1.11
    ["2026-10-31", "23:00", "2026-11-01", "09:00"],
    ["2026-11-01", "00:30", "2026-11-01", "01:30"],
    ["2026-12-31", "23:30", "2027-01-01", "00:30"],   # an ordinary night over the year's end
]
# The wall clock's minutes, whatever the zone
EXPECTED = [2880, 720, 120, 2880, 720, 2880, 600, 120, 2880, 600, 60, 60]


def run(zone):
    with tempfile.TemporaryDirectory() as tmp:
        shell = Path(tmp) / "shell.qml"
        shell.write_text(RUNNER % ((HERE / "Form.js").as_uri(), json.dumps(CASES)))
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", TZ=zone)
        done = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
    log = done.stdout + done.stderr
    found = re.search(r"RESULT (\[.*\])", log)
    if not found:
        raise AssertionError("Form.js didn't run:\n" + log)
    return json.loads(found.group(1))


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class OverDaylightSaving(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = {zone: run(zone) for zone in ZONES}

    def test_later_gives_back_the_end(self):
        for zone, rows in self.out.items():
            for r in rows:
                with self.subTest(zone=zone, case=r["case"]):
                    self.assertEqual(r["back"], r["case"][2:])

    def test_between_is_the_wall_clock(self):
        for zone, rows in self.out.items():
            with self.subTest(zone=zone):
                self.assertEqual([r["minutes"] for r in rows], EXPECTED)


if __name__ == "__main__":
    unittest.main()
