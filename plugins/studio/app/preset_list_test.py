#!/usr/bin/env python3
"""Studio's preset block (#5311, PresetList.qml): as many rows as its height holds, the rest on pages that ‹ › turn
round; the page follows the picked one (or the near one) when it changes from elsewhere; the wheel turns a page per
notch and is left to the panel (its sideways scroll) with one page or a sideways swipe.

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
    // 8 rows: (24 × 8 + 24 + 4) = 220 high
    PresetList { id: big; c: look; width: 120; height: 220; names: ["a","b","c","d","e","f","g","h","i","j","k","l","m","n"] }
    PresetList { id: one; c: look; width: 120; height: 220; names: ["a","b","c"] }
    property var out: ({})
    Timer {
        interval: 50; running: true
        onTriggered: {
            out.rows = big.rows; out.pages = big.pages; out.onePages = one.pages
            big.turn(1); out.next = big.page
            big.turn(1); out.round = big.page
            big.current = 10; out.followCurrent = big.page
            big.current = -1; big.near = 2; out.followNear = big.page
            out.oneWheel = one.wheel(-120)
            out.sideways = big.wheel(0)
            out.small = big.wheel(-60); out.smallPage = big.page
            big.wheel(-60); out.notchPage = big.page
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Block(unittest.TestCase):
    def test_pages_follow_and_wheel(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(HERE / "PresetList.qml", d)
            shutil.copy(HERE / "Chip.qml", d)
            (Path(d) / "Theme.qml").write_text(
                "pragma Singleton\nimport QtQuick\nQtObject { property var size: ({ small: 12, body: 14 }) }\n",
                encoding="utf-8")
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertEqual((out["rows"], out["pages"], out["onePages"]), (8, 2, 1))
        self.assertEqual((out["next"], out["round"]), (1, 0))
        self.assertEqual((out["followCurrent"], out["followNear"]), (1, 0))
        self.assertFalse(out["oneWheel"])      # the panel's, to scroll
        self.assertFalse(out["sideways"])
        self.assertTrue(out["small"])
        self.assertEqual((out["smallPage"], out["notchPage"]), (0, 1))


if __name__ == "__main__":
    unittest.main()
