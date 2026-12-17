#!/usr/bin/env python3
"""The kit's AppMenu: a row that opens another list in the menu's place, and the way back (#5140):
`.github/ci/check.py --test config/quickshell/kit/menulevels_test.py`.

Tasks' project menu leads to its Claude settings and from there to the accounts and servers; a switch there keeps the
menu open. The second click of a double click on the row that opens must not set the switch that came under it. Real
keys and clicks (QtTest's) in Quickshell offscreen."""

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
        implicitWidth: 500; implicitHeight: 300
        property var log: ({})
        property var got: []
        property bool inner: false
        property bool on: false
        AppLook { id: look }
        Item { id: anchor; x: 20; y: 20; width: 50; height: 20 }
        AppMenu {
            id: menu
            c: look
            search: false
            title: w.inner ? "Claude" : "Project"
            backable: w.inner
            onPicked: item => {
                w.got.push("pick " + item.text)
                if (item.text === "Claude") { w.inner = true; turn(w.second(), 0) }
                else if (item.text === "Switch") { w.on = !w.on; refresh(w.second()) }
            }
            onWentBack: { w.got.push("back"); w.inner = false; turn(w.first, 1) }
            onClosed: w.got.push("closed")
        }
        readonly property var first: [{ text: "Pin" }, { text: "Claude", opens: true, detail: "~/x" }, { text: "Delete" }]
        function second() { return [{ text: "Switch", checked: on, stay: true }, { text: "Word" }, { text: "More" }, { text: "Last" }] }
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
        function many() { return Array.from({ length: 20 }, (_, i) => ({ text: "s" + i, checked: true, note: "n", stay: true })) }
        function list() {
            let l = null
            walk(menu.over, it => { if (it.contentItem && it.model !== undefined) l = it }, [])
            return l
        }
        function heading() {
            let h = null
            walk(menu.over, it => { if (it.text === menu.title && it.visible) h = it }, [])
            return h
        }
        TestEvent { id: ev }
        function press(key) { ev.keyClick(key, Qt.NoModifier, -1) }
        function click(it) { ev.mouseClick(it, 60, it.height / 2, Qt.LeftButton, Qt.NoModifier, -1) }
        function said() { const g = got.slice(); got = []; return g.concat(menu.shown ? ["open", menu.title, menu.current] : []) }
        property real top: 0
        // Each is followed by 450 ms, past a double click's time, and what came of it is kept under its name
        property var steps: [
            ["right on plain", () => press(Qt.Key_Right)],
            ["opens by →", () => { press(Qt.Key_Down); press(Qt.Key_Right) }],
            ["switch", () => press(Qt.Key_Return)],
            ["switch again", () => press(Qt.Key_Return)],
            ["back by ←", () => press(Qt.Key_Left)],
            ["opens by ⏎", () => press(Qt.Key_Return)],
            ["back by Esc", () => press(Qt.Key_Escape)],
            ["opens by a click", () => click(rows()[1])],
            ["back by ⌫", () => press(Qt.Key_Backspace)],
            ["opens again", () => press(Qt.Key_Right)],
            ["back by the title", () => click(heading())],
            ["← at the first list", () => press(Qt.Key_Left)],
            ["Esc at the first list", () => press(Qt.Key_Escape)],
            // Low in the window: the longer list isn't turned above the anchor, its title stays by the pointer
            ["low", () => { anchor.y = 100; menu.open(anchor, first, 1); top = heading().mapToItem(null, 0, 0).y; press(Qt.Key_Return) }],
            ["low still", () => log.titleMoved = Math.abs(heading().mapToItem(null, 0, 0).y - top)],
            // An answer that comes once the keys have moved on leaves them there, also when a row above has gone
            ["refreshed", () => { press(Qt.Key_Down); press(Qt.Key_Down); menu.refresh(second().filter(r => r.text !== "Word")) }],
            // More rows than fit: the same list again doesn't scroll
            ["long", () => { menu.turn(many(), 0) }],
            ["scrolled", () => { const l = list(); l.contentY = 200; press(Qt.Key_Down); l.contentY = 200; menu.refresh(many()); log.y = l.contentY }]
        ]
        property int at: 0
        Timer {
            id: go; interval: 450; repeat: true
            onTriggered: {
                if (w.at > 0) w.log[w.steps[w.at - 1][0]] = w.said()
                if (w.at === w.steps.length) { stop(); dbl.start(); return }
                w.steps[w.at++][1]()
            }
        }
        // A double click on the row that opens: its second click, 100 ms on, lands on the list that came
        Timer { id: dbl; interval: 50; onTriggered: { menu.close(); w.inner = false; anchor.y = 20; menu.open(anchor, w.first); w.got = []; one.start() } }
        Timer { id: one; interval: 150; onTriggered: { w.click(w.rows()[1]); two.start() } }
        Timer { id: two; interval: 100; onTriggered: { w.click(w.rows()[0]); w.click(w.rows()[1]); end.start() } }
        Timer { id: end; interval: 200; onTriggered: { w.log.double = w.said(); console.warn("RESULT " + JSON.stringify(w.log)); Qt.quit() } }
        Timer { running: true; interval: 300; onTriggered: { menu.open(anchor, w.first); go.start() } }
        Timer { running: true; interval: 30000; onTriggered: { console.warn("RESULT {}"); Qt.quit() } }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class MenuLevels(unittest.TestCase):
    def test_there_and_back(self):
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
        inner, outer = ["open", "Claude"], ["open", "Project"]
        want = {"right on plain": outer + [0], "opens by →": ["pick Claude"] + inner + [0],
                "switch": ["pick Switch"] + inner + [0], "switch again": ["pick Switch"] + inner + [0],
                "back by ←": ["back"] + outer + [1], "opens by ⏎": ["pick Claude"] + inner + [0],
                "back by Esc": ["back"] + outer + [1], "opens by a click": ["pick Claude"] + inner + [0],
                "back by ⌫": ["back"] + outer + [1], "opens again": ["pick Claude"] + inner + [0],
                "back by the title": ["back"] + outer + [1], "← at the first list": outer + [1],
                "Esc at the first list": ["closed"]}
        self.assertEqual({k: out[k] for k in want}, want)
        # Up by what the longer list lacks under it, not all the way above the anchor (over 90 px)
        self.assertLessEqual(out["titleMoved"], 30, "the title went elsewhere as the list changed")
        self.assertEqual(out["refreshed"], inner + [1], "the keys left More for another row")
        self.assertEqual(out["y"], 200, "the list scrolled under the pointer")
        self.assertEqual(out["double"], ["pick Claude"] + inner + [0], "a double click set what came under it")


if __name__ == "__main__":
    unittest.main()
