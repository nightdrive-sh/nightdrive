#!/usr/bin/env python3
"""The drop cap beside a short first paragraph (#5410): the paragraph after runs on around the cap (Flow.capFlow), or,
when it isn't a paragraph, the cap's paragraph is padded to the cap's height so it starts under it; Paginate.js starts
the cap's paragraph only where the cap fits (keep) and keeps the lines beside the cap in its column (stay).

Flow.js and Paginate.js are QML's JavaScript, so they run in Quickshell (offscreen) and their answers are read back."""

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
import "%s" as Flow
import "%s" as Pager
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const p = h => ({ t: "p", h: h || "text" })
            const flows = {
                twoLines: Flow.capFlow([p(), p(), p()], 0, 2),
                oneLine: Flow.capFlow([p(), p()], 0, 1),
                threeLines: Flow.capFlow([p(), p()], 0, 3),
                heading: Flow.capFlow([p(), { t: "h", h: "x" }], 0, 2),
                picture: Flow.capFlow([p(), { t: "img" }, p()], 0, 2),
                quote: Flow.capFlow([p(), { t: "q", h: "x" }], 0, 1),
                last: Flow.capFlow([p()], 0, 1),
                afterPicture: Flow.capFlow([{ t: "img" }, p(), p()], 1, 2),
                noCap: Flow.capFlow([p(), p()], -1, 1),
                capLines: Flow.CAP_LINES
            }
            const s = (lines, more) => Object.assign({ split: true, lines: lines, lineH: 10, before: 0 }, more || {})
            // Columns of ten lines, two to a page: a paragraph of 8 lines, then the cap's of 2
            const keep = Pager.paginate([s(8), s(2, { keep: 3 })], 2, 100, 100, 10)
            // A paragraph of 7, the cap's of 2 (3 lines free), then one beside the cap: its 1 line left stays there
            const stay = Pager.paginate([s(7), s(2, { keep: 3 }), s(5, { stay: 1 })], 2, 100, 100, 10)
            console.warn("RESULT " + JSON.stringify({ flows: flows, keep: keep, stay: stay }))
            Qt.quit()
        }
    }
}
"""


def where(pages, b):
    """(page, column, start, n, y) of each piece of block b."""
    return [(p, c, x["start"], x["n"], x["y"]) for p, page in enumerate(pages)
            for c, col in enumerate(page["cols"]) for x in col if x["b"] == b]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class DropCap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "Flow.js").as_uri(), (HERE / "Paginate.js").as_uri()))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("Flow.js and Paginate.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_the_next_paragraph_goes_beside_the_cap(self):
        f = self.out["flows"]
        self.assertEqual(f["capLines"], 3)
        self.assertEqual(f["twoLines"], {"pad": 0, "wrap": 1, "lines": 1})
        self.assertEqual(f["oneLine"], {"pad": 0, "wrap": 1, "lines": 2})

    def test_a_long_enough_paragraph_needs_nothing(self):
        f = self.out["flows"]
        self.assertEqual(f["threeLines"], {"pad": 0, "wrap": -1, "lines": 0})
        self.assertEqual(f["noCap"], {"pad": 0, "wrap": -1, "lines": 0})

    def test_anything_else_starts_under_the_cap(self):
        f = self.out["flows"]
        for name in ("heading", "picture", "quote", "last"):
            self.assertEqual(f[name], {"pad": 3, "wrap": -1, "lines": 0}, name)

    def test_the_cap_after_a_picture(self):
        self.assertEqual(self.out["flows"]["afterPicture"], {"pad": 0, "wrap": 2, "lines": 1})

    def test_the_cap_starts_only_where_it_fits(self):
        # Two lines were free at the first column's foot: the cap's three would hang out of it
        self.assertEqual(where(self.out["keep"], 1), [(0, 1, 0, 2, 0)])

    def test_the_lines_beside_the_cap_stay_with_it(self):
        pages = self.out["stay"]
        self.assertEqual(where(pages, 1), [(0, 0, 0, 2, 70)])
        # Its first line at the column's foot, beside the cap, though a single line there would move on otherwise
        self.assertEqual(where(pages, 2)[0], (0, 0, 0, 1, 90))


if __name__ == "__main__":
    unittest.main()
