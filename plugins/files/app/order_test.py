#!/usr/bin/env python3
"""Files' list order (Format.order, #4867): `.github/ci/check.py --test plugins/files/app/order_test.py`.
Folders first, names in the order people count ("img2" before "img10", case left aside), the fields (modified, size,
type) with the name breaking ties, and reversed. And in time whatever order the rows come in: QML's Array.sort took
~n²/12 comparisons for a sorted list with a few rows after it, which is the folder model's order once files come into
a folder already read, and 17 000 rows froze the window for two minutes.

The .js is QML's JavaScript, so it runs in Quickshell (offscreen), as settle_test.py does."""

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

JS = Path(__file__).resolve().parent / "Format.js"

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Format
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const out = { order: {}, ms: {} }
            for (const [name, c] of Object.entries(%s)) {
                const rows = c.rows.map(r => ({ name: r[0], dir: r[1], size: r[2], modified: new Date(r[3]) }))
                out.order[name] = Format.order(rows, c.by, c.reversed).map(r => r.name)
            }
            // A folder of %d read, then %d more come in: the model's rows are the first in order, the rest after
            const name = i => "f-" + String(i).padStart(5, "0") + "-" + "x".repeat(112)
            const big = []
            for (let i = 0; i < %d; i++) big.push({ name: name(2 * i), dir: false, size: 0, modified: new Date(0) })
            for (let i = 0; i < %d; i++) big.push({ name: name(2 * i + 1), dir: false, size: 0, modified: new Date(0) })
            for (const by of ["name", "modified"]) {
                const t = Date.now()
                const got = Format.order(big, by, false)
                out.ms[by] = Date.now() - t
                out.ms[by + "_ok"] = got.every((r, i) => i === 0 || got[i - 1].name < r.name)
            }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

BIG, ADDED = 12000, 5
# Old code: ~n²/12 = 12M comparisons at ~5 µs, about a minute. Now well under a second; the margin is for a slow CI.
LIMIT_MS = 5000

T1, T2, T3 = "2026-01-01T00:00:00Z", "2026-06-01T00:00:00Z", "2026-12-01T00:00:00Z"


def rows(*names, dirs=()):
    return [[n, n in dirs, 0, T1] for n in names]


CASES = {
    "counted": {"by": "name", "rows": rows("img10.png", "img2.png", "img1.png", "Img3.png", "a", "B", "c")},
    "folders_first": {"by": "name", "rows": rows("b", "a", "Zdir", "adir", dirs=("Zdir", "adir"))},
    "reversed": {"by": "name", "reversed": True, "rows": rows("a2", "a10", "a1", "d", dirs=("d",))},
    "zeros": {"by": "name", "rows": rows("x007", "x7", "x06", "x8")},
    "modified": {"by": "modified", "rows": [["old", False, 0, T1], ["new", False, 0, T3], ["mid", False, 0, T2],
                                            ["b-tie", False, 0, T2]]},
    "size": {"by": "size", "rows": [["s", False, 1, T1], ["l", False, 100, T1], ["m", False, 10, T1],
                                    ["dir", True, 0, T1], ["m2", False, 10, T1]]},
    "type": {"by": "type", "rows": rows("b.txt", "a.pdf", "c.PDF", "noext", "a.txt")},
    "empty": {"by": "name", "rows": []},
}


class Order(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % (JS.as_uri(), json.dumps(CASES), BIG, ADDED, BIG, ADDED))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("Format.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def order(self, name):
        return self.out["order"][name]

    def test_numbers_counted_and_case_left_aside(self):
        self.assertEqual(self.order("counted"), ["a", "B", "c", "img1.png", "img2.png", "Img3.png", "img10.png"])
        self.assertEqual(self.order("zeros"), ["x06", "x007", "x7", "x8"])

    def test_folders_first(self):
        self.assertEqual(self.order("folders_first"), ["adir", "Zdir", "a", "b"])

    def test_reversed_keeps_folders_first(self):
        self.assertEqual(self.order("reversed"), ["d", "a10", "a2", "a1"])

    def test_fields_with_the_name_breaking_ties(self):
        self.assertEqual(self.order("modified"), ["new", "b-tie", "mid", "old"])
        self.assertEqual(self.order("size"), ["dir", "l", "m", "m2", "s"])
        self.assertEqual(self.order("type"), ["noext", "a.pdf", "c.PDF", "a.txt", "b.txt"])
        self.assertEqual(self.order("empty"), [])

    def test_rows_come_in_order_in_time_whatever_their_order(self):
        for by in ("name", "modified"):
            self.assertTrue(self.out["ms"][by + "_ok"], by)
            self.assertLess(self.out["ms"][by], LIMIT_MS, by)


if __name__ == "__main__":
    unittest.main()
