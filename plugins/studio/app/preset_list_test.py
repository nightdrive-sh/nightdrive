#!/usr/bin/env python3
"""Studio's preset list (#5311, PresetList.qml): rows that scroll when more than fit, the picked one (or the near one)
scrolled into sight when it changes (from the top among the first rows, else to the middle), a back row on top only when it has a name, and the list below it.

PresetList.qml runs in Quickshell offscreen.

    .github/ci/check.py --test plugins/studio/app/preset_list_test.py
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QS = shutil.which("qs")

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    QtObject {
        id: look
        property color sel: "#333"; property color hover: "#222"; property color primary: "#a0f"; property color line: "#444"
        property color title: "#fff"; property color text: "#ddd"; property color dim: "#aaa"; property color faint: "#777"
        property color accent: "#c8f"; property string font: "sans"
    }
    FloatingWindow {
        implicitWidth: 300; implicitHeight: 300
        // 6 rows of 30 in sight, 14 names
        PresetList { id: big; c: look; width: 120; height: 180; names: ["a","b","c","d","e","f","g","h","i","j","k","l","m","n"] }
        PresetList { id: back; x: 150; c: look; width: 120; height: 180; back: "Piano"; names: ["a","b"] }
    }
    property var out: ({})
    function step(f, then) { f(); Qt.callLater(() => Qt.callLater(then)) }
    Timer {
        interval: 200; running: true
        onTriggered: {
            out.top = big.view.contentY
            step(() => big.current = 12, () => {
                out.afterCurrent = big.view.contentY
                step(() => { big.current = -1; big.near = 1 }, () => {
                    out.afterNear = big.view.contentY
                    out.listY = back.view.y; out.plainY = big.view.y
                    big.view.contentY = 120
                    step(() => { big.near = -1; big.names = ["p","q","r","s","t","u","v","w","x"] }, () => {
                        out.otherNames = big.view.contentY     // nothing picked among them: from the top
                        console.warn("RESULT " + JSON.stringify(out))
                        Qt.exit(0)
                    })
                })
            })
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class List(unittest.TestCase):
    def test_scrolls_to_the_picked_one(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(HERE / "PresetList.qml", d)
            shutil.copy(HERE / "Chip.qml", d)
            (Path(d) / "Theme.qml").write_text(
                "pragma Singleton\nimport QtQuick\nQtObject {\n"
                "  property var size: ({ small: 12, body: 13 })\n  property var weight: ({ normal: 400, demibold: 600 })\n}\n",
                encoding="utf-8")
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertEqual(out["top"], 0)
        # The 13th row, in the middle of a view of 180 as far as the list goes: its end
        self.assertEqual(out["afterCurrent"], 14 * 30 - 180)
        self.assertEqual(out["afterNear"], 0)             # the second row: from the top
        self.assertEqual(out["plainY"], 0)
        self.assertEqual(out["listY"], 34)                # under the back row and its gap
        self.assertEqual(out["otherNames"], 0)


if __name__ == "__main__":
    unittest.main()
