#!/usr/bin/env python3
"""A room dragged in Home's sidebar with the mouse (RoomSidebar, RoomRow, RoomDrop, #5085): `.github/ci/check.py --test
plugins/home/app/roomdrag_test.py`. The line shows the place while it is dragged, the drop asks for that very one, a
click still only picks, and a drag let go outside the sidebar, or whose rows were made again under it, moves nothing.
Offscreen, with made-up rooms in the store's place. Where each height goes is roomorder_test.py's."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import QtQuick.Layouts
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 500; implicitHeight: 460
        color: look.bg
        AppLook { id: look }
        property bool low: false
        property var moves: []
        property var picks: []
        QtObject {
            id: store
            property var rooms: [["kitchen", "Kitchen", "Down", "cooking-pot"], ["living", "Living room", "Down", "sofa"], ["hall", "Hall", "Down", "door-open"],
                                 ["study", "Study", "Up", "lamp-desk"], ["attic", "Attic", "Up", "house"]]
                .map(r => ({ id: r[0], name: r[1], group: r[2], glyph: r[3] }))
            function onCount(room) { return room.id === "kitchen" ? 2 : 0 }
            function tintOf(r) { return "" }
        }
        RowLayout {
            id: all
            width: 500; height: win.low ? 260 : 460; spacing: 0
            RoomSidebar {
                id: side; c: look; store: store; current: "kitchen"; Layout.preferredWidth: 210
                onPicked: id => win.picks.push(id)
                onMoved: (id, to, group) => win.moves.push([id, to, group])
            }
            Item { Layout.fillWidth: true; Layout.fillHeight: true }
        }
        TestCase {
            id: tc; when: false; name: "roomdrag"; parent: all
            property point last
            function find(from, f) {
                if (f(from)) return from
                for (const c of from.children || []) { const hit = find(c, f); if (hit) return hit }
                return null
            }
            function row(id) { return find(side, i => i instanceof RoomRow && i.room.id === id) }
            readonly property var drop: find(side, i => i instanceof RoomDrop)
            function to(x, y) { last = Qt.point(x, y); mouseMove(all, x, y, 10, Qt.LeftButton) }
            // From the row's middle to (x, y), in steps as a hand goes
            function drag(id, x, y) {
                const p = row(id).mapToItem(all, 90, row(id).height / 2)
                mousePress(all, p.x, p.y)
                for (let i = 1; i <= 8; i++) to(p.x + (x - p.x) * i / 8, p.y + (y - p.y) * i / 8)
            }
            function release() { mouseRelease(all, last.x, last.y); wait(20) }
            function near(id, part) { return row(id).mapToItem(all, 0, row(id).height * part).y }
            function moved(f) { win.moves = []; f(); return win.moves }
            function go() {
                const out = {}
                mouseClick(row("living"), 60, 10); wait(20)
                out.click = [win.picks, win.moves]
                win.picks = []
                out.up = moved(() => { drag("hall", 90, near("kitchen", 0.2)); release() })
                out.other = moved(() => {
                    drag("living", 90, near("study", 0.8))
                    out.line = Math.abs(drop.target.line - near("study", 1)) < 3
                    out.dragging = drop.dragged
                    release()
                })
                out.after = [drop.target, drop.dragged]
                out.free = moved(() => { drag("hall", 90, near("attic", 1) + 60); release() })
                out.outside = moved(() => { drag("hall", 400, near("kitchen", 0.2)); release() })
                out.back = moved(() => { drag("hall", 90, near("kitchen", 0.2)); to(90, near("hall", 0.5)); release() })
                // The sidebar full: the last room out from under its heading, over the foot
                win.low = true; wait(100)
                for (let i = 0; i < 20; i++) { mouseWheel(side, 90, 120, 0, -120); wait(10) }
                wait(300)
                out.full = [side.overflows, moved(() => { drag("attic", 90, side.height - 10); release() })]
                win.low = false; wait(100)
                // The rooms read again in the middle of a drag, every one a new object as the store's JSON gives them: it
                // drops on nothing, at once, and the next one of the same room works. The rows go in an event of their own
                win.moves = []
                drag("hall", 90, near("kitchen", 0.2))
                store.rooms = JSON.parse(JSON.stringify(store.rooms))
                again.out = out
                again.start()
            }
            function finish(out) {
                out.left = [drop.target, drop.dragged]
                release()
                out.again = win.moves
                out.same = moved(() => { drag("hall", 90, near("kitchen", 0.2)); release() })
                out.next = moved(() => { drag("study", 90, near("attic", 0.8)); release() })
                out.picks = win.picks
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { id: again; property var out; interval: 100; onTriggered: tc.finish(out) }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class RoomDrag(unittest.TestCase):
    def test_drag(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("kit", "Theme.qml", "Icons.qml", "TouchScroll.qml", "RoomSidebar.qml", "RoomRow.qml", "RoomDrop.qml", "RoomOrder.js"):
                (Path(tmp) / name).symlink_to((HERE / name).resolve())
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=40)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(found, log[-3000:])
        self.assertEqual(json.loads(found.group(1)), {
            "click": [["living"], []],
            "up": [["hall", 0, "Down"]],
            "other": [["living", 3, "Up"]], "line": True, "dragging": "living", "after": [None, ""],
            "free": [["hall", 4, ""]],
            "outside": [], "back": [],
            "full": [True, [["attic", 4, ""]]],
            "again": [], "left": [None, ""], "same": [["hall", 0, "Down"]],
            "next": [["study", 4, "Up"]],
            "picks": [],
        })
        self.assertNotRegex(log, r"binding loop|TypeError|ReferenceError")


if __name__ == "__main__":
    unittest.main()
