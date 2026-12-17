#!/usr/bin/env python3
"""The wheel over a note in the roll sets its velocity (#5366, VelocityWheel.qml): a notch is 4, ⇧ 1, kept within
1–127; over a selected note every selected note's changes by the same amount; a turn is one undo step and the note is
heard at its new velocity once it stops. Elsewhere the wheel scrolls as before, a scroll begun off a note stays a
scroll as notes come under the pointer, and Ctrl + wheel zooms. Real wheel events (QtTest) on PianoRoll.qml with
Song.qml and a stub engine, in a Quickshell window, offscreen. And select.js addVel in node.

    .github/ci/check.py --test plugins/studio/app/velocity_wheel_test.py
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
import qs
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 1000; implicitHeight: 320
        property var heard: []
        QtObject { id: eng; property bool playing: false; function send(o) {} }
        Song { id: song; engine: eng }
        PianoRoll {
            id: roll
            anchors.fill: parent
            c: Theme
            track: song.project ? song.project.tracks[0] : null
            root: 9; scale: "minor"; grid: 0.5; beats: song.beats
            onCommit: notes => song.setNotes(0, notes, true)
            onGestureBegin: song.beginGesture()
            onGestureEnd: song.endGesture()
            onAudition: (key, vel) => win.heard.push([key, vel])
        }
        TestCase {
            id: tc; when: false; name: "velwheel"
            function vels() { return song.project.tracks[0].notes.map(n => n.vel) }
            // Notches (- down) of the wheel over (beat, key), as one turn, then the pause that ends it
            function wheel(t, key, n, mods) {
                const x = roll.keysW + t * roll.ppb - roll.viewX + 2, y = roll.rulerH + roll.yOf(key) - roll.viewY
                for (let i = 0; i < Math.abs(n); i++) mouseWheel(roll, x, y, 0, n > 0 ? 120 : -120, Qt.NoButton, mods || Qt.NoModifier)
                wait(roll.velocity.idle + 150)
            }
            function go() {
                const out = {}
                song.open({ bars: 2, beatsPerBar: 4, tracks: [{ id: 1, kind: "synth", notes: [
                    { t: 0, len: 1, key: 57, vel: 90 }, { t: 2, len: 1, key: 57, vel: 50 }, { t: 4, len: 1, key: 60, vel: 70 }] }] },
                    "/nonexistent/x.studio")
                wait(100)
                let undos = song.undoStack.length
                wheel(0.5, 57, 3)
                out.up = [vels(), song.undoStack.length - undos, win.heard.slice()]
                wheel(0.5, 57, -2, Qt.ShiftModifier)
                out.fine = vels()
                wheel(0.5, 57, 20)
                out.top = vels()[0]
                wheel(0.5, 57, -40)
                out.bottom = vels()[0]
                song.undo()
                out.undone = vels()[0]
                // A selection: both selected notes by the same amount, the third left alone
                roll.sel = [0, 1]
                wheel(2.5, 57, 1)
                out.selected = vels()
                roll.sel = []
                // The empty grid scrolls; a scroll begun there stays one when the next notch is over a note
                const y0 = roll.viewY
                wheel(6.5, 57, -2)
                out.scrolled = [roll.viewY !== y0, vels()]
                const x = roll.keysW + 6.5 * roll.ppb + 2, y = roll.rulerH + roll.yOf(57) - roll.viewY
                mouseWheel(roll, x, y, 0, 120, Qt.NoButton, Qt.NoModifier)
                mouseWheel(roll, roll.keysW + 0.5 * roll.ppb + 2, y, 0, 120, Qt.NoButton, Qt.NoModifier)
                wait(roll.velocity.idle + 150)
                out.scrollStays = vels()
                // Ctrl zooms, over a note too
                const z = roll.zoom
                wheel(0.5, 57, 1, Qt.ControlModifier)
                out.zoom = [roll.zoom > z, vels()]
                // A sideways swipe mid-turn scrolls (zoomed in, there is room)
                const vx = roll.viewX
                const sy = roll.rulerH + roll.yOf(57) - roll.viewY
                mouseWheel(roll, roll.keysW + 2 * roll.ppb - roll.viewX + 2, sy, 0, 120, Qt.NoButton, Qt.NoModifier)
                mouseWheel(roll, roll.keysW + 2 * roll.ppb - vx + 2, sy, -240, 0, Qt.NoButton, Qt.NoModifier)
                out.sideways = roll.viewX > vx
                wait(roll.velocity.idle + 150)
                roll.zoom = 1; roll.velocity.finish()
                wait(50)
                // A key's edit mid-turn ends the turn: its own undo step, and the next notch turns the note under the
                // pointer, not the one now at the index the turn began on
                const before = vels()
                undos = song.undoStack.length
                const x2 = roll.keysW + 2.5 * roll.ppb - roll.viewX + 2, y2 = roll.rulerH + roll.yOf(57) - roll.viewY
                mouseWheel(roll, x2, y2, 0, 120, Qt.NoButton, Qt.NoModifier)
                roll.sel = [0]; roll.deleteSelected()
                mouseWheel(roll, x2, y2, 0, 120, Qt.NoButton, Qt.NoModifier)
                wait(roll.velocity.idle + 150)
                out.midEdit = [before, vels(), song.undoStack.length - undos]
                song.undo()
                out.midEditUndo = vels()
                // For a picture: a held turn shows its tip
                out.tip = [roll.velocity.test(4, 60, 2, false, true), roll.velocity.turning]
                roll.velocity.finish()
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""


def add_vel(notes, idx, d):
    src = (HERE / "select.js").read_text(encoding="utf-8").replace(".pragma library", "", 1)
    call = "addVel(%s, %s, %r)" % (json.dumps(notes), json.dumps(idx), d)
    with tempfile.TemporaryDirectory() as tmp:
        prog = Path(tmp) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True).stdout)


@unittest.skipUnless(NODE, "needs node")
class AddVel(unittest.TestCase):
    def test_same_amount_within_1_127(self):
        notes = [{"t": 0, "len": 1, "key": 60, "vel": 120}, {"t": 1, "len": 1, "key": 62, "vel": 3},
                 {"t": 2, "len": 1, "key": 64}, {"t": 3, "len": 1, "key": 65, "vel": 64, "r": 2}]
        self.assertEqual([n["vel"] for n in add_vel(notes, [0, 2, 3], 10)], [127, 3, 110, 74])
        self.assertEqual([n.get("vel") for n in add_vel(notes, [1], -8)], [120, 1, None, 64])
        # A linked copy's note stays its copy's; the list given isn't changed
        self.assertEqual(add_vel(notes, [3], 1)[3]["r"], 2)
        self.assertEqual(notes[0]["vel"], 120)


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Wheel(unittest.TestCase):
    def test_wheel_over_notes_and_elsewhere(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name == "kit":
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(found, log[-3000:])
        self.assertEqual(json.loads(found.group(1)), {
            # Three notches up: 4 each, one undo step, heard once at the end
            "up": [[102, 50, 70], 1, [[57, 102]]],
            "fine": [100, 50, 70],
            "top": 127,
            "bottom": 1,
            "undone": 127,
            # 127 can't go higher, the other goes on by the same 4
            "selected": [127, 54, 70],
            "scrolled": [True, [127, 54, 70]],
            "scrollStays": [127, 54, 70],
            "zoom": [True, [127, 54, 70]],
            "sideways": True,
            # (58: the sideways check's notch.) + 4 before the delete, + 4 after it on the same note (now the first);
            # three undo steps, the last taking back only the second turn
            "midEdit": [[127, 58, 70], [66, 70], 3],
            "midEditUndo": [62, 70],
            "tip": [True, True],
        })


if __name__ == "__main__":
    unittest.main()
