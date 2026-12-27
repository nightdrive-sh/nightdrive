#!/usr/bin/env python3
"""The clicks on a copy's row (OpRow, OpLine, OpCard; #6170): `.github/ci/check.py --test plugins/files/app/opcard_test.py`.
Real clicks (QtTest) offscreen, with made-up copies: the row opens its details and closes them, ✕ and Stop stop that copy
and open nothing, a click elsewhere closes the details and does its own work too, and they go when the copy ends. A new
file's name, however long, moves and widens nothing."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 900; implicitHeight: 600
        property var log: []
        property bool side: true
        component Job: QtObject {
            property string name
            property string file: "a.jpg"
            property string title: "Copying to " + name
            property string status: "35 % · 12 min left"
            property real value: 0.35
            property bool busy: false
            property bool stoppable: true
            property var details: [["File", file], ["To", "~/" + name]]
            property string note: ""
            function stop() { win.log.push("stop " + name) }
        }
        Job { id: one; name: "One" }
        Job { id: two; name: "Two" }
        AppLook { id: look }
        QtObject { id: made; property var ops: ({ shown: [one, two] }); property var opCard: card; property bool sidebarShown: win.side }
        MouseArea { anchors.fill: parent; onClicked: win.log.push("list") }
        Column {
            y: 400; width: win.side ? 212 : 420
            Repeater { id: rows; model: made.ops.shown; Loader { required property var modelData; width: parent.width
                sourceComponent: win.side ? row : line
                Component { id: row; OpRow { c: look; app: made; modelData: parent.modelData } }
                Component { id: line; OpLine { c: look; app: made; modelData: parent.modelData } } } }
        }
        OpCard { id: card; c: look; app: made }
        TestCase {
            id: tc; when: false; name: "opcard"
            function did(f) { win.log = []; f(); wait(60); return [card.job ? card.job.name : ""].concat(win.log) }
            function all() {
                const a = rows.itemAt(0).item, b = rows.itemAt(1).item, out = {}, stop = win.side ? 14 + 15 : 30
                out.open = did(() => mouseClick(a, 40, 15))
                out.other = did(() => mouseClick(b, 40, 15))
                const box = card.children[1], was = [box.x, box.y, box.width, box.height].join()
                two.file = "a very long name of a picture ".repeat(9) + ".jpg"; wait(60)
                out.still = [box.x, box.y, box.width, box.height].join() === was
                out.inside = did(() => mouseClick(box, 20, 20))
                out.again = did(() => mouseClick(b, 40, 15))
                out.stop = did(() => mouseClick(a, a.width - stop + 8, win.side ? 17 : 20))
                did(() => mouseClick(a, 40, 15))
                out.elsewhere = did(() => mouseClick(win.contentItem, 700, 60))
                did(() => mouseClick(a, 40, 15))
                out.ended = did(() => made.ops = ({ shown: [two] }))
                made.ops = ({ shown: [one, two] }); wait(60)
                return out
            }
        }
        Timer { running: true; interval: 500; onTriggered: {
            const out = { side: tc.all() }
            win.side = false; tc.wait(100)
            out.line = tc.all()
            console.warn("RESULT " + JSON.stringify(out)); Qt.quit()
        } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Clicks(unittest.TestCase):
    def test_clicks(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp, "app")
            app.mkdir()
            for f in HERE.iterdir():
                if f.name not in ("shell.qml", "__pycache__"):
                    (app / f.name).symlink_to(f.resolve() if f.is_symlink() else f)
            (app / "shell.qml").write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_RUNTIME_DIR=tmp, HOME=tmp)
            r = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=40)
        out = r.stdout + r.stderr
        self.assertIn("RESULT ", out)
        got = json.loads(out.split("RESULT ", 1)[1].splitlines()[0])
        for place in ("side", "line"):
            with self.subTest(place):
                self.assertEqual(got[place], {"open": ["One"], "other": ["Two"], "still": True, "inside": ["Two"], "again": [""],
                                              "stop": ["", "stop One"], "elsewhere": ["", "list"], "ended": [""]}, out[-3000:])
        self.assertNotIn("TypeError", out)


if __name__ == "__main__":
    unittest.main()
