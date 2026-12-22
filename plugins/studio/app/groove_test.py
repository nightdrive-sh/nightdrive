#!/usr/bin/env python3
"""Quantize and Humanize (#5371, groove.js): q pulls the selected notes (none: the track's) half way to the grid, q again
right after all the way, lengths kept; ⇧Q moves their starts a few ms and their velocities a little, at random. Each
press one undo step, the selection kept. groove.js in node, and the keys (StudioKeys.qml) on PianoRoll.qml with
Song.qml in a Quickshell window, offscreen.

    .github/ci/check.py --test plugins/studio/app/groove_test.py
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


def run(call):
    src = (HERE / "groove.js").read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True).stdout)


def n(t, key=60, length=0.25, vel=100, **more):
    return dict({"t": t, "len": length, "key": key, "vel": vel}, **more)


@unittest.skipUnless(NODE, "needs node")
class Groove(unittest.TestCase):
    def test_quantize_half_then_full(self):
        notes = [n(0.3), n(1.05, length=0.4), n(2)]
        half = run("quantize(%s, [0, 1, 2], 0.25, 0.5, 8)" % json.dumps(notes))
        self.assertEqual([x["t"] for x in half], [0.275, 1.025, 2])
        self.assertEqual(half[1]["len"], 0.4)    # the end moves with the start
        full = run("quantize(%s, [0, 1, 2], 0.25, 1, 8)" % json.dumps(half))
        self.assertEqual([x["t"] for x in full], [0.25, 1, 2])
        # Only the notes asked for; none to move: null
        self.assertEqual(run("quantize(%s, [1], 0.25, 1, 8)" % json.dumps(notes))[0]["t"], 0.3)
        self.assertIsNone(run("quantize(%s, [0, 1, 2], 0.25, 1, 8)" % json.dumps(full)))

    def test_quantize_stays_in_the_song_and_keeps_fields(self):
        # Nearest line is the song's end: the last one before it instead; a linked copy's and an effect's tags kept
        out = run("quantize(%s, [0, 1], 1, 1, 4)" % json.dumps([n(3.8, r=2, fx=5), n(0.1, vel=40)]))
        self.assertEqual(out, [n(3, r=2, fx=5), n(0, vel=40)])

    def test_humanize_within_bounds(self):
        notes = [n(0), n(1, vel=125), n(2, vel=3), n(3)]
        # 120 bpm: 0.5 s a beat, so 12 ms is 0.024 beats; a fixed sequence of dice
        out = run("(function () { var r = [0, 0, 0, 0, 1, 1, 1, 1, 0.5, 0.5, 0.5, 0.5], i = 0;"
                  " return humanize(%s, [0, 1, 2], 12, 8, 0.5, 8, [], function () { return r[i++ %% r.length] }) })()"
                  % json.dumps(notes))
        self.assertEqual([x["t"] for x in out], [0, 1.024, 2, 3])     # 0 can't go earlier
        self.assertEqual([x["vel"] for x in out], [92, 127, 3, 100])  # within 1–127; note 3 not asked for

    def test_humanize_at_random(self):
        notes = [n(i) for i in range(32)]
        out = run("humanize(%s, %s, 12, 8, 0.5, 64)" % (json.dumps(notes), list(range(32))))
        dts = [x["t"] - i for i, x in enumerate(out)]
        vels = [x["vel"] - 100 for x in out]
        self.assertTrue(all(-0.024 - 1e-6 <= d <= 0.024 + 1e-6 for d in dts), dts)
        self.assertTrue(all(-8 <= v <= 8 for v in vels), vels)
        self.assertGreater(len(set(dts)), 4)
        self.assertGreater(len(set(vels)), 3)


def linked(prog):
    """prog with groove.js and regions.js loaded, a track whose pattern (notes at 0 and 2, 4 beats) is linked at 0 and
    4 as `t`, its spans `sp`; its last line an expression whose value comes back"""
    src = "".join((HERE / f).read_text(encoding="utf-8").replace(".pragma library", "", 1) + "\n"
                  for f in ("regions.js", "groove.js"))
    setup = """
var tr = { id: 1, kind: "synth", notes: [{ t: 0, len: 1, key: 60, vel: 100 }, { t: 2.9, len: 1, key: 62, vel: 100 }] }
var a = pasteLinked(tr, { notes: [], track: 1, src: tr.notes, link: null }, 4, 4, 16)
var t = a.track, sp = spans(t)
function heard(tk) { return tk.notes.map(function (x) { return [x.t, x.key, x.vel] }).sort(function (x, y) { return x[0] - y[0] }) }
"""
    lines = prog.strip().split("\n")
    body = setup + "\n".join(lines[:-1]) + "\nprocess.stdout.write(JSON.stringify(" + lines[-1] + "))\n"
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "run.js"
        f.write_text(src + body, encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(f)], capture_output=True, text=True, check=True).stdout)


@unittest.skipUnless(NODE, "needs node")
class Linked(unittest.TestCase):
    """A linked copy's note (#5323) changes alike in every copy and stays in its region: else fold would double it in
    every copy, or take it out of the others"""

    def test_setup(self):
        self.assertEqual(linked("heard(t)"), [[0, 60, 100], [2.9, 62, 100], [4, 60, 100], [6.9, 62, 100]])

    def test_humanize_every_copy_alike(self):
        out = linked("""
