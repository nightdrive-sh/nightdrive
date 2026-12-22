#!/usr/bin/env python3
"""The points dragged on the synth's curve (#5370, curvehandles.js, CurveHandles.qml): each stands on the curve as the
picture draws it, for every preset; moved, it lands where the pointer went, and only its own knobs change. Then with real
mouse input (QtTest) on the synth's page in Quickshell offscreen: a drag turns the knobs as one undo step, a click changes
nothing and leaves no step, back where it began is as before, ⇧ goes a quarter of the way, straight up on Brightness's
peak leaves its Rise alone, a double click puts back the preset's place, and Tone has no points.

    .github/ci/check.py --test plugins/studio/app/curvehandles_test.py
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
QS = shutil.which("qs")


def strip(name):
    return "\n".join(l for l in (HERE / name).read_text(encoding="utf-8").splitlines()
                     if not l.startswith((".pragma", ".import")))


def run(body):
    src = ("const Rows = (function () {\n" + strip("synthrows.js")
           + "\nreturn { ROWS, ROW_KEYS, RISE, FALL, SLIDE, BEND_SEMI, PEAK_OCT, clamp, cutoffKnob, mapped, lane } })()\n"
           + strip("presets.js") + "\n" + strip("curvehandles.js") + body)
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "run.js"
        f.write_text(src, encoding="utf-8")
        p = subprocess.run([NODE, str(f)], capture_output=True, text=True)
        if p.returncode:
            raise AssertionError(p.stderr)
        return json.loads(p.stdout)


# Every preset as it is and with every row knob at a few places, the wobbles off as the points leave them out
SOUNDS = r'''
const sounds = []
for (const p of LIST) for (const v of [null, 0, 0.3, 0.6, 1]) {
    const s = Object.assign({}, p.synth)
    if (v !== null) for (const k of Rows.ROW_KEYS) s[k] = v
    s.ampWobble = s.cutWobble = s.pitchWobble = 0
    sounds.push(s)
}
const all = []
for (const s of sounds) for (const id in POINTS) for (const p of POINTS[id]) all.push([s, id, p])
'''


@unittest.skipUnless(NODE, "needs node")
class Points(unittest.TestCase):
    def test_each_stands_on_the_curve(self):
        got = run(SOUNDS + r'''
let worst = 0, n = 0, out = 0
for (const [s, id, p] of all) {
    const m = Rows.mapped(s), a = at(id, p.id, m, 4, 2)
    if (!a) continue
    n++
    if (!(a.t >= 0 && a.t <= 4 && a.v >= 0 && a.v <= 1)) out++
    worst = Math.max(worst, Math.abs(a.v - Rows.lane(id, m, a.t, 2)))
}
process.stdout.write(JSON.stringify({ worst, n, out }))
''')
        self.assertGreater(got["n"], 200)
        self.assertEqual(got["out"], 0)
        self.assertLess(got["worst"], 1e-6)

    def test_moved_it_lands_under_the_pointer(self):
        # A sound with room every way, each point moved a little each way it goes
        got = run(r'''
const s = { ampRise: 0.7, ampFall: 0.55, ampHold: 0.5, ampTail: 0.6, cutRest: 0.4, cutPeak: 0.4, cutRise: 0.7, cutFall: 0.5,
            pitchBend: 0.75, pitchSlide: 0.6, ampWobble: 0, cutWobble: 0, pitchWobble: 0 }
const m = Rows.mapped(s), out = []
for (const id in POINTS) for (const p of POINTS[id]) for (const [dt, dv] of [[0.05, 0.06], [-0.04, -0.05]]) {
    const o = moved(id, p.id, m, p.x ? dt : null, p.y ? dv : null, 4, 2)
    const a = at(id, p.id, m, 4, 2), b = at(id, p.id, Rows.mapped(Object.assign({}, s, o)), 4, 2)
    out.push([id + ":" + p.id, Object.keys(o).sort().join(), [p.x, p.y].filter(k => k).sort().join(),
              p.x ? b.t - a.t - dt : 0, p.y ? b.v - a.v - dv : 0])
}
process.stdout.write(JSON.stringify(out))
''')
        self.assertEqual(len(got), 18)
        for name, keys, own, off_t, off_v in got:
            self.assertEqual(keys, own, name)
            self.assertLess(abs(off_t), 1e-6, name)
            self.assertLess(abs(off_v), 1e-6, name)

    def test_back_from_past_the_picture(self):
        # A knob past what the picture shows: a first px back is no jump, and once what was over is taken up the point
        # trails the pointer by no more than that room
        got = run(r'''
const base = { ampWobble: 0, cutWobble: 0, pitchWobble: 0, ampHold: 0.5, ampRise: 0.3, cutRise: 0.3 }, out = []
for (const [id, p, set, dt, dv] of [["loud", "tail", { ampTail: 1 }, -1, null], ["loud", "fall", { ampFall: 1 }, -1, null],
        ["loud", "rise", { ampRise: 1 }, -1, null], ["bright", "peak", { cutRest: 0.8, cutPeak: 1 }, null, -0.3],
        ["bright", "fall", { cutFall: 1, cutPeak: 0.5, cutRest: 0.2 }, -1, null]]) {
    const s = Object.assign({}, base, set), m = Rows.mapped(s), a = at(id, p, m, 4, 2)
    const go = f => Object.assign({}, s, moved(id, p, m, dt && dt * f, dv && dv * f, 4, 2))
    const b = at(id, p, Rows.mapped(go(1)), 4, 2), near = go(0.005), k = Object.keys(set).pop()
    out.push([p, Math.abs(near[k] - s[k]), dt ? (b.t - a.t - dt) / 4 : b.v - a.v - dv])
}
process.stdout.write(JSON.stringify(out))
''')
        self.assertEqual(len(got), 5)
        for name, jump, trail in got:
            self.assertLess(jump, 0.05, name)
            self.assertGreater(trail, -1e-6, name)
            self.assertLess(trail, 0.151 if name == "peak" else 0.041, name)

    def test_past_the_ends_it_stops(self):
        got = run(SOUNDS + r'''
let bad = 0
for (const [s, id, p] of all) for (const d of [-9, 9]) {
    const o = moved(id, p.id, Rows.mapped(s), p.x ? d : null, p.y ? d : null, 4, 2)
    for (const k in o) if (!(o[k] === (d < 0 ? 0 : 1))) bad++
}
process.stdout.write(JSON.stringify(bad))
''')
        self.assertEqual(got, 0)


RUNNER = r"""
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 1300; implicitHeight: 460
        AppLook { id: look }
        QtObject { id: eng; property bool playing: false; function send(o) {} }
        Song { id: song; engine: eng }
        Item {
            id: all
            anchors.fill: parent
            SynthRows {
                id: page
                anchors.fill: parent
                c: look
                synth: song.track ? song.track.synth : null
                sound: (song.track ? song.track.id : "") + ":" + song.era
                onPickRow: i => page.row = i
                onEdit: ch => song.setSynth(song.picked, ch)
                onStarted: song.beginGesture()
                onFinished: song.endGesture()
            }
        }
        TestCase {
            id: tc; when: false; name: "points"
            function find(it, name) {
                if (it.objectName === name) return it
                for (const k of it.children) { const f = find(k, name); if (f) return f }
                return null
            }
            function where(id) {
                const hs = find(page, "curveHandles"), s = hs.spots[hs.points.findIndex(p => p.id === id)]
                return hs.mapToItem(all, s.x, s.y)
            }
            function drag(id, path, mods) {
                const a = where(id), m = mods || 0
                mousePress(all, a.x, a.y, Qt.LeftButton, m)
                let l = a
                for (const [dx, dy] of path) { l = Qt.point(a.x + dx, a.y + dy); mouseMove(all, l.x, l.y, -1, Qt.LeftButton, m) }
                mouseRelease(all, l.x, l.y, Qt.LeftButton, m); wait(20)
            }
            function keys() { const s = song.track.synth, o = {}; for (const k in s) if (/^(amp|cut|pitch)/.test(k)) o[k] = s[k]; return o }
            function go() {
                const out = {}, steps = () => song.undoStack.length
                const fresh = () => { song.open({ bars: 4, beatsPerBar: 4, tracks: [{ id: 1, kind: "synth", name: "S", notes: [],
                    synth: { wave: 0.67, bright: 0.4, shape: 0.3, length: 0.5, bite: 0.5 } }] }, "/nonexistent/x.studio"); wait(60) }
                fresh()
                let a = where("hold"), s = steps()
                mouseClick(all, a.x, a.y); wait(20)
                out.click = [keys(), steps() - s]
                drag("hold", [[0, -10], [0, -20], [0, -30]])
                const b = where("hold")
                out.hold = [Object.keys(keys()), Math.round(b.y - a.y), steps() - s]
                song.undo(); wait(20)
                out.undone = keys()
                drag("tail", [[40, 0], [20, 0], [0, 0]])
                out.back = keys()
                a = where("rise"); drag("rise", [[40, 0], [80, 0]], Qt.ShiftModifier)
                out.fine = Math.round(where("rise").x - a.x)
                a = where("rise"); wait(600); mouseDoubleClickSequence(all, a.x, a.y); wait(20)
                out.reset = keys()
                page.row = 1; wait(40)
                drag("peak", [[2, -10], [3, -30]])
                out.peak = Object.keys(keys())
                drag("peak", [[20, -10], [40, -10]])
                out.peakBoth = Object.keys(keys()).sort()
                page.row = 3; wait(40)
                out.tone = find(page, "curveHandles").spots.length
                // Another tile picked by the keyboard mid-drag ends it, its undo step too
                page.row = 0; wait(40)
                a = where("hold")
                mousePress(all, a.x, a.y); mouseMove(all, a.x, a.y - 20, -1, Qt.LeftButton)
                const began = song.gesture
                page.row = 2; wait(20)
                out.left = [began, song.gesture]
                mouseRelease(all, a.x, a.y - 20)
                // Another track picked, or an undo, mid-drag: the pointer's next move writes nothing there
                song.addTrack("synth"); song.pick(0); page.row = 0; wait(600)
                const other = JSON.stringify(song.project.tracks[1].synth)
                a = where("hold")
                mousePress(all, a.x, a.y); mouseMove(all, a.x, a.y + 20, -1, Qt.LeftButton)
                const before = song.gesture
                song.pick(1); wait(20)
                mouseMove(all, a.x, a.y + 40, -1, Qt.LeftButton); mouseRelease(all, a.x, a.y + 40)
                out.other = [before, JSON.stringify(song.project.tracks[1].synth) === other, song.gesture]
                song.pick(0); wait(600)      // not a double click with the press before
                a = where("hold")
                const was = JSON.stringify(song.track.synth)
                mousePress(all, a.x, a.y); mouseMove(all, a.x, a.y + 20, -1, Qt.LeftButton)
                const turned = JSON.stringify(song.track.synth) !== was
                song.undo(); wait(20)
                mouseMove(all, a.x, a.y + 40, -1, Qt.LeftButton); mouseRelease(all, a.x, a.y + 40)
                out.undo = [turned, JSON.stringify(song.track.synth) === was, song.gesture]
                return out
            }
        }
        Timer {
            interval: 400; running: true
            onTriggered: {
                let r
                try { r = JSON.stringify(tc.go()) } catch (e) { r = JSON.stringify({ error: String(e) + e.stack }) }
                console.warn("RESULT " + r)
                Qt.exit(0)
            }
        }
    }
}
"""


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Mouse(unittest.TestCase):
    def test_a_drag_turns_the_knobs(self):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d) / "app"
            # The links to the kit and the desktop's parts as real files, the test's window as the shell
            shutil.copytree(HERE, app, ignore=shutil.ignore_patterns("*_test.py", "shell.qml", "__pycache__"))
            (app / "shell.qml").write_text(RUNNER, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(app / "shell.qml")], env=env, capture_output=True, text=True, timeout=60)
        log = p.stdout + p.stderr
        m = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(m, log)
        out = json.loads(m.group(1))
        self.assertNotIn("error", out)
        self.assertNotRegex(log, r"(TypeError|ReferenceError)")
        self.assertEqual(out["click"], [{}, 0])
        self.assertEqual(out["hold"], [["ampHold"], -30, 1])
        self.assertEqual(out["undone"], {})
        self.assertEqual(out["back"], {})
        self.assertEqual(out["fine"], 20)
        self.assertEqual(out["reset"], {})
        self.assertEqual(out["peak"], ["cutPeak"])
        self.assertEqual(out["peakBoth"], ["cutPeak", "cutRise"])
        self.assertEqual(out["tone"], 0)
        self.assertEqual(out["left"], [True, False])
        self.assertEqual(out["other"], [True, True, False])
        self.assertEqual(out["undo"], [True, True, False])


if __name__ == "__main__":
    unittest.main()
