#!/usr/bin/env python3
"""The synth's Wave and Shift as steps (#5377, wavesteps.js): a wave between two (an old song's, a preset's) stands on
its nearest step and keeps sounding as it was until a step is picked; a step picked sets a whole wave; Shift is picked
as the wave it moves to, and a new Wave keeps that target (or drops the shift once it is the wave itself); a knob's
0–1 maps to steps. Vary leaves both alone. Then Recorder.qml in Quickshell offscreen: a Launchkey's absolute knob and a
Komplete Kontrol's endless one step Wave and Shift, never between two waves.

    .github/ci/check.py --test plugins/studio/app/wavesteps_test.py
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


def strip(path):
    return "\n".join(line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith(".")) + "\n"


def run(expr):
    src = ("const Rows = (() => {\n" + strip(HERE / "synthrows.js")
           + "return { clamp, value, keep, mapped, vary, WAVES, DEFAULTS }\n})()\n" + strip(HERE / "wavesteps.js"))
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "run.js"
        f.write_text(src + "process.stdout.write(JSON.stringify(" + expr + "))\n", encoding="utf-8")
        p = subprocess.run([NODE, str(f)], capture_output=True, text=True)
        if p.returncode:
            raise AssertionError(p.stderr)
        return json.loads(p.stdout)


@unittest.skipUnless(NODE, "needs node")
class Steps(unittest.TestCase):
    def test_a_wave_stands_on_its_nearest_step(self):
        got = run("[0, 0.15, 0.3, 0.4, 0.67, 0.75, 0.85, 1].map(w => step({ wave: w }, 'wave'))")
        self.assertEqual(got, [0, 0, 1, 1, 2, 2, 3, 3])
        # A song without a wave is at the engine's default, Saw
        self.assertEqual(run("step({}, 'wave')"), 2)

    def test_an_old_songs_wave_is_left_as_it_is(self):
        # Reading the step changes nothing: Keys' 0.4 still sounds as a triangle–saw blend
        self.assertEqual(run("(() => { const s = { wave: 0.4 }; step(s, 'wave'); pos(s, 'wave'); return Rows.mapped(s).wave })()"), 0.4)

    def test_a_step_picked_is_a_whole_wave(self):
        self.assertEqual(run("[0, 1, 2, 3].map(i => set({ wave: 0.4 }, 'wave', i).wave)"), [0, 1 / 3, 2 / 3, 1])
        self.assertEqual(run("set({ wave: 0.4 }, 'wave', 9).wave"), 1)

    def test_shift_is_picked_as_the_wave_it_moves_to(self):
        out = run("""[1, 2, 3, 4].map(i => {
            const s = { wave: 0 }
            Object.assign(s, set(s, 'toneShift', i))
            const m = Rows.mapped(s)
            return [step(s, 'toneShift'), Math.round((m.wave + m.shift) * 3)]
        })""")
        # From Sine: → Sine is none; → Triangle, Saw, Square move the wave there
        self.assertEqual(out, [[0, 0], [2, 1], [3, 2], [4, 3]])
        # None, and a shift to the wave it has, are the preset's place: not kept
        self.assertIsNone(run("set({ wave: 2 / 3, toneShift: 0.9 }, 'toneShift', 0).toneShift"))
        self.assertIsNone(run("set({ wave: 2 / 3 }, 'toneShift', 3).toneShift"))

    def test_a_new_wave_keeps_the_shifts_target(self):
        out = run("""(() => {
            const s = { wave: 2 / 3 }
            Object.assign(s, set(s, 'toneShift', 4))          // Saw → Square
            Object.assign(s, set(s, 'wave', 0))               // now Sine → Square
            const m = Rows.mapped(s)
            const kept = [step(s, 'wave'), step(s, 'toneShift'), Math.round((m.wave + m.shift) * 3)]
            Object.assign(s, set(s, 'wave', 3))               // Square → Square: no shift left
            return kept.concat([s.toneShift, step(s, 'toneShift')])
        })()""")
        self.assertEqual(out, [0, 4, 3, None, 0])

    def test_a_knobs_place_maps_to_steps(self):
        self.assertEqual(run("[0, 0.1, 0.2, 0.5, 0.8, 1].map(v => fromPos('wave', v))"), [0, 0, 1, 2, 2, 3])
        self.assertEqual(run("[0, 0.1, 0.2, 0.5, 0.9, 1].map(v => fromPos('toneShift', v))"), [0, 0, 1, 2, 4, 4])
        self.assertEqual(run("[0, 1, 2, 3].map(i => fromPos('wave', pos(set({}, 'wave', i), 'wave')))"), [0, 1, 2, 3])
        self.assertEqual(run("[count('wave'), count('toneShift'), stepped('wave'), stepped('toneShift'), stepped('ampRise')]"),
                         [4, 5, True, True, False])

    def test_exact_says_whether_it_is_on_its_step(self):
        self.assertEqual(run("[exact({ wave: 0.4 }, 'wave'), exact({ wave: 1 / 3 }, 'wave'), exact({}, 'wave')]"),
                         [False, True, False])   # the default 0.67 is a hair off Saw's 2/3
        self.assertEqual(run("[exact({ wave: 0, toneShift: 0.56 }, 'toneShift'), exact({ wave: 0 }, 'toneShift')]"),
                         [False, True])

    def test_vary_leaves_wave_and_shift(self):
        self.assertEqual(run("Object.keys(Rows.vary({ wave: 0.4 }, 0.3)).filter(k => k === 'wave' || k === 'toneShift')"), [])


SHELL = r'''
import QtQuick
import Quickshell
import "knobwords.js" as KnobWords
ShellRoot {
    QtObject { id: eng; property bool playing: false; function send(o) {} }
    Song { id: song; engine: eng }
    // The Tone row: knob 1 Wave, knob 2 Shift
    Recorder { id: rec; song: song; engine: eng; synthRow: 3; pickup: false }
    property var out: ({})
    function cc(n, v) { rec.midi({ type: "cc", ch: 15, cc: 21 + n, value: v, knob: n }); rec.flushKnobs() }
    function turn(n, d) { rec.midi({ type: "turn", knob: n, delta: d }); rec.flushKnobs() }
    function s() { return song.track.synth }
    Timer {
        interval: 50; running: true
        onTriggered: {
            song.open({ tracks: [{ id: 12, kind: "synth", synth: { wave: 0.4 }, notes: [] }] }, "/nonexistent/x.studio")
            // An absolute knob: its place is a step, never a blend
            const waves = []
            for (const v of [0, 30, 50, 80, 127]) { cc(0, v); waves.push(s().wave) }
            out.absolute = waves
            // Shift to Sine from Square, then Wave to Saw keeps it
            cc(1, 40)
            out.shiftStep = rec.valueOf(song.track, "synth", "toneShift")
            cc(0, 85)
            out.afterWave = [s().wave, s().toneShift]
            // An endless knob: small turns add up to one step, a big one is one step
            cc(1, 0)
            const steps = []
            for (let i = 0; i < 10; i++) { turn(0, -0.01); steps.push(s().wave) }
            turn(0, 0.5); steps.push(s().wave)
            out.endless = steps
            // Pick-up on: a knob anywhere in the step Wave stands on has caught it (Triangle: 0.17–0.5 of the turn)
            rec.pickup = true
            song.setSynth(0, { wave: 0.4 })
            cc(0, 53); cc(0, 70)
            out.caughtInZone = s().wave
            // The display says the blend while the knob stands on its step
            song.setSynth(0, { wave: 0.4 })
            out.words = KnobWords.words({ kind: "synth", k: "wave" }, song.track, rec.valueOf(song.track, "synth", "wave"), 3).value
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Knobs(unittest.TestCase):
    def test_a_keyboards_knobs_step(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("Song.qml", "Recorder.qml", "knobwords.js", "wavesteps.js", "mix.js", "synthrows.js",
                      "fm_presets.js", "effects.js", "clips.js", "regions.js", "notefx.js", "pieces.js"):
                shutil.copy(HERE / f, d)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        for got, want in zip(out["absolute"], [0, 1 / 3, 1 / 3, 2 / 3, 1]):
            self.assertAlmostEqual(got, want, places=6)
        # Knob 2 at 40/127 is Shift's step 1 of 0–4 (→ Sine), from Square
        self.assertAlmostEqual(out["shiftStep"], 0.25, places=6)
        # Wave to Saw (85/127): still → Sine, so the shift is −2/3 (toneShift 1/6)
        self.assertAlmostEqual(out["afterWave"][0], 2 / 3, places=6)
        self.assertAlmostEqual(out["afterWave"][1], 1 / 6, places=6)
        # Caught at 53/127 inside Triangle's step, then 70/127 is Saw's
        self.assertAlmostEqual(out["caughtInZone"], 2 / 3, places=6)
        self.assertEqual(out["words"], "Triangle–Saw")
        # From Saw: five turns of −0.01 make none, the sixth a step to Triangle; then +0.5 is one step, to Saw
        want = [2 / 3] * 5 + [1 / 3] * 5 + [2 / 3]
        self.assertEqual(len(out["endless"]), len(want))
        for got, w in zip(out["endless"], want):
            self.assertAlmostEqual(got, w, places=6)


if __name__ == "__main__":
    unittest.main()
