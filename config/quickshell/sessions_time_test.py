#!/usr/bin/env python3
"""The bottom bar's session times (SessionsTime.js, under Node), #5500: no time before 30 minutes, the time from then
on, and orange (stuck) only for a working turn past an hour."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

TIMES = Path(__file__).resolve().parent / "SessionsTime.js"
NODE = shutil.which("node")

RUN = """
const fs = require("fs")
const src = fs.readFileSync(process.argv[1], "utf8").replace(".pragma library", "")
const T = new Function(src + "; return { age, stuck, away }")()
const calls = JSON.parse(fs.readFileSync(0, "utf8"))
console.log(JSON.stringify(calls.map(([f, ...a]) => T[f](...a))))
"""

NOW = 1_800_000_000


@unittest.skipUnless(NODE, "needs node")
class Times(unittest.TestCase):
    def call(self, *calls):
        p = subprocess.run([NODE, "-e", RUN, str(TIMES)], input=json.dumps(calls), capture_output=True, text=True,
                           timeout=30, check=True)
        return json.loads(p.stdout)

    def ago(self, minutes):
        return NOW - minutes * 60

    def test_time_shows_from_half_an_hour(self):
        out = self.call(*[["age", self.ago(m), NOW] for m in (5, 20, 29.9, 30, 35, 65, 120)])
        self.assertEqual(out, ["", "", "", "30 min", "35 min", "1 h 5 min", "2 h"])

    def test_unknown_start_shows_nothing(self):
        self.assertEqual(self.call(["age", 0, NOW]), [""])

    def test_orange_only_past_an_hour_of_work(self):
        out = self.call(*[["stuck", True, False, self.ago(m), NOW] for m in (11, 35, 59.9, 60, 65)])
        self.assertEqual(out, [False, False, False, True, True])

    def test_away(self):
        def hints(locked, idle, minutes=0):
            return f"LockedHint={locked}\nIdleHint={idle}\nIdleSinceHint={self.ago(minutes) * 1_000_000}\n"
        out = self.call(*[["away", h, NOW, 300] for h in
                          (hints("yes", "no"), hints("no", "no", 90), hints("no", "yes", 3.9), hints("no", "yes", 4), "")])
        # Idle since four minutes: the hint comes a minute after the last input. Nothing from logind: here
        self.assertEqual(out, [True, False, False, True, False])

    def test_waiting_for_you_is_never_orange(self):
        # asking (a question, a permission) or not working (waits for your next prompt): not stuck however long
        self.assertEqual(self.call(["stuck", True, True, self.ago(90), NOW], ["stuck", False, False, self.ago(90), NOW],
                                   ["stuck", True, False, 0, NOW]), [False, False, False])


if __name__ == "__main__":
    unittest.main()
