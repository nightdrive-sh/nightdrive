#!/usr/bin/env python3
"""The pointer on a file in the list, the grid and the columns (FileHands, #5778): `.github/ci/check.py --test
plugins/files/app/hands_test.py`. Real clicks and drags (QtTest) on a FileRow, a FileTile and a ColumnRow in a
Quickshell window, offscreen, with a made-up window that writes down what it is asked: a plain and a double click,
a finger's tap and hold, Ctrl-, ⇧- and both, the right button, a drag out and a drop onto a folder; none of them on a file in an archive or the
trash but the clicks, and in another column no marks and no menu."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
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
        implicitWidth: 500; implicitHeight: 400
        property var log: []
        function note(s) { log.push(s) }
        AppLook { id: look }
        QtObject {
            id: made
            property int current: -1
            onCurrentChanged: if (current >= 0) win.note("current " + current)
            property var marks: ({})
            property bool listFocused: true
            property int rowHeight: 40
            property bool compact: false
            property int secondWidth: 72
            property int thirdWidth: 96
            property int tile: 96
            property bool trashShown: false
            property bool inArchive: false
            property var thumbs: ({ got: {} })
            property var clip: ({ cutSet: {} })
            property var drag: ({ prepare: (f, n) => win.note("prepare " + f.name + " " + n),
                                  start: (item, ps) => win.note("start " + ps.join()), release: item => win.note("release") })
            property var fileMenu: ({ at: (item, i, p) => win.note("menu " + i + " " + (item === holder.item) + " " + Math.round(p.x) + "," + Math.round(p.y)) })
            property var dropLabel: ({ over: (area, source, into, x, y) => {} })
            property var acts: ({ dropped: (e, into, ask) => win.note("dropped " + into) })
            function dragPaths(p) { return [p, "/d/marked"] }
            function toList() { win.note("toList") }
            function openAt(i) { win.note("open " + i) }
            function markTo(i, add) { win.note("markTo " + i + " " + add) }
            function toggleMarkAt(i) { win.note("toggle " + i) }
            function columnTap(f, moved) { win.note("columnTap " + f.name + " " + moved); return false }
            function go(p, select) { win.note("go " + p + " " + select) }
            function tilde(p) { return p }
        }
        property var file: ({ name: "sub", path: "/d/sub", dir: true, size: 0, modified: new Date(1), origin: "/o/sub" })
        property var column: ({ own: true, path: "/d", pick: -1 })
        Component { id: row; FileRow { modelData: win.file; index: 3; c: look; app: made; width: 400 } }
        Component { id: tile; FileTile { modelData: win.file; index: 3; c: look; app: made } }
        Component { id: col; ColumnRow { modelData: win.file; index: 3; c: look; app: made; column: win.column; width: 400 } }
        Loader { id: holder; x: 20; y: 20 }
        AppMouseNav { onBack: win.note("back"); onForward: win.note("forward") }     // over it all, as in Files' window
        // What is dropped: an item of the window's own, which a DropArea takes as it does a drag from elsewhere
        Item { id: carried; x: 440; y: 350; width: 1; height: 1; Drag.keys: ["text/uri-list"] }
        TestCase {
            id: tc; when: false; name: "hands"
            function did(f) { made.current = -1; win.log = []; f(); wait(40); return win.log }
            function all() {
                const it = holder.item, out = {}
                out.click = did(() => mouseClick(it, 30, 20)); wait(450)
                // By touch: QtTest sets a mouse's clicks further apart than a double click's are
                out.twice = did(() => { for (let i = 0; i < 2; i++) {
                    const t = touchEvent(it); t.press(1, it, 30, 20).commit(); t.release(1, it, 30, 20).commit()
                } }); wait(450)
                out.touch = did(() => { const t = touchEvent(it); t.press(1, it, 30, 20).commit(); t.release(1, it, 30, 20).commit() }); wait(450)
                // Held still: its menu, and nothing more as the finger lifts, whether soon after the menu came or later
                const hold = (ms, dx) => did(() => {
                    const t = touchEvent(it); t.press(1, it, 30, 20).commit(); wait(ms)
                    if (dx) for (let i = 1; i < 8; i++) { t.move(1, it, 30 + dx * i, 20 + i).commit(); wait(5) }
                    t.release(1, it, 30 + dx * 7, 20 + (dx ? 7 : 0)).commit()
                })
                const limit = Qt.application.styleHints.mousePressAndHoldInterval     // the theme's: 500 or 800 ms
                out.held = hold(limit + 60, 0); out.heldLong = hold(limit + 400, 0); out.heldMoved = hold(limit + 100, 8); wait(450)
                // Moved before the half second and then kept still: a scroll or a drag, no menu
                out.moved = did(() => {
                    const t = touchEvent(it); t.press(1, it, 30, 20).commit(); wait(100)
                    for (let i = 1; i < 8; i++) { t.move(1, it, 30 + 8 * i, 20 + i).commit(); wait(5) }
                    wait(limit + 100); t.release(1, it, 86, 27).commit()
                }); wait(450)
                out.ctrl = did(() => mouseClick(it, 30, 20, Qt.LeftButton, Qt.ControlModifier))
                out.shift = did(() => mouseClick(it, 30, 20, Qt.LeftButton, Qt.ShiftModifier))
                out.both = did(() => mouseClick(it, 30, 20, Qt.LeftButton, Qt.ShiftModifier | Qt.ControlModifier))
                out.alt = did(() => mouseClick(it, 30, 20, Qt.LeftButton, Qt.AltModifier))
                out.right = did(() => mouseClick(it, 30, 20, Qt.RightButton))
                out.nav = did(() => { mouseClick(it, 30, 20, Qt.BackButton); mouseClick(it, 30, 20, Qt.ForwardButton) })
                out.drag = did(() => { mousePress(it, 30, 20); for (let i = 1; i < 8; i++) mouseMove(it, 30 + 8 * i, 20 + i, 5); mouseRelease(it, 90, 27) })
                out.drop = did(() => {
                    carried.Drag.active = true; carried.x = 50; carried.y = 40; wait(20)
                    if (carried.Drag.target) carried.Drag.drop(); else carried.Drag.active = false
                    carried.Drag.active = false; carried.x = 440; carried.y = 350
                })
                return out
            }
            function go() {
                const out = {}
                const dir = win.file
                for (const [name, part] of [["row", row], ["tile", tile], ["column", col]]) {
                    if (name !== "PART") continue
                    holder.sourceComponent = part; wait(30)
                    out[name] = all()
                    made.trashShown = true; out[name + "Trash"] = all(); made.trashShown = false
                    win.file = Object.assign({ member: "sub" }, dir); made.inArchive = true
                    out[name + "Archive"] = all()
                    win.file = dir; made.inArchive = false
                }
                if ("PART" !== "column") return out
                win.column = { own: false, path: "/other", pick: -1 }
                out.other = all()
                return out
            }
        }
        Timer {
            running: true; interval: 300
            onTriggered: { let r; try { r = tc.go() } catch (e) { r = { error: String(e) } } console.warn("RESULT " + JSON.stringify(r)); Qt.quit() }
        }
    }
}
"""

