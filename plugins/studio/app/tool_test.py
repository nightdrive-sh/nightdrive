#!/usr/bin/env python3
"""The roll's Draw and Select tools (#5381, RollPen.qml), with real mouse input (QtTest) on PianoRoll.qml in Quickshell
offscreen, on a bass track and on a drum track: Draw's click makes a note and its drag moves one, as before; Select's
click never makes one, but picks a note (⇧ adds), its drag on a picked note moves the selection as one undo step, and
its drag on the empty grid boxes notes (⇧: added). And select.js union, which the ⇧ box uses.

    .github/ci/check.py --test plugins/studio/app/tool_test.py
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
NODE = shutil.which("node")

RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 1200; implicitHeight: 600
        AppLook { id: look }
        QtObject { id: eng; property bool playing: false; function send(o) {} }
        Song { id: song; engine: eng }
        Item {
            id: all
            anchors.fill: parent
            PianoRoll {
                id: roll
                anchors.fill: parent
                c: look
                track: song.project ? song.project.tracks[song.picked] : null
                drumList: [{ key: 42, name: "Closed hat" }, { key: 38, name: "Snare" }, { key: 36, name: "Kick" }]
                root: 9; scale: "minor"; grid: 0.5; beats: song.beats
                onCommit: notes => song.setNotes(song.picked, notes)
            }
        }
        TestCase {
            id: tc; when: false; name: "tools"
            // A beat and a key's row as a point in the window, a little into the cell
            function at(t, key) { return roll.pen.mapToItem(all, t * roll.ppb + 3, roll.yOf(key)) }
            function click(t, key, mods) { const p = at(t, key); mouseClick(all, p.x, p.y, Qt.LeftButton, mods || 0); wait(30) }
            function drag(t0, key0, t1, key1, mods) {
                const a = at(t0, key0), b = at(t1, key1), m = mods || 0
                mousePress(all, a.x, a.y, Qt.LeftButton, m)
                for (let i = 1; i <= 4; i++) mouseMove(all, a.x + (b.x - a.x) * i / 4, a.y + (b.y - a.y) * i / 4, -1, Qt.LeftButton, m)
                mouseRelease(all, b.x, b.y, Qt.LeftButton, m); wait(30)
            }
            function notes() { return song.project.tracks[song.picked].notes.map(n => [n.t, n.key]).sort((x, y) => x[0] - y[0]) }
            function steps() { return song.undoStack.length }
            function go() {
                const out = {}
                const n = (t, k) => ({ t: t, len: 0.5, key: k, vel: 100 })
                song.open({ bars: 4, beatsPerBar: 4, tracks: [
                    { id: 1, kind: "synth", name: "Bass", notes: [n(1, 45), n(2, 48)] },
                    { id: 2, kind: "drums", kit: "808", name: "Drums", notes: [n(1, 36), n(2, 38)] }
                ] }, "/nonexistent/x.studio")
                wait(100)
                for (const kind of ["keys", "drums"]) {
                    song.pick(kind === "keys" ? 0 : 1); wait(50)
                    const a = kind === "keys" ? 45 : 36, b = kind === "keys" ? 48 : 38
                    const r = {}
                    roll.tool = "draw"; roll.sel = []
                    // Draw: a click on the empty grid makes a note there, one undo step
                    let s = steps()
                    click(6, a)
                    r.drawClick = [notes().length, steps() - s]
                    song.undo(); wait(30)
                    // and a drag on a note moves it, the selection none
                    drag(1, a, 4, a)
                    r.drawDrag = [notes(), roll.sel]
                    song.undo(); wait(30)

                    roll.tool = "select"
                    s = steps()
                    // Select: a click on the empty grid makes nothing
                    click(6, a)
                    r.selEmpty = [notes(), roll.sel, steps() - s]
                    // a click on a note picks it, ⇧ adds another, ⇧ again takes it out, a plain click picks one alone
                    click(1, a)
                    r.pick = roll.sel.map(i => roll.work[i].t)
                    click(2, b, Qt.ShiftModifier)
                    r.add = roll.sel.map(i => roll.work[i].t)
                    click(2, b, Qt.ShiftModifier)
                    r.toggle = roll.sel.map(i => roll.work[i].t)
                    click(2, b, Qt.ShiftModifier)
                    r.both = roll.sel.length
                    // a drag on a picked note moves both, one undo step
                    s = steps()
                    drag(1, a, 3, a)
                    r.move = [notes(), steps() - s, roll.sel.length]
                    song.undo(); wait(30)
                    // a click on one of them, unmoved, leaves it the only one selected
                    roll.sel = [0, 1]
                    click(2, b)
                    r.narrow = roll.sel.map(i => roll.work[i].t)
                    // a click on the empty grid lets them go, and a drag there boxes both
                    click(6, a)
                    r.letGo = roll.sel.length
                    drag(0.5, a, 2.8, b)
                    r.box = [roll.sel.map(i => roll.work[i].t), notes().length]
                    // a box over one, then ⇧ a box over the other: both
                    click(6, a)
                    drag(0.5, a, 1.6, a)
                    drag(1.8, b, 2.8, b, Qt.ShiftModifier)
                    r.addBox = roll.sel.map(i => roll.work[i].t)
                    // a drag on a note not picked picks it alone and moves it
                    click(6, a)
                    drag(2, b, 5, b)
                    r.dragOne = [notes(), roll.sel.map(i => roll.work[i].t)]
                    song.undo(); wait(30)
                    // a double click on a note erases nothing
                    const p = at(1, a)
                    mouseDoubleClickSequence(all, p.x, p.y); wait(30)
                    r.double = notes().length
                    out[kind] = r
                }
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Tools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name in ("kit", "qmldir"):
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        cls.out = json.loads(found.group(1)) if found else None

    def check(self, kind, a, b):
        self.assertIsNotNone(self.out, self.log[-3000:])
        self.assertNotIn("error", self.out)
        r = self.out[kind]
        # Draw as before
        self.assertEqual(r["drawClick"], [3, 1])
        self.assertEqual(r["drawDrag"], [[[2, b], [4, a]], []])
        # Select never makes a note with a click
        self.assertEqual(r["selEmpty"], [[[1, a], [2, b]], [], 0])
        self.assertEqual(r["pick"], [1])
        self.assertEqual(r["add"], [1, 2])
        self.assertEqual(r["toggle"], [1])
        self.assertEqual(r["both"], 2)
        self.assertEqual(r["move"], [[[3, a], [4, b]], 1, 2])
        self.assertEqual(r["narrow"], [2])
        self.assertEqual(r["letGo"], 0)
        self.assertEqual(r["box"], [[1, 2], 2])
        self.assertEqual(r["addBox"], [1, 2])
        self.assertEqual(r["dragOne"], [[[1, a], [5, b]], [5]])
        self.assertEqual(r["double"], 2)

    def test_piano_roll(self):
        self.check("keys", 45, 48)

    def test_drum_lane(self):
        self.check("drums", 36, 38)

    def test_clean_log(self):
        self.assertNotRegex(self.log, r"binding loop|TypeError|ReferenceError")


@unittest.skipUnless(NODE, "needs node")
class Union(unittest.TestCase):
    def test_union(self):
        src = (HERE / "select.js").read_text(encoding="utf-8").replace(".pragma library", "", 1)
        with tempfile.TemporaryDirectory() as d:
            prog = Path(d) / "run.js"
            prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(union([3, 1], [2, 3, 0])))\n", encoding="utf-8")
            got = subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(got), [0, 1, 2, 3])


if __name__ == "__main__":
    unittest.main()
