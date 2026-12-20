#!/usr/bin/env python3
"""The notes a ⇧ drag repeats along a row of the roll (#5326, select.js repeat): one a grid step from where the drag
began to where it is, skipping the steps where the key already sounds. select.js is QML's JavaScript (.pragma library);
it runs here in node, its pragma line left out. And the drag in the roll itself (PianoRoll.qml with Song.qml, in
Quickshell offscreen with a stub engine): dragging back takes notes off, the new notes are selected, one undo step.

    .github/ci/check.py --test plugins/studio/app/repeat_test.py
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
QS = shutil.which("qs")
HERE = Path(__file__).resolve().parent
JS = HERE / "select.js"

# A roll on a song's bass track, its notes committed as Studio does (Song.setNotes): a drag on A2 (45) at 1/8 to beat
# 3.9, back to 1.9 before it is let go, then another drag over the same row, and an undo
SHELL = r'''
import QtQuick
import Quickshell
import qs
ShellRoot {
    QtObject { id: eng; property bool playing: false; function send(o) {} }
    Song { id: song; engine: eng }
    PianoRoll {
        id: roll
        width: 1200; height: 600
        c: Theme
        track: song.project ? song.project.tracks[0] : null
        root: 9; scale: "minor"; grid: 0.5; beats: song.beats
        onCommit: notes => song.setNotes(0, notes)
    }
    property var out: ({})
    function keys() { return song.project.tracks[0].notes.map(n => n.t) }
    Timer {
        interval: 50; running: true
        onTriggered: {
            song.open({ bars: 2, beatsPerBar: 4, tracks: [{ id: 1, kind: "synth", notes: [{ t: 1, len: 0.5, key: 45, vel: 90 }] }] },
                      "/nonexistent/x.studio")
            roll.tests.testRepeat(0, 3.9, 45, false)
            out.whileDragging = roll.work.length
            roll.pen.repeatTo(1.9 * roll.ppb)
            roll.pen.repeatEnd()
            out.afterBack = keys()
            out.sel = roll.sel
            out.vel = song.project.tracks[0].notes.map(n => n.vel)
            // Over the same row again: nothing new, nothing to undo
            out.again = roll.tests.testRepeat(0, 1.9, 45, true) && roll.sel.length
            song.undo()
            out.undone = keys()
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


def repeat(notes, key, t0, t1, grid, beats=32):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    call = "repeat(%s, %d, %r, %r, %r, %r)" % (json.dumps(notes), key, t0, t1, grid, beats)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True).stdout)


def n(t, key, length, vel=100):
    return {"t": t, "len": length, "key": key, "vel": vel}


@unittest.skipUnless(NODE, "needs node")
class Repeat(unittest.TestCase):
    def test_a_bar_of_sixteenths(self):
        # From inside the first step to inside the last one of a 4/4 bar: 16 hi-hats, all selected
        out = repeat([], 42, 0.1, 3.9, 0.25)
        self.assertEqual(out["notes"], [n(i * 0.25, 42, 0.25) for i in range(16)])
        self.assertEqual(out["sel"], list(range(16)))

    def test_eighths_and_dragging_left(self):
        # Begun at beat 2 and dragged back to beat 0.6: the steps 0.5 … 2, as from left to right
        out = repeat([], 45, 2.2, 0.6, 0.5)
        self.assertEqual(out["notes"], [n(t, 45, 0.5) for t in (0.5, 1, 1.5, 2)])

    def test_dragging_back_takes_them_off(self):
        # The drag works on the notes as they were when it began, so a shorter drag gives fewer
        self.assertEqual(len(repeat([], 45, 0, 3.9, 0.5)["notes"]), 8)
        self.assertEqual(len(repeat([], 45, 0, 1.9, 0.5)["notes"]), 4)
        self.assertEqual(len(repeat([], 45, 0, 0, 0.5)["notes"]), 1)

    def test_steps_where_the_key_sounds_are_skipped(self):
        old = [n(1, 42, 0.25), n(2, 42, 1.0), n(0.5, 40, 0.25), n(0, 42, 0.1)]
        out = repeat(old, 42, 0, 3.9, 0.5)
        # 0 has a note, 1 starts one, 2 and 2.5 are held by the long one; another key's note (40) doesn't count
        self.assertEqual(out["notes"], old + [n(t, 42, 0.5) for t in (0.5, 1.5, 3, 3.5)])
        self.assertEqual(out["sel"], [4, 5, 6, 7])

    def test_a_note_ending_on_the_step_does_not_skip_it(self):
        out = repeat([n(0, 42, 0.5)], 42, 0, 0.9, 0.5)
        self.assertEqual(out["notes"][1:], [n(0.5, 42, 0.5)])

    def test_stops_at_the_song_end(self):
        out = repeat([], 42, 3, 9, 0.5, beats=4)
        self.assertEqual(out["notes"], [n(3, 42, 0.5), n(3.5, 42, 0.5)])


@unittest.skipUnless(QS, "needs quickshell (qs)")
class RepeatDrag(unittest.TestCase):
    def test_drag_back_selection_and_one_undo_step(self):
        with tempfile.TemporaryDirectory() as d:
            # The app's files (its kit and Theme through their links) beside this shell instead of its own
            for f in HERE.iterdir():
                if f.name != "shell.qml" and not f.name.endswith(".py"):
                    os.symlink(f, Path(d) / f.name)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        # 0 … 3.5 but 1, which had a note: 7 new ones while dragging, then back to 1.5
        self.assertEqual(out["whileDragging"], 8)
        self.assertEqual(out["afterBack"], [1, 0, 0.5, 1.5])
        self.assertEqual(out["sel"], [1, 2, 3])
        self.assertEqual(out["vel"], [90, 100, 100, 100])
        self.assertEqual(out["again"], 0)
        # One undo step takes the whole drag back
        self.assertEqual(out["undone"], [1])


if __name__ == "__main__":
    unittest.main()
