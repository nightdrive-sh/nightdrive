#!/usr/bin/env python3
"""A row's state in the kit's lists (AppRow, #4949): a marked (checked) row has the theme's bar, and while rows are
marked the keys' row that isn't one is only outlined while the keys are in use (#4957), never filled as if marked. In Files a range was marked with
shift-click, then Ctrl-click unmarked its first row and moved the cursor there: its sel fill looked like a mark.
With nothing marked the cursor keeps its plain fill. The marks count in and out as rows are made and let go.

Real AppRows in a Quickshell window, offscreen, the answers back as JSON. Run it with
`.github/ci/check.py --test config/quickshell/kit/rowstate_test.py`."""

# verify-scans: plugins/*/app/**/*.qml
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
THEME = HERE.parent / "Theme.qml"

RUNNER = """
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 300; implicitHeight: 200
        AppLook { id: look; pointerAway: true }     // an offscreen pointer at 0,0 would hover row 0
        property var marks: ({})
        property int cur: 0
        ListView {
            id: list; anchors.fill: parent; model: 8
            // AppRow's required c makes the delegate take its index as required too
            delegate: AppRow { required property int index; c: look; height: 20; selected: index === win.cur; checked: win.marks[index] === true }
        }
        function row(i) {
            const r = list.itemAtIndex(i)
            return { fill: String(r.color), line: r.border.color.a > 0 ? String(r.border.color) : "", cursorOnly: r.cursorOnly }
        }
        Timer {
            running: true; interval: 300
            onTriggered: { try { go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) })) } Qt.quit() }
            function go() {
                const out = { sel: String(look.sel), checked: String(look.checked), picked: String(look.checkedPicked),
                              cursorLine: String(look.cursorLine) }
                out.plain = win.row(0)
                // Shift-click marks 0–3, the cursor on 3
                win.marks = { 0: true, 1: true, 2: true, 3: true }; win.cur = 3
                out.count = look.checkedRows
                out.markedRow = win.row(1); out.markedCursor = win.row(3)
                // Ctrl-click unmarks 0 and puts the cursor there
                win.marks = { 1: true, 2: true, 3: true }; win.cur = 0
                out.afterCount = look.checkedRows
                // With the mouse (keyboard off) it has no outline at all, as :focus-visible (#4957); the keys bring it
                out.unmarkedMouse = win.row(0)
                look.keyboard = true
                out.unmarked = win.row(0)
                look.keyboard = false
                // The keys in the list: their 2 px frame wins over the line
                look.keyboard = true
                const r = list.itemAtIndex(0); r.active = true
                out.keysWidth = r.border.width; out.keysLine = String(r.border.color)
                look.keyboard = false; r.active = false
                // All unmarked: the cursor has its plain fill again
                win.marks = {}
                out.cleared = win.row(0); out.clearedCount = look.checkedRows
                // A marked row let go of (the model gone) counts out
                win.marks = { 5: true }
                out.beforeDrop = look.checkedRows
                list.model = 0
                out.afterDrop = look.checkedRows
                console.warn("RESULT " + JSON.stringify(out))
            }
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class RowState(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            # As an app has it: the kit beside the shell, Theme.qml (AppLook's colours) in its root
            (Path(tmp) / "kit").symlink_to(HERE)
            (Path(tmp) / "Theme.qml").symlink_to(THEME)
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("Quickshell gave no result:\n" + log)
        cls.r = json.loads(found.group(1))

    def test_cursor_without_marks_is_filled(self):
        self.assertEqual(self.r["plain"], {"fill": self.r["sel"], "line": "", "cursorOnly": False})

    def test_marked_rows_have_the_bar(self):
        self.assertEqual(self.r["count"], 4)
        self.assertEqual(self.r["markedRow"]["fill"], self.r["checked"])
        self.assertEqual(self.r["markedCursor"]["fill"], self.r["picked"])
        self.assertFalse(self.r["markedCursor"]["cursorOnly"])

    def test_unmarked_cursor_is_only_outlined(self):
        u = self.r["unmarked"]
        self.assertEqual(self.r["afterCount"], 3)
        self.assertTrue(u["cursorOnly"])
        self.assertNotIn(u["fill"], (self.r["sel"], self.r["checked"], self.r["picked"]))
        self.assertEqual(u["line"], self.r["cursorLine"])

    def test_unmarked_cursor_has_no_outline_with_the_mouse(self):
        m = self.r["unmarkedMouse"]
        self.assertEqual(m["line"], "")
        self.assertNotIn(m["fill"], (self.r["sel"], self.r["checked"], self.r["picked"]))

    def test_keys_frame_wins(self):
        self.assertEqual(self.r["keysWidth"], 2)
        self.assertNotEqual(self.r["keysLine"], self.r["cursorLine"])

    def test_no_marks_left_fill_comes_back(self):
        self.assertEqual(self.r["clearedCount"], 0)
        self.assertEqual(self.r["cleared"]["fill"], self.r["sel"])
        self.assertEqual(self.r["cleared"]["line"], "")

    def test_rows_let_go_count_out(self):
        self.assertEqual(self.r["beforeDrop"], 1)
        self.assertEqual(self.r["afterDrop"], 0)


class AppsTakeTheRule(unittest.TestCase):
    def test_no_row_colours_of_its_own(self):
        # A row that worked out its own colour from c.checked and c.sel (Files' rows and tiles did) missed the cursor's
        # outline beside marks: they take AppRow's fill and line, or AppLook.rowFill and rowLine
        root = HERE.parents[2]
        own = [f"{p.relative_to(root)}:{n}" for p in sorted(root.glob("plugins/*/app/**/*.qml"))
               for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
               if re.search(r"\bc\.checked(Picked)?\b", line)]
        self.assertEqual(own, [], "\n" + "\n".join(own))


if __name__ == "__main__":
    unittest.main()
