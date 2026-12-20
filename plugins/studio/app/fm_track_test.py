#!/usr/bin/env python3
"""The FM synth's track (#5289): Add a track › FM makes one with the FM synth's defaults (fm_presets.js), which the engine
gets; a MIDI keyboard's eight knobs turn its controls in the synth's places (Bell where Wave is, Tone where
Dark–Bright is, Glide last); a track without `fm` gets the defaults on its first turn; undo takes a turn back. The sound itself is
measured in the engine's own Rust tests (fm_test.rs: each preset sounds and doesn't clip, Tone brightens; alloc_test.rs:
FM voices play without allocating), run here when cargo is there.

Song.qml and Recorder.qml run in Quickshell offscreen with a stub engine that keeps what is sent.

    .github/ci/check.py --test plugins/studio/app/fm_track_test.py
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
    property var whole: null
    QtObject {
        id: eng
        function send(o) {
            if (o.cmd === "track") root.sent.push(o.track)
            if (o.cmd === "project") root.whole = o.project
        }
    }
    Song { id: song; engine: eng }
    Recorder { id: rec; song: song; engine: eng; pickup: false }   // the knobs as they map; pick-up: pickup_test.py
    property var out: ({})
    Timer {
        interval: 50; running: true
        onTriggered: {
            song.open({ tracks: [{ id: 1, kind: "synth", synth: { wave: 0.5 }, notes: [] }] }, "/nonexistent/x.studio")
            song.addTrack("fm")
            out.added = { name: song.track.name, kind: song.track.kind, fm: song.track.fm, picked: song.picked }
            out.engineHas = root.whole.tracks[1].fm
            for (let n = 0; n < 8; n++) {
                rec.knob(n, 127 * 0.25)
                rec.flushKnobs()                          // what the throttle applies a moment later (#5295)
                rec.knobIdle.stop(); song.endGesture()
            }
            out.turned = song.track.fm
            out.sentTurn = sent[sent.length - 1].fm
            song.undo()
            out.undone = song.track.fm
            // A track that is FM without its controls (a hand-edited song): the first turn fills in the rest
            song.open({ tracks: [{ id: 3, kind: "fm", notes: [] }] }, "/nonexistent/y.studio")
            rec.knob(5, 127)                              // the sixth: Tone (Soft–Metallic)
            rec.flushKnobs()
            out.filled = song.track.fm
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''

DEFAULTS = {"tone": 0.3, "shape": 0.12, "bell": 0, "length": 0.55, "bite": 0.55, "width": 0.35, "motion": 0.25,
            "glide": 0, "octave": 0, "mono": False}
KNOBS = ["bell", "length", "width", "motion", "bite", "tone", "shape", "glide"]


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Track(unittest.TestCase):
    def test_an_fm_track_and_its_knobs(self):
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
        self.assertEqual(out["added"], {"name": "FM", "kind": "fm", "fm": DEFAULTS, "picked": 1})
        self.assertEqual(out["engineHas"], DEFAULTS)
        turned = dict(DEFAULTS, **{k: 0.25 for k in KNOBS})
        self.assertEqual(out["turned"], turned)
        self.assertEqual(out["sentTurn"], turned)
        self.assertEqual(out["undone"], dict(turned, glide=0))
        self.assertEqual(out["filled"], dict(DEFAULTS, tone=1))


@unittest.skipUnless(CARGO, "needs cargo")
class Engine(unittest.TestCase):
    def test_the_fm_synth_sounds(self):
        p = subprocess.run([CARGO, "test", "--release", "--quiet", "--", "fm_test::", "alloc_test::"],
                           cwd=HERE.parent / "engine", capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
