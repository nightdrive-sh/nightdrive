#!/usr/bin/env python3
"""The kit's AppMenu shows the row its keys are on (#5107): `.github/ci/check.py --test config/quickshell/kit/menukeys_test.py`.

Tasks' w on a task's page opened its Due menu with no row lit, and ↓ ↑ seemed to do nothing: marked rows in the list
behind the page made the window `marking` (AppLook), and a marking window draws the keys' row that isn't checked as an
outline only, and that only once a key has moved (`keyboard`). A menu's rows are never checked, and the menu's arrows
went to its field, which never said they moved. Here real keys (QtTest's) go to a menu opened while another list of the
window has a checked row, in Quickshell offscreen: its row is lit from the start, ↓ ↓ ⏎ picks the third, typing narrows
it and Esc closes it."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUICKSHELL = HERE.parent

SHELL = r'''
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 500; implicitHeight: 500
        property var log: ({})
        property var picked: []
        AppLook { id: look }
        Item {
            id: keyRoot
            anchors.fill: parent
            focus: true
            // A row of the window's own list, checked (Tasks' marked task behind the page)
            AppRow { c: look; width: 100; height: 20; checked: true }
            Item { id: anchor; x: 20; y: 40; width: 50; height: 20 }
        }
        AppMenu {
            id: menu
            c: look
            title: "Due"
            onPicked: item => w.picked.push(item.text)
        }
        readonly property var items: [{ text: "Today" }, { text: "Tomorrow" }, { text: "End of week" },
                                      { text: "Next week" }, { text: "No due" }]
        // The menu's rows as drawn: each unchecked AppRow in the window (the menu's layer is moved up to its content
        // item), whether it is the keys' row and whether its ground is lit. A ListView's rows are reached both as its
        // children and through its contentItem: each counted once
        function rows() {
            const out = [], seen = []
            function walk(it) {
                if (!it || seen.indexOf(it) >= 0) return
                seen.push(it)
                if (it.fill !== undefined && it.selected !== undefined && it.checked === false && it.visible)
                    out.push({ selected: it.selected, lit: Qt.colorEqual(it.fill, look.sel) })
                for (let i = 0; i < it.children.length; i++) walk(it.children[i])
                if (it.contentItem) walk(it.contentItem)
            }
            walk(menu.over)
            return out
        }
        function lit() { return rows().filter(r => r.lit).length }
        TestEvent { id: keys }
        function press(key) { keys.keyClick(key, Qt.NoModifier, -1) }
        function type(ks) { for (const k of ks) keys.keyClick(k, Qt.NoModifier, -1) }
        function finish() { console.warn("RESULT " + JSON.stringify(w.log)); Qt.quit() }
        Timer {
            id: step2; interval: 100
            onTriggered: {
                w.log.marking = look.marking
                w.log.openLit = w.lit()
                w.log.openCurrent = menu.current
                w.press(Qt.Key_Down); w.press(Qt.Key_Down)
                w.log.downCurrent = menu.current
                w.log.downLit = w.lit()
                w.log.downSelectedLit = w.rows().some(r => r.selected && r.lit)
                w.press(Qt.Key_Return)
                w.log.picked = w.picked.slice()
                w.log.closedAfterPick = !menu.shown
                menu.open(anchor, w.items)
                step3.start()
            }
        }
        Timer {
            id: step3; interval: 100
            onTriggered: {
                w.type([Qt.Key_W, Qt.Key_E, Qt.Key_E, Qt.Key_K])
                w.log.filtered = menu.shownItems.map(x => x.text)
                w.press(Qt.Key_Down)
                w.press(Qt.Key_Return)
                w.log.pickedFiltered = w.picked.slice()
                menu.open(anchor, w.items)
                w.press(Qt.Key_Escape)
                w.log.escClosed = !menu.shown
                w.finish()
            }
        }
        Timer {
            running: true; interval: 300
            onTriggered: { menu.open(anchor, w.items); step2.start() }
        }
        Timer { running: true; interval: 15000; onTriggered: { console.warn("RESULT {}"); Qt.quit() } }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class MenuKeys(unittest.TestCase):
    def test_keys_row_shows_and_moves(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / "kit").symlink_to(HERE)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml"):
                (app / name).symlink_to(QUICKSHELL / name)
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found or found.group(1) == "{}":
            raise AssertionError("AppMenu didn't run:\n" + log)
        out = json.loads(found.group(1))
        self.assertTrue(out["marking"], out)
        self.assertEqual(out["openCurrent"], 0, out)
        self.assertEqual(out["openLit"], 1, "no menu row lit as it opened, beside the window's marked row")
        self.assertEqual(out["downCurrent"], 2, out)
        self.assertTrue(out["downSelectedLit"], "↓ ↓ didn't light the row they moved to")
        self.assertEqual(out["downLit"], 1, out)
        self.assertEqual(out["picked"], ["End of week"], out)
        self.assertTrue(out["closedAfterPick"], out)
        self.assertEqual(out["filtered"], ["End of week", "Next week"], out)
        self.assertEqual(out["pickedFiltered"], ["End of week", "Next week"], out)
        self.assertTrue(out["escClosed"], out)


if __name__ == "__main__":
    unittest.main()
