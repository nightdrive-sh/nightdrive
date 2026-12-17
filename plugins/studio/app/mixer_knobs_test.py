#!/usr/bin/env python3
"""A MIDI keyboard's knobs on the Mixer page (#5322): knob n turns track n's volume, whichever track is picked, picking
up as the other knobs do (#5297, its marker the track's: "mix:<id>"); a knob past the last track turns nothing; turns
in one burst are one undo step; off the page the knobs turn the picked sound's again; two turned at once wait together
for the throttle.

Song.qml and Recorder.qml run in Quickshell offscreen with a stub engine.

    .github/ci/check.py --test plugins/studio/app/mixer_knobs_test.py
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
    Recorder { id: rec; song: song; engine: eng }
    property var out: ({})
    // A Launchkey knob's message, and what the throttle would apply a moment later
    function turn(n, v) { rec.midi({ type: "cc", ch: 15, cc: 21 + n, value: v, knob: n }); rec.flushKnobs() }
    // A volume as a knob's position (0–127 over 0–1.2)
    function vol(i) { return Math.round(song.project.tracks[i].volume / 1.2 * 127) }
    Timer {
        interval: 50; running: true
        onTriggered: {
            // Volumes 0.6 and 0.9: knob positions 63.5 and 95.25
            song.open({ tracks: [{ id: 21, kind: "synth", synth: { wave: 0.5 }, volume: 0.6, notes: [] },
                                 { id: 22, kind: "drums", volume: 0.9, notes: [] }] }, "/nonexistent/x.studio")
            rec.mixerShown = true
            // The second knob turns the second track, though the first is picked
            turn(1, 95); turn(1, 120)
            out.vol1 = vol(1)
            out.picked = song.picked
            // The first knob, far from 63.5, waits with a marker on its track's column
            turn(0, 10)
            out.vol0Uncaught = vol(0)
            out.ghost = rec.ghosts["mix:21"] !== undefined ? Math.round(rec.ghosts["mix:21"] * 127) : -1
            turn(0, 63); turn(0, 30)
            out.vol0 = vol(0)
            out.ghostAfterCatch = rec.ghosts["mix:21"] === undefined
            // The third knob: no third track
            turn(2, 0); turn(2, 127)
            out.tracks = song.project.tracks.length
            // Rise untouched by all that: still where the macros put it, not set
            out.wave = song.project.tracks[0].synth.ampRise === undefined
            // The knobs turned without a pause are one undo step, as on the other pages: undone, both are back
            rec.knobIdle.stop(); song.endGesture()
            song.undo()
            out.vol0Undone = vol(0)
            out.vol1AfterUndo = vol(1)
            // Off the page the first knob turns Rise again
            rec.mixerShown = false
            turn(0, 64); turn(0, 20)
            out.waveAfter = Math.round(song.project.tracks[0].synth.ampRise * 127)
            out.vol0After = vol(0)
            // Two knobs turned at once, their messages in turn: they wait together for the throttle (#5295) rather
            // than each flushing the other's, so the song changes once at the first message and once at the flush
            rec.mixerShown = true
            turn(0, 64); turn(1, 95); turn(1, 120)
            let changes = 0
            const count = () => changes++
            song.projectChanged.connect(count)
            for (let s = 0; s < 10; s++) {
                rec.midi({ type: "cc", ch: 15, cc: 21, value: 64 + s, knob: 0 })
                rec.midi({ type: "cc", ch: 15, cc: 22, value: 120 - s, knob: 1 })
            }
            out.changesWhileTurning = changes
            rec.flushKnobs()
            song.projectChanged.disconnect(count)
            out.bothAfterFlush = [vol(0), vol(1)]
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class MixerKnobs(unittest.TestCase):
    def test_knob_n_turns_track_n_volume(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("Song.qml", "Recorder.qml", "synthrows.js", "fm_presets.js", "effects.js", "clips.js", "regions.js"):
                shutil.copy(HERE / f, d)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertEqual(out["vol1"], 120)
        self.assertEqual(out["picked"], 0)
        self.assertEqual(out["vol0Uncaught"], 64)    # 63.5 rounds up
        self.assertEqual(out["ghost"], 10)
        self.assertEqual(out["vol0"], 30)
        self.assertTrue(out["ghostAfterCatch"])
        self.assertEqual(out["tracks"], 2)
        self.assertTrue(out["wave"])
        self.assertEqual(out["vol0Undone"], 64)
        self.assertEqual(out["vol1AfterUndo"], 95)
        self.assertEqual(out["waveAfter"], 20)
        self.assertEqual(out["vol0After"], 64)
        self.assertLessEqual(out["changesWhileTurning"], 1)
        self.assertEqual(out["bothAfterFlush"], [73, 111])


if __name__ == "__main__":
    unittest.main()
