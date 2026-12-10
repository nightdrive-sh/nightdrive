#!/usr/bin/env python3
"""The cursor's outline as the web's :focus-visible (#4957): beside marked rows, the keys' row that isn't one is
outlined only while the keys are in use. Marked with the mouse, then a click elsewhere, it showed an outline that read
as one more mark. A key that moves (j) turns the keys' mode on, a press of the pointer anywhere in the window turns it
off, a click that doesn't move the mouse too (AppPointer's press), and the next j brings the outline back where the
cursor is. Marked rows keep their bar either way. Real keys and clicks (QtTest) in a Quickshell window, offscreen.
Run it with `.github/ci/check.py --test config/quickshell/kit/keyboardmode_test.py`."""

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

# Six rows 20 px high in a list beside a 100 px pane, as an app's window: its content in a RowLayout with AppPointer
RUNNER = """
import QtQuick
import QtQuick.Layouts
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 400; implicitHeight: 200
        AppLook { id: look }
        property var marks: ({})
        property int cur: 0
        RowLayout {
            id: content; anchors.fill: parent; spacing: 0
            AppPointer { c: look }
            Rectangle { id: side; Layout.preferredWidth: 100; Layout.fillHeight: true; color: "transparent" }
            ListView {
                id: list; Layout.fillWidth: true; Layout.fillHeight: true; model: 6; focus: true
                delegate: AppRow {
                    id: row; required property int index; c: look; height: 20
                    selected: index === win.cur; active: list.activeFocus; checked: win.marks[index] === true
                    TapHandler {
                        acceptedModifiers: Qt.KeyboardModifierMask
                        id: tap
                        onTapped: {
                            win.cur = row.index
                            if (tap.point.modifiers & Qt.ControlModifier) {
                                const m = Object.assign({}, win.marks)
                                if (m[row.index]) delete m[row.index]; else m[row.index] = true
                                win.marks = m
                            }
                        }
                    }
                }
                Keys.onPressed: e => {
                    look.moved(e)
                    if (e.key === Qt.Key_J) { win.cur = Math.min(5, win.cur + 1); e.accepted = true }
                }
            }
        }
        function line(i) { const c = list.itemAtIndex(i).border.color; return c.a > 0 ? String(c) : "" }
        function fill(i) { return String(list.itemAtIndex(i).color) }
        TestCase {
            id: tc; when: false; name: "keyboardmode"
            function state(tag, out) {
                out[tag] = { keyboard: look.keyboard, cur: win.cur, line: win.line(win.cur), curFill: win.fill(win.cur),
                             markedFill: win.fill(1), marking: look.marking, marks: Object.keys(win.marks) }
            }
            function go() {
                const out = { cursorLine: String(look.cursorLine), checked: String(look.checked), sel: String(look.sel) }
                list.forceActiveFocus()
                // Ctrl-click marks 1 and 2, then Ctrl-click on 3 twice: the cursor on 3, unmarked
                for (const y of [30, 50, 70, 70]) { mouseClick(list, 50, y, Qt.LeftButton, Qt.ControlModifier); wait(350) }
                state("mouseMarked", out)
                // A click elsewhere, outside the list
                mouseClick(side, 50, 150); wait(350)
                state("clickedElsewhere", out)
                // j: the keys' mode, the outline on the row j went to
                keyClick(Qt.Key_J); wait(50)
                state("afterJ", out)
                // A click where the pointer already is (on the side pane, no move): the press alone ends it
                mouseClick(side, 50, 150); wait(350)
                state("stillClick", out)
                // j again, then a click on a row with no move first (the pointer is put there by a press elsewhere)
                keyClick(Qt.Key_J); wait(50)
                state("afterJ2", out)
                mousePress(list, 50, 110); wait(20); mouseRelease(list, 50, 110); wait(350)
                state("rowClick", out)
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class KeyboardMode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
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
        assert "error" not in cls.r, cls.r

    def no_outline(self, tag):
        s = self.r[tag]
        self.assertFalse(s["keyboard"], (tag, s))
        self.assertEqual(s["line"], "", (tag, s))

    def test_mouse_marking_shows_no_outline(self):
        s = self.r["mouseMarked"]
        self.assertTrue(s["marking"])
        self.assertEqual(s["cur"], 3)
        self.no_outline("mouseMarked")

    def test_click_elsewhere_shows_none(self):
        self.no_outline("clickedElsewhere")

    def test_j_brings_the_outline_where_the_cursor_is(self):
        for tag, cur in (("afterJ", 4), ("afterJ2", 5)):
            s = self.r[tag]
            self.assertTrue(s["keyboard"], (tag, s))
            self.assertEqual(s["cur"], cur, (tag, s))
            # The keys' frame wins on the list the keys are in: a line either way, the frame's or the outline's
            self.assertNotEqual(s["line"], "", (tag, s))

    def test_a_click_without_a_move_ends_it(self):
        self.no_outline("stillClick")

    def test_a_click_on_a_row_ends_it(self):
        self.no_outline("rowClick")
        self.assertEqual(self.r["rowClick"]["cur"], 5)

    def test_marked_rows_look_marked_either_way(self):
        for tag in ("mouseMarked", "clickedElsewhere", "afterJ", "stillClick", "rowClick"):
            self.assertEqual(self.r[tag]["markedFill"], self.r["checked"], tag)
            self.assertNotIn(self.r[tag]["curFill"], (self.r["sel"], self.r["checked"]), tag)


if __name__ == "__main__":
    unittest.main()
