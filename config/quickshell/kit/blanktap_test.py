#!/usr/bin/env python3
"""A plain click on a list's free space lets go of the marks (AppBlankTap, #4949): below the last row and in a gap
between rows it says blank, on a row not, nor with ⇧ or Ctrl held, nor with the right button. Real clicks (QtTest's
mouseClick) in a Quickshell window, offscreen. And every app that marks rows has one in its list.
Run it with `.github/ci/check.py --test config/quickshell/kit/blanktap_test.py`."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
THEME = HERE.parent / "Theme.qml"

# Five rows 20 px high with 10 px between them, in a list 300 px high: row i spans y 30i to 30i + 20, and below
# y 140 there is no row
RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 300; implicitHeight: 300
        AppLook { id: look }
        property int blanks: 0
        property int others: 0
        ListView {
            id: list; anchors.fill: parent; model: 5; spacing: 10
            delegate: AppRow { required property int index; c: look; height: 20 }
            // Files' list has a TapHandler of its own beside it (the keys back to the list): both hear the click
            TapHandler { onTapped: win.others++ }
            AppBlankTap { view: list; onBlank: win.blanks++ }
        }
        TestCase {
            id: tc; when: false; name: "blank"
            function count(x, y, button, mods) {
                const before = win.blanks
                mouseClick(list, x, y, button || Qt.LeftButton, mods || Qt.NoModifier); wait(350)
                return win.blanks - before
            }
            function go() {
                const out = {}
                out.below = count(50, 250)
                out.othersToo = win.others
                out.onRow = count(50, 70)
                out.gap = count(50, 55)
                out.shift = count(50, 250, Qt.LeftButton, Qt.ShiftModifier)
                out.ctrl = count(50, 250, Qt.LeftButton, Qt.ControlModifier)
                out.right = count(50, 250, Qt.RightButton)
                list.model = 30; list.contentY = 400; wait(50)
                out.scrolledRow = count(50, 240)
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) })); Qt.quit() } } }
    }
}
"""

# The apps whose lists mark rows, and the file of each list
MARKING = ["plugins/files/app/FileList.qml", "plugins/files/app/FileGrid.qml", "plugins/files/app/FolderColumn.qml",
           "plugins/notes/app/NoteList.qml", "plugins/tasks/app/TaskList.qml", "plugins/logs/app/EntryList.qml",
           "plugins/forge/app/LibraryView.qml", "plugins/recorder/app/RecordingList.qml"]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class BlankTap(unittest.TestCase):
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

    def test_free_space_is_blank(self):
        self.assertEqual(self.r["below"], 1)
        self.assertEqual(self.r["gap"], 1)
        self.assertEqual(self.r["othersToo"], 1)

    def test_a_row_is_not(self):
        self.assertEqual(self.r["onRow"], 0)
        # Scrolled: y 240 is content y 640, in row 21 (630 to 650)
        self.assertEqual(self.r["scrolledRow"], 0)

    def test_only_a_plain_left_click(self):
        self.assertEqual((self.r["shift"], self.r["ctrl"], self.r["right"]), (0, 0, 0))


class EveryMarkingList(unittest.TestCase):
    def test_has_one(self):
        missing = [p for p in MARKING if "AppBlankTap {" not in (ROOT / p).read_text(encoding="utf-8")]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
