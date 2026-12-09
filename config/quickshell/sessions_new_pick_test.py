#!/usr/bin/env python3
"""The new-session panel's keyboard pick (SessionsNewPick.js, under Node), #4761: the pick is kept by task number, so
a list change between ↓ and Enter (a task above it done or added elsewhere, the 5 s poll) still starts the highlighted
task, and a task that's gone leaves nothing picked rather than another one."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

PICK = Path(__file__).resolve().parent / "SessionsNewPick.js"
NODE = shutil.which("node")

RUN = """
const fs = require("fs")
const src = fs.readFileSync(process.argv[1], "utf8").replace(".pragma library", "")
const P = new Function(src + "; return { index, at, move }")()
const calls = JSON.parse(fs.readFileSync(0, "utf8"))
console.log(JSON.stringify(calls.map(([f, ...a]) => P[f](...a))))
"""


def tasks(*numbers):
    return [{"number": n, "title": "t%d" % n} for n in numbers]


@unittest.skipUnless(NODE, "needs node")
class Pick(unittest.TestCase):
    def call(self, *calls):
        p = subprocess.run([NODE, "-e", RUN, str(PICK)], input=json.dumps(calls), capture_output=True, text=True,
                           timeout=30, check=True)
        return json.loads(p.stdout)

    def test_list_change_keeps_the_highlighted_task(self):
        before = tasks(10, 20, 30)
        # ↓ ↓ picks #20; then #10 is done elsewhere, and a new #5 comes first
        picked = self.call(["move", None, before, 1])[0]
        picked = self.call(["move", picked, before, 1])[0]
        self.assertEqual(picked, 20)
        self.assertEqual(self.call(["index", picked, tasks(20, 30)], ["index", picked, tasks(5, 10, 20, 30)]), [0, 2])

    def test_gone_task_picks_nothing(self):
        self.assertEqual(self.call(["index", 20, tasks(10, 30)]), [-1])
        # ↓ from nothing starts at the top again
        self.assertEqual(self.call(["move", 20, tasks(10, 30), 1]), [10])

    def test_new_session_and_wrapping(self):
        t = tasks(1, 2)
        self.assertEqual(self.call(["move", 2, t, 1], ["move", "new", t, 1], ["move", None, t, -1], ["move", 1, t, -1],
                                   ["index", "new", t], ["index", None, t]),
                         ["new", 1, "new", "new", 2, -1])


if __name__ == "__main__":
    unittest.main()