var all = t.notes.map(function (x, i) { return i })
var r = [0.9, 0.9, 0.1, 0.1, 0.2, 0.2, 0.7, 0.7], i = 0
var h = humanize(t.notes, all, 12, 8, 0.5, 16, sp, function () { return r[i++ % r.length] })
heard(fold(t, h, false))""")
        # Four notes still, each pattern note moved and made louder or softer once, in both copies
        self.assertEqual(out, [[0.0192, 60, 94], [2.8856, 62, 103], [4.0192, 60, 94], [6.8856, 62, 103]])

    def test_humanize_keeps_a_copys_first_note_in_it(self):
        # Only the second copy's notes, its first note told to go early: it stays at its region's start, the first
        # copy keeps its note
        out = linked("""
var mine = t.notes.map(function (x, i) { return x.r === sp[1].id ? i : -1 }).filter(function (i) { return i >= 0 })
var h = humanize(t.notes, mine, 12, 0, 0.5, 16, sp, function () { return 0 })
heard(fold(t, h, false))""")
        self.assertEqual([x[1] for x in out], [60, 62, 60, 62])
        self.assertEqual([x[0] for x in out][0::2], [0, 4])

    def test_quantize_stays_in_the_region(self):
        # The note at 2.9 (6.9): grid 1/4 takes it to 3, inside; grid 4 would take it to the region's end: it stays
        self.assertEqual(linked("""
var all = t.notes.map(function (x, i) { return i })
heard(fold(t, quantize(t.notes, all, 0.25, 1, 16, sp), false))"""),
            [[0, 60, 100], [3, 62, 100], [4, 60, 100], [7, 62, 100]])
        self.assertIsNone(linked("""
quantize(t.notes, t.notes.map(function (x, i) { return i }), 4, 1, 16, sp)"""))


RUNNER = """
import QtQuick
import Quickshell
import qs
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 1000; implicitHeight: 320
        QtObject { id: eng; property bool playing: false; function send(o) {} }
        Song { id: song; engine: eng }
        PianoRoll {
            id: roll
            anchors.fill: parent
            c: Theme
            track: song.project ? song.project.tracks[0] : null
            root: 9; scale: "minor"; grid: 0.25; beats: song.beats
            onCommit: notes => song.setNotes(0, notes, true)
        }
        // What StudioKeys asks of the window
        Item {
            id: studio
            property var said: []
            readonly property var track: song.track
            readonly property bool audioTrack: false
            readonly property var project: song.project
            readonly property bool panelOpen: false
            readonly property QtObject look: QtObject { function moved(e) {} }
            function say(text) { said.push(text) }
        }
        Item { id: sheet; property bool shown: false; function pressed(e) {} }
        StudioKeys { id: keys; studio: studio; song: song; roll: roll; lane: sheet; sheet: sheet; sections: sheet }
        function press(text) { keys.pressed({ key: 0, text: text, modifiers: text === "Q" ? Qt.ShiftModifier : Qt.NoModifier, isAutoRepeat: false, accepted: false }) }
        function ts() { return song.project.tracks[0].notes.map(n => n.t) }
        function vels() { return song.project.tracks[0].notes.map(n => n.vel) }
        function go() {
            const out = {}
            song.open({ bars: 2, beatsPerBar: 4, tempo: 120, tracks: [{ id: 1, kind: "synth", notes: [
                { t: 0.3, len: 0.5, key: 57, vel: 90 }, { t: 1.05, len: 1, key: 57, vel: 50 }, { t: 2, len: 1, key: 60, vel: 70 }] }] },
                "/nonexistent/x.studio")
            let undos = song.undoStack.length
            // The selected one only: half, then all the way, then nothing more; the selection kept throughout
            roll.sel = [0]
            press("q"); out.half = [ts(), roll.sel.slice()]
            press("q"); out.full = [ts(), roll.sel.slice(), song.track.notes[0].len]
            press("q"); out.again = ts()
            out.undos = song.undoStack.length - undos
            out.said = studio.said.slice()
            // None selected: the track's. An edit between the presses starts over at half
            roll.sel = []
            press("q"); press("u"); out.track = ts()
            song.undo(); song.undo(); song.undo()
            out.undone = ts()
            press("q")
            song.setNotes(0, song.track.notes.concat([{ t: 6, len: 1, key: 64, vel: 100 }]), true)
            press("q"); out.afterEdit = ts()
            // Humanize: each press one undo step, starts within 12 ms (0.024 beats at 120) and velocities within 8
            const t0 = ts(), v0 = vels()
            undos = song.undoStack.length
            press("Q")
            out.human = [ts().map((t, i) => Math.abs(t - t0[i]) <= 0.024 + 1e-6), vels().map((v, i) => Math.abs(v - v0[i]) <= 8),
                         song.undoStack.length - undos]
            press("Q")
            out.humanUndos = song.undoStack.length - undos
            out.lastSaid = studio.said[studio.said.length - 1]
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        Timer { running: true; interval: 300; onTriggered: { try { win.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Keys(unittest.TestCase):
    def test_q_and_shift_q(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name == "kit":
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            done = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60)
        log = done.stdout + done.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(found, log[-3000:])
        self.assertEqual(json.loads(found.group(1)), {
            "half": [[0.275, 1.05, 2], [0]],
            "full": [[0.25, 1.05, 2], [0], 0.5],
            "again": [0.25, 1.05, 2],
            "undos": 2,
            "said": ["The selected notes half way to the grid: q again for all the way",
                     "The selected notes on the grid", "On the grid already"],
            # u (unlink) with nothing selected does nothing to the notes, but isn't a q: the first q's half stands
            "track": [0.25, 1.025, 2],
            "undone": [0.3, 1.05, 2],
            # q (half), then a note added: the next q is half again (of what is left), not all the way
            "afterEdit": [0.2625, 1.0125, 2, 6],
            "human": [[True] * 4, [True] * 4, 1],
            "humanUndos": 2,
            "lastSaid": "4 notes humanized: a little off the grid, softer or louder",
        })


if __name__ == "__main__":
    unittest.main()
