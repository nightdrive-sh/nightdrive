#!/usr/bin/env python3
"""The kit's AppMenu: a row's detail as a button of its own, and a line between rows (#5138):
`.github/ci/check.py --test config/quickshell/kit/menuaside_test.py`.

The button opens something of a row whose pick does something (Tasks' action: a deploy, and its last output), so a press
on it, or just beside it, must never pick the row. Real keys and clicks (QtTest's) in Quickshell offscreen."""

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
        property var got: []
        AppLook { id: look }
        Item { id: anchor; x: 20; y: 20; width: 50; height: 20 }
        AppMenu {
            id: menu
            c: look
            menuWidth: 400
            onPicked: item => w.got.push("pick " + item.text)
            onAsidePicked: item => w.got.push("aside " + item.text)
        }
        readonly property var items: [{ text: "Deploy", detail: "running since 19:20", aside: { glyph: "file-text", tip: "Last output" } },
                                      { text: "Plain", detail: "ok" }, { text: "New", line: true }, { text: "Edit" }]
        function walk(it, found, seen) {
            if (!it || seen.indexOf(it) >= 0) return
            seen.push(it)
            found(it)
            for (let i = 0; i < it.children.length; i++) walk(it.children[i], found, seen)
            if (it.contentItem) walk(it.contentItem, found, seen)
        }
        function rows() {
            const out = []
            walk(menu.over, it => { if (it.fill !== undefined && it.side !== undefined && it.visible) out.push(it) }, [])
            return out.sort((a, b) => a.mapToItem(null, 0, 0).y - b.mapToItem(null, 0, 0).y)
        }
        // The room between each row and the one above it: a line's, where there is one
        function gaps() {
            const r = rows()
            return r.slice(1).map((x, i) => Math.round(x.mapToItem(null, 0, 0).y - r[i].mapToItem(null, 0, 0).y - r[i].height))
        }
        TestEvent { id: ev }
        function press(key) { ev.keyClick(key, Qt.NoModifier, -1) }
        function click(row, x) { ev.mouseClick(row, x, row.height / 2, Qt.LeftButton, Qt.NoModifier, -1) }
        function said() { const g = got.slice(); got = []; return g.concat(menu.shown ? ["open"] : []) }
        function search(t) { menu.close(); menu.open(anchor, items); for (const k of t) press(k) }
        // Each step begins with the menu just opened, no row picked, and laid out
        property var steps: [
            () => { log.gaps = gaps(); press(Qt.Key_Right); log.noRow = said() },
            () => { press(Qt.Key_Down); press(Qt.Key_Right); log.right = said() },
            () => { press(Qt.Key_Down); press(Qt.Key_Return); log.enter = said() },
            () => { press(Qt.Key_Down); press(Qt.Key_Down); press(Qt.Key_Right); log.rightOnPlain = said() },
            () => { const r = rows()[0]; click(r, r.side.x + 1); log.onLeftEdge = said() },
            () => { const r = rows()[0]; click(r, r.width - 2); log.onRightEdge = said() },
            () => { const r = rows()[0]; click(r, r.side.x - 6); log.beside = said() },
            () => { const r = rows()[0]; click(r, r.side.x - 20); log.onRow = said() },
            () => { const r = rows()[1]; click(r, r.width - 2); log.plainRight = said() },
            // The rows given anew with a shorter detail: a press where the button's left end was does nothing
            () => { const r = rows()[0], x = r.side.x + 4
                    menu.items = [{ text: "Deploy", detail: "ok", aside: items[0].aside }].concat(items.slice(1))
                    const n = rows()[0]; log.shrank = n.side.x - x > 16; click(n, x); log.whereItWas = said() },
            () => { press(Qt.Key_N); press(Qt.Key_E); press(Qt.Key_W) },
            () => { press(Qt.Key_E) }
        ]
        property int at: 0
        Timer {
            id: after; interval: 150
            onTriggered: {
                if (w.at === 11) { w.log.searchedNew = [menu.shownItems.map(r => r.text), w.gaps()] }
                if (w.at === 12) { w.log.searchedE = [menu.shownItems.map(r => r.text), w.gaps()]; console.warn("RESULT " + JSON.stringify(w.log)); Qt.quit(); return }
                menu.close(); w.got = []
                menu.open(anchor, w.items, -1)
                go.start()
            }
        }
        Timer { id: go; interval: 150; onTriggered: { w.steps[w.at++](); after.start() } }
        Timer { running: true; interval: 300; onTriggered: after.start() }
        Timer { running: true; interval: 30000; onTriggered: { console.warn("RESULT {}"); Qt.quit() } }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class MenuAside(unittest.TestCase):
    def test_the_button_and_the_line(self):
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
        self.assertEqual(out["noRow"], ["open"], "→ with no row picked")
        self.assertEqual(out["right"], ["aside Deploy"])
        self.assertEqual(out["enter"], ["pick Deploy"])
        self.assertEqual(out["rightOnPlain"], ["open"], "→ on a row with no button")
        self.assertEqual(out["onLeftEdge"], ["aside Deploy"])
        self.assertEqual(out["onRightEdge"], ["aside Deploy"])
        self.assertEqual(out["beside"], ["open"], "a press that just missed the button did something")
        self.assertEqual(out["onRow"], ["pick Deploy"])
        self.assertEqual(out["plainRight"], ["pick Plain"])
        self.assertTrue(out["shrank"], out)
        self.assertEqual(out["whereItWas"], ["open"], "a press where the button was a moment ago picked the row")
        self.assertEqual(out["gaps"], [0, 13, 0], "the line is above New alone")
        self.assertEqual(out["searchedNew"], [["New"], []])
        # "e" leaves Deploy, New and Edit: the line still above New
        self.assertEqual(out["searchedE"], [["Deploy", "New", "Edit"], [13, 0]])


if __name__ == "__main__":
    unittest.main()
