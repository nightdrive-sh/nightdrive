#!/usr/bin/env python3
"""A sampled track's knobs (#5287): a turn (by the panel's setSound or a MIDI keyboard's knob, Recorder.qml) sets the
track's `sound` and sends that track to the engine; a track saved before the knobs gets them all at their defaults;
a keyboard's seventh and eighth knob turn nothing there, and a synth track's knobs are as before; undo takes a turn
back. The sound itself is measured in the engine's own Rust tests (sampled_test.rs), run here when cargo is there.

Song.qml and Recorder.qml run in Quickshell offscreen with a stub engine that keeps what is sent.

    .github/ci/check.py --test plugins/studio/app/sound_knobs_test.py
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
CARGO = shutil.which("cargo")

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    id: root
    property var sent: []
    QtObject { id: eng; function send(o) { if (o.cmd === "track") root.sent.push(o.track) } }
    Song { id: song; engine: eng }
    // The knobs as they map (pick-up: pickup_test.py); on the synth the Tone row (#5364), whose first knob is Wave
    Recorder { id: rec; song: song; engine: eng; pickup: false; synthRow: 3 }
    property var out: ({})
    Timer {
        interval: 50; running: true
        onTriggered: {
            // Saved before the knobs: no `sound` on the sampled track
            song.open({ tracks: [{ id: 12, kind: "synth", synth: { wave: 0.5 }, notes: [] },
                                 { id: 13, kind: "sampled", program: 82, notes: [] }] }, "/nonexistent/x.studio")
            song.pick(1)
            out.before = song.track.sound === undefined
            rec.knob(0, 127 * 0.25)                       // the first knob: Brightness
            out.afterKnob = song.track.sound
            out.sentKnob = sent.length ? sent[sent.length - 1].sound : null
            rec.knobIdle.stop(); song.endGesture()
            const n = sent.length
            rec.knob(6, 100); rec.knob(7, 100)            // nothing there
            out.sevenEight = sent.length - n
            song.setSound(1, { release: 0.5 })            // the panel's knob
            out.afterPanel = song.track.sound
            song.undo()
            out.undone = song.track.sound
            song.pick(0)
            rec.knob(0, 127)
            rec.flushKnobs()                              // what the throttle applies a moment later (#5295)
            out.synthWave = song.track.synth.wave
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''

DEFAULTS = {"bright": 1, "resonance": 0, "attack": 0, "release": 0, "drive": 0, "tune": 0.5}


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Knobs(unittest.TestCase):
    def test_turns_reach_the_track_and_the_engine(self):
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
        self.assertTrue(out["before"])
        self.assertEqual(out["afterKnob"], dict(DEFAULTS, bright=0.25))
        self.assertEqual(out["sentKnob"], out["afterKnob"])
        self.assertEqual(out["sevenEight"], 0)
        self.assertEqual(out["afterPanel"], dict(DEFAULTS, bright=0.25, release=0.5))
        self.assertEqual(out["undone"], dict(DEFAULTS, bright=0.25))
        self.assertEqual(out["synthWave"], 1)


@unittest.skipUnless(CARGO, "needs cargo")
class Engine(unittest.TestCase):
    def test_the_knobs_sound(self):
        p = subprocess.run([CARGO, "test", "--release", "--quiet", "--", "sampled_test::", "alloc_test::"],
                           cwd=HERE.parent / "engine", capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
