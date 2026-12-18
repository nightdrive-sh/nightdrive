#!/usr/bin/env python3
"""Which track a MIDI keyboard plays (#5283): picking track A, then B, sends B as the keyboard's track, by click or by
↑ ↓ (both song.pick), and the engine routes a note on any channel of a keyboard without pads there. An edit that
leaves the target as it is (a knob's every step) sends it no more, but a restarted engine gets it (#5376).

Song.qml runs in Quickshell offscreen with a stub engine that keeps what is sent; a song is opened as the window opens
one (the project null first, which is what put the keyboard one pick behind). The engine's routing is its own Rust
test (cargo test), run here when cargo is there.

    .github/ci/check.py --test plugins/studio/app/midi_target_test.py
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
    QtObject { id: eng; function send(o) { if (o.cmd === "midiTarget") root.sent.push(o) } }
    Song { id: song; engine: eng }
    property var out: ({})
    function last() { const m = sent[sent.length - 1]; return m ? m.track : null }
    Timer {
        interval: 50; running: true
        onTriggered: {
            song.open({ tracks: [{ id: 11, kind: "drums", notes: [] }, { id: 12, kind: "synth", notes: [] },
                                 { id: 13, kind: "sampled", notes: [] }] }, "/nonexistent/x.studio")
            out.opened = last()
            song.pick(1); out.clicked = last()            // TrackList's click
            song.pick(song.picked + 1); out.down = last() // ↓
            song.pick(song.picked - 1); out.up = last()   // ↑
            out.drums = sent[sent.length - 1].drums
            // A knob's turn on the picked track changes the project at every step: the target is the same (#5376)
            const before = sent.length
            for (let k = 0; k < 5; k++) song.setSynth(1, { cutRest: 0.2 + k / 10 })
            out.edits = sent.length - before
            song.sendMidiTarget(true); out.forced = sent.length - before   // a restarted engine's
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Pick(unittest.TestCase):
    def test_the_keyboard_plays_the_track_just_picked(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("Song.qml", "fm_presets.js", "effects.js", "clips.js", "regions.js", "notefx.js", "pieces.js"):
                shutil.copy(HERE / f, d)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
            self.assertEqual(out, {"opened": 11, "clicked": 12, "down": 13, "up": 12, "drums": 11,
                                   "edits": 0, "forced": 1})


@unittest.skipUnless(CARGO, "needs cargo")
class Engine(unittest.TestCase):
    def test_routing(self):
        p = subprocess.run([CARGO, "test", "--release", "--quiet", "--", "midi::", "serve::"],
                           cwd=HERE.parent / "engine", capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
