#!/usr/bin/env python3
"""The launcher's list lets go of its rows before it is destroyed (LauncherList.qml, #6085).

On every reload of the desktop's shell the rows outlived their context and filled the log with "Unable to assign
[undefined]". Only a real reload comes to that (the sandbox's), so this checks what keeps it away: the rows go in the
list's onDestruction, and that doesn't count as leaving a field, which would save what was half typed in it."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 600; implicitHeight: 400
        property var list: null
        // Only what the list itself needs
        QtObject {
            id: fake
            property var results: [{ kind: "nav", name: "One" }, { kind: "nav", name: "Two" }]
            readonly property var rowModel: results
            property bool rowsSettling: false
            property bool grid: false
            property var detail: null
            property int maxRows: 8; property int rowHeight: 50; property int rowGap: 2; property int listRoom: 400
            property int fontSize: 16; property int fontWeight: 400; property int iconSize: 24
            function fixedRow(it) { return false }
            function keySpaced(t) { return t }
            function leaveField() { console.warn("LEAVE", win.list ? win.list.currentIndex : "-") }
        }
        Component { id: lists; LauncherList { launcher: fake; width: 500 } }
        Component.onCompleted: win.list = lists.createObject(win.contentItem)
        Timer { running: true; interval: 500; onTriggered: { win.list.currentIndex = 1; console.warn("ROWS", win.list.count); win.list.destroy() } }
        Timer { running: true; interval: 900; onTriggered: { console.warn("RESULT"); Qt.quit() } }
    }
}
'''

# In LauncherRow's place, which needs the shell's windows (no PanelWindow offscreen)
ROW = r'''
import QtQuick
Item {
    property var launcher: null
    required property var modelData
    width: 100; height: 50
    Component.onDestruction: console.warn("GONE", modelData.name, launcher ? "whole" : "bare")
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class LauncherTeardown(unittest.TestCase):
    def test_letting_go_of_the_rows_leaves_no_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name in ("kit", "Theme.qml", "Icons.qml", "TouchScroll.qml", "LauncherList.qml"):
                (d / name).symlink_to(HERE / name)
            (d / "shell.qml").write_text(SHELL)
            (d / "LauncherRow.qml").write_text(ROW)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(d)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        self.assertIn("ROWS 2", log)
        self.assertIn("RESULT", log)
        self.assertIn("LEAVE 1", log)          # the user's own move does
        self.assertNotIn("LEAVE -1", log)      # the teardown doesn't
        self.assertIn("GONE One whole", log)
        self.assertIn("GONE Two whole", log)

    def test_the_rows_go_first(self):
        code = (HERE / "LauncherList.qml").read_text()
        self.assertRegex(code, r"Component\.onDestruction: \{ going = true; model = null \}")


if __name__ == "__main__":
    unittest.main()
