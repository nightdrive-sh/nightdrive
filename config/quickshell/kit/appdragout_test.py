#!/usr/bin/env python3
"""AppDragOut: a drag out of a window goes on from the item that lives with it (#3020, #5775):
`.github/ci/check.py --test config/quickshell/kit/appdragout_test.py`.

Quickshell runs on Qt's minimal platform, whose drags run in the program itself (the offscreen one's end at once): a
press, a drag begun, the pointer moved and let go over a DropArea, the row it began from destroyed on the way."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

QUICKSHELL = Path(__file__).resolve().parent.parent

SHELL = """
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot { FloatingWindow {
    id: win
    implicitWidth: 600; implicitHeight: 400; visible: true
    property var out: ({})
    property var got: null
    AppLook { id: look }
    Item {
        id: root
        anchors.fill: parent
        Component { id: rows; Rectangle { width: 200; height: 40; color: "red" } }
        DropArea {
            x: 300; y: 200; width: 200; height: 150
            onDropped: e => {
                win.got = { text: e.text, urls: e.urls.map(String), mine: !!(e.source && e.source.mine), active: win.d.active }
                e.accept(Qt.CopyAction)
            }
        }
        AppDragOut { id: plain; c: look; chip.lifted: true }
        AppDragOut {
            id: own
            c: look
            actions: Qt.CopyAction | Qt.MoveAction
            source: carrier
            Item { id: carrier; readonly property bool mine: true }
        }
    }
    property AppDragOut d: plain
    property Item row: null
    property int n: 0
    property var waited: []
    Timer {
        id: during
        interval: 30; repeat: true
        onTriggered: {
            win.n++
            // A window closed in the middle of it (#6348)
            if (win.n === 3) AppDrags.after(() => win.waited.push([win.d.active, AppDrags.on, !!win.got]))
            if (win.n === 2 && win.row) { win.row.destroy(); win.row = null }
            if (win.n < 6) tc.mouseMove(root, 320 + win.n * 10, 220 + win.n * 10, 0, Qt.LeftButton)
            else { stop(); tc.mouseRelease(root, 370, 270) }
        }
    }
    function drag(which, mime) {
        d = which; got = null; n = 0; waited = []
        row = rows.createObject(root)
        d.picture("file", "a name")
        tc.wait(150)
        const chip = [d.chip.width > 60, d.chip.room, !!d.grab]
        const order = []
        AppDrags.after(() => order.push("at once"))
        during.start()
        tc.mousePress(root, 20, 20)
        d.carry(row, mime)
        for (let i = 0; i < 100 && (d.active || during.running || !waited.length); i++) tc.wait(20)
        return { got: got, chip: chip, after: [d.active, d.chain.length], order: order, waited: waited }
    }
    TestCase { id: tc; when: false; parent: root }
    Timer {
        interval: 200; running: true
        onTriggered: {
            win.out.text = win.drag(plain, { "text/plain": "a line" })
            win.out.files = win.drag(own, { "text/uri-list": "file:///tmp/a%23b\\r\\n" })
            console.warn("RESULT " + JSON.stringify(win.out))
            Qt.quit()
        }
    }
} }
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class DragOut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("kit", "Theme.qml", "Icons.qml", "TouchScroll.qml"):
                Path(tmp, name).symlink_to(QUICKSHELL / name)
            Path(tmp, "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="minimal", QT_QUICK_BACKEND="software", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", tmp], env=env, capture_output=True, text=True, timeout=40)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        if not found:
            raise AssertionError("no result from qs:\n" + run.stdout + run.stderr)
        cls.out = json.loads(found.group(1))

    def test_a_drop_gets_the_text_though_the_row_went(self):
        self.assertEqual(self.out["text"]["got"], {"text": "a line", "urls": [], "mine": False, "active": True})

    def test_a_drop_reads_the_apps_own_source(self):
        got = self.out["files"]["got"]
        self.assertEqual((got["urls"], got["mine"]), (["file:///tmp/a%23b"], True))

    def test_nothing_is_left_of_it_after(self):
        for one in self.out.values():
            self.assertEqual(one["after"], [False, 0])

    def test_what_a_closed_window_puts_off_runs_once_after_the_drop(self):
        for one in self.out.values():
            self.assertEqual((one["order"], one["waited"]), (["at once"], [[False, False, True]]))

    def test_the_chip_is_drawn_as_the_drag_may_begin(self):
        self.assertEqual([self.out["text"]["chip"], self.out["files"]["chip"]], [[True, 24, True], [True, 0, True]])


if __name__ == "__main__":
    unittest.main()
