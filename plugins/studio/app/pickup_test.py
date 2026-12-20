#!/usr/bin/env python3
"""A MIDI keyboard's knobs pick up (#5297): an absolute knob whose position isn't the sound's value turns nothing until
it reaches that value (near it, or passing it between two messages), then follows; until then Recorder's `ghosts` say
where it is, for the faint marker on screen. A knob caught on one track is uncaught on another, and again on its own
once the value changes some other way (the panel, undo).

Song.qml and Recorder.qml run in Quickshell offscreen with a stub engine.

    .github/ci/check.py --test plugins/studio/app/pickup_test.py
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
    // On the synth the Pitch row (#5364), whose first knob is Bend (Wave, Tone's first, picks steps since #5377)
    Recorder { id: rec; song: song; engine: eng; synthRow: 2 }
    property var out: ({})
    // A knob's message, and what the throttle would apply a moment later
    function turn(n, v) { rec.midi({ type: "cc", ch: 15, cc: 21 + n, value: v, knob: n }); rec.flushKnobs() }
    // Another keyboard's knob in the same place: an MPK's CC 70 on channel 1
    function mpk(n, v) { rec.midi({ type: "cc", ch: 0, cc: 70 + n, value: v, knob: n }); rec.flushKnobs() }
    function bright() { return Math.round((song.track.sound ? song.track.sound.bright : 1) * 127) }
    function bend() { return Math.round(song.track.synth.pitchBend * 127) }
    Timer {
        interval: 50; running: true
        onTriggered: {
            song.open({ tracks: [{ id: 11, kind: "sampled", program: 0, notes: [] },
                                 { id: 12, kind: "synth", synth: { pitchBend: 0.5 }, notes: [] },
                                 { id: 13, kind: "drums", notes: [] }] }, "/nonexistent/x.studio")
            // Brightness is Open (127); the knob is at the bottom: nothing moves, the marker shows where it is
            turn(0, 0); turn(0, 40); turn(0, 100)
            out.uncaught = bright()
            out.ghost = Math.round(rec.ghosts.bright * 127)
            // Near the value: caught, and it follows from there; the marker goes
            turn(0, 126)
            out.caught = bright()
            out.ghostAfterCatch = rec.ghosts.bright === undefined
            turn(0, 60)
            out.follows = bright()
            // The panel sets it elsewhere: the knob lets go until it reaches the new value again
            rec.knobIdle.stop(); song.endGesture()        // the turn's undo step ends, as it would a moment later
            song.setSound(0, { bright: 0.2 })
            turn(0, 70)
            out.afterPanel = bright()
            // Passing the value between two messages (a quick turn skips steps) catches it too
            turn(0, 10)
            out.passed = bright()
            // Undo puts the value back: uncaught again
            rec.knobIdle.stop(); song.endGesture()
            song.undo()
            turn(0, 12)
            out.afterUndo = bright()
            out.ghostAfterUndo = Math.round(rec.ghosts.bright * 127)
            // Another track picked: the marker goes; on the synth (Bend at 64) the same knob is far from it
            song.pick(1)
            out.ghostsOnPick = Object.keys(rec.ghosts).length
            turn(0, 12)
            out.synthUncaught = bend()
            turn(0, 63)
            out.synthCaught = bend()
            turn(0, 90)
            // Turned on a drum track, where it does nothing, it still moves: back on the synth it has left Bend
            song.pick(2); turn(0, 20)
            song.pick(1); turn(0, 21)
            out.afterDrums = bend()
            // ...and passing Bend's value (90) from where the drum track left it catches it
            turn(0, 95)
            out.backCaught = bend()
            // A knob untouched since it set the value is still caught when its track comes back
            song.pick(0); song.pick(1); turn(0, 30)
            out.stillCaught = bend()
            // Two keyboards: the Launchkey's first knob at 115, Bend set to 64 on screen, the MPK's first knob at 10, then
            // the Launchkey's at 116: neither passed Bend on its own, so the MPK's 10 to the Launchkey's 116 isn't a pass
            turn(0, 115)
            song.setSynth(1, { pitchBend: 64 / 127 })
            mpk(0, 10); turn(0, 116)
            out.twoKeyboards = bend()
            // A turn still waiting for the throttle when undo comes: the undone value isn't taken for the knob's own
            rec.knobIdle.stop(); song.endGesture()
            turn(0, 64); turn(0, 70)
            rec.knobIdle.stop(); song.endGesture()
            rec.knobThrottle.stop()
            rec.midi({ type: "cc", ch: 15, cc: 21, value: 100, knob: 0 })   // flushed at once
            rec.midi({ type: "cc", ch: 15, cc: 21, value: 105, knob: 0 })   // waits
            rec.knobIdle.stop(); song.endGesture()
            song.undo()                                    // Bend back at 70
            rec.midi({ type: "cc", ch: 15, cc: 21, value: 110, knob: 0 })
            rec.flushKnobs()
            rec.midi({ type: "cc", ch: 15, cc: 21, value: 112, knob: 0 })
            rec.flushKnobs()
            out.afterUndoPending = bend()
            // With pick-up off, a knob jumps as before
            rec.pickup = false
            song.pick(0); turn(0, 5)
            out.jump = bright()
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Pickup(unittest.TestCase):
    def test_knobs_pick_up(self):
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
        self.assertEqual(out["uncaught"], 127)
        self.assertEqual(out["ghost"], 100)
        self.assertEqual(out["caught"], 126)
        self.assertTrue(out["ghostAfterCatch"])
        self.assertEqual(out["follows"], 60)
        self.assertEqual(out["afterPanel"], 25)      # 0.2, untouched by the knob at 70
        self.assertEqual(out["passed"], 10)          # 70 → 10 passed 25
        self.assertEqual(out["afterUndo"], 25)
        self.assertEqual(out["ghostAfterUndo"], 12)
        self.assertEqual(out["ghostsOnPick"], 0)
        self.assertEqual(out["synthUncaught"], 64)
        self.assertEqual(out["synthCaught"], 63)
        self.assertEqual(out["afterDrums"], 90)
        self.assertEqual(out["backCaught"], 95)
        self.assertEqual(out["stillCaught"], 30)
        self.assertEqual(out["twoKeyboards"], 64)
        self.assertEqual(out["afterUndoPending"], 70)
        self.assertEqual(out["jump"], 5)


if __name__ == "__main__":
    unittest.main()