MARKS = {"ctrl": ["current 3", "toggle 3", "toList"], "shift": ["markTo 3 false", "toList"],
         "both": ["markTo 3 true", "toList"], "alt": [], "right": ["menu 3 true 30,20"]}
NAV = ["back", "forward"]
CLICK = {"row": ["current 3", "toList"], "tile": ["current 3", "toList"],
         "column": ["toList", "columnTap sub false", "current 3"]}


@unittest.skipUnless(shutil.which("qs") and Path("/usr/lib64/qt6/qml/QtTest").is_dir(), "needs Quickshell (qs) and QtTest")
class Hands(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor() as pool:       # a window for each at the same time: the holds take their time
            cls.r = {k: v for r in pool.map(cls.run_part, CLICK) for k, v in r.items()}

    @staticmethod
    def run_part(part):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.name not in ("shell.qml", "picker.qml") and f.suffix != ".py":
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            (Path(tmp) / "shell.qml").write_text(RUNNER.replace("PART", part))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_CACHE_HOME=tmp + "/cache")
            run = subprocess.run(["qs", "-p", tmp], env=env, capture_output=True, text=True, timeout=90)
        log = run.stdout + run.stderr
        line = next((x for x in log.splitlines() if "RESULT " in x), None)
        if line is None or '"error"' in line:
            raise AssertionError("no result from qs:\n" + log)
        return json.loads(line.split("RESULT ", 1)[1])

    def test_a_click_and_a_double_click(self):
        for part, click in CLICK.items():
            self.assertEqual(self.r[part]["click"], ["prepare sub 2", *click], part)
            for place in ("Trash", "Archive"):       # nothing to drag there, so no picture is made ready
                self.assertEqual(self.r[part + place]["click"], click, part + place)
            # The columns tell a double click by themselves (columnTap)
            self.assertEqual("open 3" in self.r[part]["twice"], part != "column", part)

    def test_a_tap_of_a_finger_picks_and_opens_no_menu(self):
        # A touch has no button: a plain right-button TapHandler took it too, and the mouse's forward (#5824)
        for part in CLICK:
            for place in ("", "Trash", "Archive"):
                got = self.r[part + place]
                self.assertEqual(got["touch"], got["click"], part + place)
                self.assertFalse([x for x in got["twice"] if x.startswith("menu")], part + place)

    def test_a_finger_held_still_opens_the_menu(self):
        for part in CLICK:
            for place in ("", "Trash", "Archive"):
                got = self.r[part + place]
                pressed = [] if place else ["prepare sub 2"]
                for held in ("held", "heldLong", "heldMoved"):      # moved after the menu came, it drags nothing out
                    self.assertEqual(got[held], [*pressed, *MARKS["right"]], f"{part + place} {held}")
                self.assertFalse([x for x in got["moved"] if x.startswith("menu")], part + place)
        for held in ("held", "heldLong", "moved"):
            self.assertFalse([x for x in self.r["other"][held] if x.startswith("menu")], held)

    def test_the_mouses_back_and_forward(self):
        for name, got in self.r.items():
            self.assertEqual(got["nav"], NAV, name)

    def test_marks_and_the_menu(self):
        for part in CLICK:
            for place in ("", "Trash", "Archive"):
                got = self.r[part + place]
                self.assertEqual({k: got[k] for k in MARKS}, MARKS, part + place)

    def test_a_drag_out_and_a_drop(self):
        for part in CLICK:
            self.assertEqual(self.r[part]["drag"], ["prepare sub 2", "start /d/sub,/d/marked", "release"], part)
            self.assertEqual(self.r[part]["drop"], ["dropped /d/sub"], part)
            for place in ("Trash", "Archive"):
                self.assertEqual((self.r[part + place]["drag"], self.r[part + place]["drop"]), ([], []), part + place)

    def test_another_column_has_no_marks_nor_menu(self):
        other = self.r["other"]
        self.assertEqual({k: other[k] for k in MARKS}, {k: [] for k in MARKS})
        self.assertEqual(other["click"], ["prepare sub 1", "toList", "columnTap sub true", "go /other /d/sub"])
        self.assertEqual(other["drag"], ["prepare sub 1", "start /d/sub", "release"])      # it alone
        self.assertEqual(other["drop"], ["dropped /d/sub"])


if __name__ == "__main__":
    unittest.main()
