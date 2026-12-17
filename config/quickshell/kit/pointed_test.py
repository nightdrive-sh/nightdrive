#!/usr/bin/env python3
"""↓ ↑ j k pick the row the pointer last moved onto (AppLook.stepFrom, AppRow, AppPointer: #4155), going on from it when
it is the pick already (a click). The latest wins: a row pointed at after the list's pick is the one the keys take up, a
key that moves takes it away, and with neither
they start at the top row in sight, not the list's start. A list scrolling under a still pointer isn't a move.

The pointer's moves are real hover events (QtTest's mouseMove) in a Quickshell window, offscreen, and the answers come
back as JSON. Run it with `.github/ci/check.py --test config/quickshell/kit/pointed_test.py`."""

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

# Rows are 20 px high in a list 180 px high (the window's last 20 px under it are no row's): row i spans y 20i to
# 20i + 20 of the content
RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        implicitWidth: 400; implicitHeight: 200
        AppLook { id: look }
        Row {
            anchors.fill: parent
            AppPointer { c: look }
            ListView { id: list; width: 200; height: 180; clip: true; model: 50; delegate: AppRow { c: look; height: 20 } }
            ListView { id: other; width: 200; height: 200; model: 50; delegate: AppRow { c: look; height: 20 } }
        }
        TestCase {
            id: tc; when: false; name: "pointed"
            function key(k, mods) { look.moved({ key: k, modifiers: mods || 0 }) }
            function go() {
                const out = {}
                // Nothing picked, nothing pointed at, the list scrolled: the top row whole in sight, not the first
                list.contentY = 205; wait(50)
                out.topRow = look.stepFrom(list, -1, 1)
                out.topRowUp = look.stepFrom(list, -1, -1)
                list.contentY = 0; wait(50)
                out.noneFromPick = look.stepFrom(list, 2, 1)
                // The pointer moves onto row 6: ↓ picks it, ↑ too, and the step uses it up
                mouseMove(list, 50, 110); wait(30); mouseMove(list, 60, 130); wait(30)
                out.pointed = look.rowIndex(list, look.pointedRow)
                out.down = look.stepFrom(list, 2, 1)
                out.afterStep = look.stepFrom(list, 7, 1)
                mouseMove(list, 50, 150); wait(30)
                out.up = look.stepFrom(list, 20, -1)
                // Pointed at and picked (a click): the keys go on from it, not stay
                mouseMove(list, 50, 90); wait(30)
                out.pickedPointed = look.stepFrom(list, 4, 1)
                // A plain ↓ j ↑ k keeps it for the step; a key that moves rows itself (gg, ⇧↓, d) takes it away
                mouseMove(list, 50, 50); wait(30)
                key(Qt.Key_J)
                out.keptByJ = look.rowIndex(list, look.pointedRow)
                key(Qt.Key_Shift)
                out.keptByShiftAlone = look.rowIndex(list, look.pointedRow)
                key(Qt.Key_G)
                out.clearedByG = look.pointedRow === null
                mouseMove(list, 50, 90); wait(30)
                key(Qt.Key_Down, Qt.ShiftModifier)
                out.clearedByShiftDown = look.pointedRow === null
                // A still pointer the list scrolls under: no move, and the row it had is let go
                mouseMove(list, 50, 70); wait(30)
                out.beforeScroll = look.rowIndex(list, look.pointedRow)
                wait(250)
                list.contentY = 100; wait(100)
                out.scrolledUnder = look.pointedRow === null
                out.afterScroll = look.stepFrom(list, 30, 1)
                // A pointer nudged by a pixel or two isn't the mouse put to use either
                list.contentY = 0; wait(250)
                mouseMove(list, 51, 71); wait(30)
                out.nudged = look.pointedRow === null
                // Another list's row: this one goes on from its own pick
                mouseMove(other, 50, 30); wait(30)
                out.otherList = look.stepFrom(list, 4, 1)
                // The pointer leaving the list keeps the place
                mouseMove(list, 50, 170); wait(30)
                look.keyboard = true
                mouseMove(list, 50, 192); wait(30)
                out.keyboardOffAfterMove = !look.keyboard
                out.keptOutside = look.rowIndex(list, look.pointedRow)
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: tc.go() }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Pointed(unittest.TestCase):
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

    def test_neither_starts_at_the_top_row_in_sight(self):
        # contentY 205: row 10 is cut at the top, row 11 the first whole
        self.assertEqual(self.r["topRow"], 11)
        self.assertEqual(self.r["topRowUp"], 11)

    def test_the_pick_without_a_pointer(self):
        self.assertEqual(self.r["noneFromPick"], 3)

    def test_the_row_pointed_at_wins(self):
        self.assertEqual(self.r["pointed"], 6)
        self.assertEqual(self.r["down"], 6, "↓ takes up the row under the mouse itself")
        self.assertEqual(self.r["up"], 7, "↑ too")

    def test_the_pick_pointed_at_goes_on(self):
        self.assertEqual(self.r["pickedPointed"], 5)

    def test_a_step_uses_it_up(self):
        self.assertEqual(self.r["afterStep"], 8)

    def test_keys_that_move_rows_take_it_away(self):
        self.assertEqual(self.r["keptByJ"], 2)
        self.assertEqual(self.r["keptByShiftAlone"], 2)
        self.assertTrue(self.r["clearedByG"])
        self.assertTrue(self.r["clearedByShiftDown"])

    def test_scrolling_under_a_still_pointer_is_no_move(self):
        self.assertEqual(self.r["beforeScroll"], 3)
        self.assertTrue(self.r["scrolledUnder"])
        self.assertEqual(self.r["afterScroll"], 31)

    def test_a_nudge_is_no_move(self):
        self.assertTrue(self.r["nudged"])

    def test_another_lists_row_is_not_this_ones(self):
        self.assertEqual(self.r["otherList"], 5)

    def test_leaving_the_list_keeps_the_place(self):
        self.assertTrue(self.r["keyboardOffAfterMove"])
        self.assertEqual(self.r["keptOutside"], 8)


if __name__ == "__main__":
    unittest.main()
