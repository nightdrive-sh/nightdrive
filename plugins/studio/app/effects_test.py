#!/usr/bin/env python3
"""A track's effects (#5299): Song.qml's edits (an effect added at its first preset or a named one, a knob turned, one
switched off, moved, a preset picked, a chain in place of the effects, one removed) each change the track's `effects`,
send that track alone to the engine and undo in one step; a track left with none loses the key, so the song is as it
was before (Revert compares it). effects.js's presets are matched and the nearest found. The sound itself is measured
in the engine's Rust tests (fx_test.rs, alloc_test.rs), run here when cargo is there.

Song.qml runs in Quickshell offscreen with a stub engine that keeps what is sent.

    .github/ci/check.py --test plugins/studio/app/effects_test.py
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
import "effects.js" as Effects
ShellRoot {
    id: root
    property var sent: []
    QtObject { id: eng; function send(o) { if (o.cmd === "track" || o.cmd === "project") root.sent.push(o.cmd) } }
    Song { id: song; engine: eng }
    property var out: ({})
    function fx() { return song.track.effects === undefined ? null : JSON.parse(JSON.stringify(song.track.effects)) }
    Timer {
        interval: 50; running: true
        onTriggered: {
            song.open({ tracks: [{ id: 1, kind: "drums", kit: "808", notes: [] }] }, "/nonexistent/x.studio")
            out.before = song.track.effects === undefined
            root.sent = []
            out.first = song.addEffect(0, "drive")
            out.second = song.addEffect(0, "reverb", "Hall")
            out.afterAdd = fx()
            out.sentAdd = root.sent.slice()
            song.beginGesture()
            song.setEffectParam(0, 0, "drive", 0.4)
            song.setEffectParam(0, 0, "drive", 0.6)
            song.endGesture()
            out.turned = fx()[0].params.drive
            out.near = Effects.nearestPreset(fx()[0])
            out.exact = Effects.presetIndex(fx()[0])
            song.undo()
            out.undoneTurn = fx()[0].params.drive
            song.setEffectOn(0, 0, false)
            out.off = fx()[0].on
            out.moved = song.moveEffect(0, 0, 1)
            out.order = fx().map(e => e.type)
            out.edge = song.moveEffect(0, 1, 1)
            song.setEffectPreset(0, 1, "Fuzz")
            out.preset = fx()[1].params
            out.presetIndex = Effects.presetIndex(fx()[1])
            song.setChain(0, "Lo-fi drums")
            out.chain = fx().map(e => e.type + ":" + Effects.presetIndex(e))
            song.removeEffect(0, 0); song.removeEffect(0, 0); song.removeEffect(0, 0)
            out.none = song.track.effects === undefined
            out.differs = song.differsFromOpened()
            out.unknown = song.addEffect(0, "warp")
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Edits(unittest.TestCase):
    def test_edits_reach_the_track_and_undo(self):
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
        self.assertTrue(out["before"])
        self.assertEqual((out["first"], out["second"]), (0, 1))
        self.assertEqual(out["afterAdd"], [
            {"type": "drive", "on": True, "params": {"drive": 0.25, "tone": 0.65, "character": 0, "mix": 1}},
            {"type": "reverb", "on": True, "params": {"size": 0.8, "decay": 0.65, "tone": 0.5, "mix": 0.3}}])
        self.assertEqual(out["sentAdd"], ["track", "track"], "the track alone, as a knob's turn")
        self.assertEqual(out["turned"], 0.6)
        self.assertEqual((out["exact"], out["near"]), (-1, 0), "turned away from Warm, still nearest it")
        self.assertEqual(out["undoneTurn"], 0.25, "a turn is one undo step")
        self.assertFalse(out["off"])
        self.assertEqual(out["moved"], 1)
        self.assertEqual(out["order"], ["reverb", "drive"])
        self.assertEqual(out["edge"], 1, "the last stays last")
        self.assertEqual(out["preset"], {"drive": 0.85, "tone": 0.45, "character": 1, "mix": 1})
        self.assertEqual(out["presetIndex"], 3)
        self.assertEqual(out["chain"], ["bitcrusher:0", "eq:2", "compressor:3"])
        self.assertTrue(out["none"], "no effects: no key")
        self.assertFalse(out["differs"], "the song as opened again")
        self.assertEqual(out["unknown"], -1)


@unittest.skipUnless(CARGO, "needs cargo")
class Engine(unittest.TestCase):
    def test_the_effects_sound(self):
        p = subprocess.run([CARGO, "test", "--release", "--quiet", "--", "fx_test::", "alloc_test::"],
                           cwd=HERE.parent / "engine", capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
