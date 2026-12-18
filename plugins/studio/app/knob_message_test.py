#!/usr/bin/env python3
"""A knob's step sends the track without its notes (#5324, Song.qml sendTrack): on a track of 128 notes each step of a
drag sent 5.8 kB; now, while the notes are the ones the engine was last given, the track goes without them (and
without its linked copies' lists), and the engine keeps the ones it has (engine/src/control.rs's test). Notes edited go
with the track again, and a song sent whole (opened, undone) makes the next step light once more. Song.qml runs in
Quickshell offscreen with a stub engine that keeps what is sent.

    .github/ci/check.py --test plugins/studio/app/knob_message_test.py
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

QS = shutil.which("qs")
HERE = Path(__file__).resolve().parent

NOTES = [{"t": i * 0.25, "len": 0.25, "key": 48 + i % 24, "vel": 100} for i in range(128)]
SAVED = {"version": 1, "name": "Knobs", "tempo": 120, "bars": 8, "beatsPerBar": 4, "tracks": [
    {"id": 1, "name": "Lead", "kind": "synth", "volume": 0.8, "pan": 0, "notes": NOTES,
     "effects": [{"type": "reverb", "on": True, "params": {"mix": 0.3}}]},
    {"id": 2, "name": "Bass", "kind": "synth", "volume": 0.8, "pan": 0, "notes": NOTES[:8]}]}

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    id: root
    property var sent: []
    QtObject { id: eng; function send(o) { root.sent.push(JSON.stringify(o)) } }
    Song { id: song; engine: eng }
    property var out: []
    // The last message: its command, whether its track had notes (and how many), and its size
    function last(what) {
        const s = sent[sent.length - 1], m = JSON.parse(s)
        const t = m.cmd === "track" ? m.track : null
        out.push({ what: what, cmd: m.cmd, notes: t ? (t.notes ? t.notes.length : -1) : null,
                   volume: t ? t.volume : null, bytes: s.length })
    }
    Timer {
        interval: 50; running: true
        onTriggered: {
            song.open(JSON.parse(Quickshell.env("SAVED")), "/nonexistent/x.studio")
            last("open")
            song.setTrack(0, { volume: 0.5 }); last("volume")
            song.setEffectParam(0, 0, "mix", 0.4); last("effect knob")
            song.setSynth(0, { cutoff: 0.3 }); last("synth knob")
            song.setTrack(1, { pan: 0.2 }); last("the other track")
            const w = song.track.notes.slice(1)
            song.setNotes(0, w); last("notes edited")
            song.setTrack(0, { volume: 0.6 }); last("volume after")
            song.undo(); last("undo")
            song.setTrack(0, { volume: 0.7 }); last("volume after undo")
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class KnobMessage(unittest.TestCase):
    def test_a_knobs_step_leaves_the_notes_out(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("Song.qml", "fm_presets.js", "effects.js", "clips.js", "regions.js", "notefx.js", "pieces.js"):
                shutil.copy(HERE / f, d)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", SAVED=json.dumps(SAVED))
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\[.*\])", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = {o["what"]: o for o in json.loads(m.group(1))}
        self.assertEqual(out["open"]["cmd"], "project")
        for what in ("volume", "effect knob", "synth knob", "the other track", "volume after", "volume after undo"):
            self.assertEqual((out[what]["cmd"], out[what]["notes"]), ("track", -1), what)
            self.assertLess(out[what]["bytes"], 1000, what)
        self.assertEqual(out["volume"]["volume"], 0.5)
        self.assertEqual((out["notes edited"]["cmd"], out["notes edited"]["notes"]), ("track", 127))
        self.assertGreater(out["notes edited"]["bytes"], 5000)
        self.assertEqual(out["undo"]["cmd"], "project")


if __name__ == "__main__":
    unittest.main()
