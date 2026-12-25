#!/usr/bin/env python3
"""Where the thread list stands after it is read again, and which read counts (place.js, #4714): run it with
`.github/ci/check.py --test plugins/mail/app/listplace_test.py`. place.js is QML's JavaScript, so it runs in Quickshell
(offscreen) and its answers are read back here. acting_test.py goes through the same in the app itself."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Place
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const row = s => s.split("").map(x => ({ thread: x }))
            const settle = (was, at, picked, now) => {
                const r = Place.settle(row(was), at, picked.split(""), row(now))
                return [r.index, r.found, r.picked.join("")]
            }
            const merge = kinds => kinds.reduce((w, k, i) => Place.merge(w, { kind: Place[k], nr: i }), null).nr
            const without = (list, hidden, q) => Place.without(row(list), hidden, q).map(t => t.thread).join("")
            console.warn("RESULT " + JSON.stringify(%s.map(c => eval(c[0]).apply(null, c[1]))))
            Qt.quit()
        }
    }
}
"""

GONE = [{"thread": "b", "query": "inbox"}]
# (function, arguments, answer). settle: [index, found, picked], threads as letters
CASES = {
    "same list": ("settle", ["abcd", 2, "", "abcd"], [2, True, ""]),
    "new mail on top: the same thread": ("settle", ["abcd", 2, "", "xyabcd"], [4, True, ""]),
    "a thread above gone": ("settle", ["abcd", 2, "", "acd"], [1, True, ""]),
    "the open one gone: the next": ("settle", ["abcd", 1, "", "acd"], [1, False, ""]),
    "gone, with new mail on top: still the next": ("settle", ["abcd", 1, "", "xyacd"], [3, False, ""]),
    "it and the next gone": ("settle", ["abcd", 1, "", "ad"], [1, False, ""]),
    "the last gone: the one before": ("settle", ["abcd", 3, "", "xabc"], [3, False, ""]),
    "all gone": ("settle", ["ab", 1, "", ""], [-1, False, ""]),
    "all others now": ("settle", ["ab", 1, "", "xyz"], [1, False, ""]),
    "an empty list gets mail": ("settle", ["", -1, "", "x"], [0, False, ""]),
    "empty stays empty": ("settle", ["", -1, "", ""], [-1, False, ""]),
    "one picked stays picked": ("settle", ["abcd", 3, "c", "xabcd"], [4, True, "c"]),
    "picked ones that went are left out": ("settle", ["abcd", 3, "abc", "bd"], [1, True, "b"]),
    "the picked one gone": ("settle", ["abcd", 3, "c", "abd"], [2, True, ""]),
    # merge: which of the asked is carried out by the newest read
    "the last of the same kind": ("merge", [["KEEP", "KEEP"]], 1),
    "a folder, then the timer": ("merge", [["TURN", "KEEP", "KEEP"]], 0),
    "two folders": ("merge", [["TURN", "KEEP", "TURN"]], 2),
    "the timer, then a folder": ("merge", [["KEEP", "TURN"]], 1),
    "a thread looked for, then the timer": ("merge", [["REJOIN", "KEEP"]], 0),
    "a thread looked for after another folder was picked": ("merge", [["TURN", "REJOIN"]], 0),
    "on its way out": ("without", ["abc", GONE, "inbox"], "ac"),
    "where it goes": ("without", ["abc", GONE, "trash"], "abc"),
}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Place(unittest.TestCase):
    def test_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "place.js").as_uri(), json.dumps([c[:2] for c in CASES.values()])))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\[.*\])", log)
        self.assertTrue(found, "place.js didn't run:\n" + log)
        for (name, case), got in zip(CASES.items(), json.loads(found.group(1)), strict=True):
            with self.subTest(name):
                self.assertEqual(got, case[2])


if __name__ == "__main__":
    unittest.main()
