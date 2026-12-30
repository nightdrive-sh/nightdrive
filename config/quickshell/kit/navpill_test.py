#!/usr/bin/env python3
"""A sidebar row's count on a pill (AppNavRow.countPill, #6353): only where asked for and never at 0, its figures on the
same right edge as the other rows' counts, inside the row, and a long name cut before it. In a Quickshell window, offscreen.
Run it with `.github/ci/check.py --test config/quickshell/kit/navpill_test.py`."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESKTOP = HERE.parent

RUNNER = """
import QtQuick
import QtQuick.Layouts
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 200; implicitHeight: 400
        AppLook { id: look }
        ColumnLayout {
            width: 200
            AppNavRow { id: plain; c: look; label: "Today"; count: "3" }
            AppNavRow { id: one; c: look; label: "Needs you, a name too long for it"; count: "3"; countPill: true }
            AppNavRow { id: many; c: look; label: "Needs you"; count: "128"; countPill: true; selected: true }
            AppNavRow { id: zero; c: look; label: "Needs you"; count: "0"; countPill: true }
            AppNavRow { id: none; c: look; label: "Needs you"; count: ""; countPill: true }
        }
        function measure(row) {
            const kids = Array.from(row.children), texts = kids.filter(k => k.text !== undefined)
            const figures = texts[texts.length - 1], name = texts[1]
            const pill = kids.find(k => k !== figures && k.radius !== undefined)
            return { edge: row.width - figures.x - figures.width, shown: pill.visible, left: pill.x, width: pill.width,
                     right: row.width - pill.x - pill.width, high: pill.height, off: pill.y + pill.height / 2 - figures.y - figures.height / 2, row: row.height, left_pad: figures.x - pill.x, nameEnd: name.x + name.width }
        }
        Timer {
            running: true; interval: 300
            onTriggered: {
                try { console.warn("RESULT " + JSON.stringify([plain, one, many, zero, none].map(r => win.measure(r)))) }
                catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) })) }
                Qt.quit()
            }
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class NavPill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("kit", "Theme.qml", "Icons.qml", "TouchScroll.qml"):
                (Path(tmp) / name).symlink_to(DESKTOP / name)
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=40)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT ([\[{].*[\]}])", log)
        if not found:
            raise AssertionError("Quickshell gave no result:\n" + log)
        rows = json.loads(found.group(1))
        if isinstance(rows, dict):
            raise AssertionError(rows["error"])
        cls.plain, cls.one, cls.many, cls.zero, cls.none = rows

    def test_only_where_asked_for_and_never_at_zero(self):
        self.assertEqual([r["shown"] for r in (self.plain, self.one, self.many, self.zero, self.none)],
                         [False, True, True, False, False])

    def test_the_figures_stay_on_the_other_counts_edge(self):
        for row in (self.one, self.many):
            self.assertAlmostEqual(row["edge"], self.plain["edge"], delta=0.5)

    def test_the_pill_is_inside_the_row(self):
        for row in (self.one, self.many):
            self.assertGreater(row["right"], 0)
            self.assertLess(row["high"], row["row"])
            self.assertGreater(row["width"], row["high"] * 1.25)        # a pill for one figure too, not a circle

    def test_the_figures_are_in_its_middle(self):
        for row in (self.one, self.many):
            self.assertAlmostEqual(row["off"], -0.5, delta=0.1)     # the line half a pixel down, its figures in the middle
            self.assertAlmostEqual(row["edge"] - row["right"], row["left_pad"], delta=0.1)

    def test_a_long_name_is_cut_before_it(self):
        self.assertLessEqual(self.one["nameEnd"], self.one["left"])


if __name__ == "__main__":
    unittest.main()
