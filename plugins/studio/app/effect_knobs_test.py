#!/usr/bin/env python3
"""A MIDI keyboard's knobs on the Effects page (#5321): with the page shown they turn the picked effect's knobs, left to
right as the page shows them (knobs past its last turn nothing), picking up as the sound's do (#5297); Shift + Track
◀ ▶ (prevEffect, nextEffect) pick the effect before or after there, and step the tracks on the Sound page. A turn
waiting for the throttle when another effect is picked goes to the effect it was turned on.

Song.qml and Recorder.qml run in Quickshell offscreen with a stub engine.

    .github/ci/check.py --test plugins/studio/app/effect_knobs_test.py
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
QS = shutil.which("qs")

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    QtObject { id: eng; property bool playing: false; function send(o) {} }
    Song { id: song; engine: eng }
    // As Studio.qml wires it to EffectsPanel's step(): two effects on the track
    Recorder { id: rec; song: song; engine: eng; onStepEffect: d => effect = Math.max(0, Math.min(1, effect + d)) }
    property var out: ({})
    // A Launchkey knob's message, and what the throttle would apply a moment later
    function turn(n, v) { rec.midi({ type: "cc", ch: 15, cc: 21 + n, value: v, knob: n }); rec.flushKnobs() }
    function fx(j, k) { return Math.round(song.project.tracks[0].effects[j].params[k] * 127) }
    // The synth's first knob on the Sound page: Loudness's Rise (#5364)
    function wave() { return Math.round(song.project.tracks[0].synth.ampRise * 127) }
    Timer {
        interval: 50; running: true
        onTriggered: {
            // Reverb at Room (Size 44, Mix 32 of 127), then Delay at Eighths (Time 38)
            song.open({ tracks: [{ id: 11, kind: "synth", synth: { wave: 0.5 }, notes: [], effects: [
                                     { type: "reverb", on: true, params: { size: 0.35, decay: 0.35, tone: 0.55, mix: 0.25 } },
                                     { type: "delay", on: true, params: { time: 0.3, feedback: 0.35, tone: 0.6, spread: 0, mix: 0.3 } }] },
                                 { id: 12, kind: "drums", notes: [] }] }, "/nonexistent/x.studio")
            // The Sound page: the first knob turns the synth's row's first (Rise)
            turn(0, 64); turn(0, 20)
            out.soundWave = wave()
            out.soundSize = fx(0, "size")
            // The Effects page, Reverb picked: the first knob (at 20) is below Size (44), and turned further from it waits (a
            // marker where it is)
            rec.effectsShown = true; rec.effect = 0
            out.ghostsOnPage = Object.keys(rec.ghosts).length
            turn(0, 0)
            out.uncaught = fx(0, "size")
            out.ghost = Math.round(rec.ghosts.size * 127)
            turn(0, 44); turn(0, 100)
            out.size = fx(0, "size")
            out.ghostAfterCatch = rec.ghosts.size === undefined
            // The fourth knob is Mix; the sixth turns nothing (Reverb has four); Rise untouched meanwhile
            turn(3, 32); turn(3, 90)
            out.mix = fx(0, "mix")
            turn(5, 10); turn(5, 120)
            out.wave = wave()
            out.decay = fx(0, "decay")
            // Shift + Track ▶: Delay; the first knob (at 100) is far from Time (38) and waits
            rec.button("nextEffect")
            out.effect = rec.effect
            turn(0, 101)
            out.timeUncaught = fx(1, "time")
            turn(0, 39); turn(0, 50)
            out.time = fx(1, "time")
            out.sizeStill = fx(0, "size")
            // A turn waiting for the throttle when Reverb is picked again goes to Delay, where it was turned
            rec.knobThrottle.stop()
            rec.midi({ type: "cc", ch: 15, cc: 21, value: 52, knob: 0 })   // taken at once
            rec.midi({ type: "cc", ch: 15, cc: 21, value: 60, knob: 0 })   // waits
            rec.button("prevEffect")
            rec.midi({ type: "cc", ch: 15, cc: 21, value: 100, knob: 0 })  // Size is at 100: caught there
            rec.flushKnobs()
            out.timeAfterStep = fx(1, "time")
            out.sizeAfterStep = fx(0, "size")
            out.effectBack = rec.effect
            // An uncaught knob's marker goes with its effect: Reverb replaced by a chain in its place leaves none
            rec.knobIdle.stop(); song.endGesture()
            song.setEffectParam(0, 0, "mix", 0.1)       // the panel's mouse: the fourth knob (at 90) lets go
            turn(3, 127)
            out.ghostBefore = rec.ghosts.mix !== undefined
            song.setChain(0, "Dub echo")
            out.ghostAfterChain = Object.keys(rec.ghosts).length
            // Back on the Sound page: Shift + Track ▶ picks the next track, as Track ▶ does
            rec.effectsShown = false
            rec.button("nextEffect")
            out.pickedOnSound = song.picked
            // The drum track's Effects page has none: a knob turns nothing, and nothing breaks
            rec.effectsShown = true
            turn(0, 30)
            out.drumsEffects = song.project.tracks[1].effects === undefined
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class EffectKnobs(unittest.TestCase):
    def test_knobs_turn_the_picked_effect(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("Song.qml", "Recorder.qml", "knobwords.js", "wavesteps.js", "mix.js", "synthrows.js", "fm_presets.js", "effects.js", "clips.js", "regions.js", "notefx.js", "pieces.js"):
                shutil.copy(HERE / f, d)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertEqual(out["soundWave"], 20)
        self.assertEqual(out["soundSize"], 44)       # 0.35: the Sound page turns no effect
        self.assertEqual(out["ghostsOnPage"], 0)
        self.assertEqual(out["uncaught"], 44)
        self.assertEqual(out["ghost"], 0)
        self.assertEqual(out["size"], 100)
        self.assertTrue(out["ghostAfterCatch"])
        self.assertEqual(out["mix"], 90)
        self.assertEqual(out["wave"], 20)
        self.assertEqual(out["decay"], 44)
        self.assertEqual(out["effect"], 1)
        self.assertEqual(out["timeUncaught"], 38)
        self.assertEqual(out["time"], 50)
        self.assertEqual(out["sizeStill"], 100)
        self.assertEqual(out["timeAfterStep"], 60)
        self.assertEqual(out["sizeAfterStep"], 100)
        self.assertEqual(out["effectBack"], 0)
        self.assertTrue(out["ghostBefore"])
        self.assertEqual(out["ghostAfterChain"], 0)
        self.assertEqual(out["pickedOnSound"], 1)
        self.assertTrue(out["drumsEffects"])


if __name__ == "__main__":
    unittest.main()
