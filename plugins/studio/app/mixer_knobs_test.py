#!/usr/bin/env python3
"""A MIDI keyboard's knobs on the Mixer page (#5322): knob n turns track n's volume, whichever track is picked, picking
up as the other knobs do (#5297, its marker the track's column's: "mix:volume:<id>"); a knob past the last track turns nothing; turns
in one burst are one undo step; off the page the knobs turn the picked sound's again; two turned at once wait together
for the throttle. With a Launchkey's Capture MIDI held (#5368) knobs 1–2 turn the picked track's Volume and Pan on any
page, picking up the same way (marker "mix:<control>:<id>"), and say what they set; knobs 3–4, its Reverb and Delay sends
until #5382 took them away, turn nothing.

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
    Recorder { id: rec; song: song; engine: eng; onMixTurned: (t, k, raw, caught) => turned.push([t.id, k, Math.round(raw * 100), caught]) }
    property var turned: []
    property var out: ({})
    // A Launchkey knob's message, and what the throttle would apply a moment later
    function turn(n, v) { rec.midi({ type: "cc", ch: 15, cc: 21 + n, value: v, knob: n }); rec.flushKnobs() }
    // The same with Capture MIDI held: the engine's "mix" event
    function mix(n, v) { rec.midi({ type: "mix", ch: 15, cc: 21 + n, value: v, knob: n }); rec.flushKnobs() }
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
            out.ghost = rec.ghosts["mix:volume:21"] !== undefined ? Math.round(rec.ghosts["mix:volume:21"] * 127) : -1
            turn(0, 63); turn(0, 30)
            out.vol0 = vol(0)
            out.ghostAfterCatch = rec.ghosts["mix:volume:21"] === undefined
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

            // Capture MIDI + knobs 1–2 off the Mixer, the second track picked: its Pan (centred, 63.5) caught at 64 and
            // turned full right; Volume far off waits with a marker; knobs 3 and 5 turn nothing (#5382: no sends)
            rec.mixerShown = false
            song.pick(1)
            mix(1, 64)
            out.panCentre = song.project.tracks[1].pan
            mix(1, 127)
            out.pan = song.project.tracks[1].pan
            out.pan0 = song.project.tracks[0].pan === undefined
            mix(0, 0)
            out.volGhost = rec.ghosts["mix:volume:22"] !== undefined
            mix(2, 19); mix(2, 127)
            out.noSends = song.project.tracks[1].reverb === undefined && song.project.tracks[1].delay === undefined
                          && Object.keys(rec.ghosts).every(k => k.indexOf("reverb") < 0)
            mix(4, 0); mix(4, 127)
            out.turned = turned.slice()
            // On the Mixer too it is the picked track's, not knob n's track
            rec.mixerShown = true
            mix(0, 111); mix(0, 0)
            out.mixVol = [vol(0), vol(1)]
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
            for f in ("Song.qml", "Recorder.qml", "mix.js", "synthrows.js", "fm_presets.js", "effects.js", "clips.js", "regions.js", "notefx.js"):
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
        # Capture MIDI held (#5368)
        self.assertEqual(out["panCentre"], 0)
        self.assertEqual(out["pan"], 1)
        self.assertTrue(out["pan0"])
        self.assertTrue(out["volGhost"])
        self.assertTrue(out["noSends"])
        self.assertEqual(out["turned"][0], [22, "pan", 0, True], "64 is the centre, not R1")
        self.assertEqual(out["turned"][1], [22, "pan", 100, True])
        self.assertEqual(out["turned"][2][:2], [22, "volume"])
        self.assertFalse(out["turned"][2][3], "volume far off waits")
        self.assertEqual(len(out["turned"]), 3, "knobs 3 and 5 say nothing")
        self.assertEqual(out["mixVol"], [73, 0])


if __name__ == "__main__":
    unittest.main()
