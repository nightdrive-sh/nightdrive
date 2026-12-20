#!/usr/bin/env python3
"""Undo while recording (#5429): with Rec left on, each pass is an undo step of its own. A take was one gesture from Rec
to Stop, so one undo took back every pass since, even across a loop moved between them. A step closes when the loop,
the marker or the picked track changes, when the playhead comes round to the start again, and on undo; notes of the
same pass stay one step, and a take with no notes leaves none.

Song.qml and Recorder.qml run in Quickshell offscreen with a stub engine.

    .github/ci/check.py --test plugins/studio/app/rec_undo_test.py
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
    QtObject { id: eng; property bool playing: false; property real beat: 0; property var kits: []; function send(o) {} }
    Song { id: song; engine: eng }
    Recorder { id: rec; song: song; engine: eng }
    property var out: ({})
    // A key played on track 12 from beat b for half a beat, the playhead moving with it
    function play(b, key) {
        eng.beat = b
        rec.midi({ type: "on", ch: 0, key: key, vel: 100, beat: b, track: 12 })
        eng.beat = b + 0.5
        rec.midi({ type: "off", ch: 0, key: key, vel: 0, beat: b + 0.5, track: 12 })
    }
    function notes() { return song.project.tracks[0].notes.map(n => n.t) }
    function fresh() {
        song.open({ bars: 4, beatsPerBar: 4, loopStart: 0, loopEnd: 4,
                    tracks: [{ id: 12, kind: "synth", synth: {}, notes: [] },
                             { id: 13, kind: "synth", synth: {}, notes: [] }] }, "/nonexistent/x.studio")
        eng.playing = true; eng.beat = 0
        rec.start(-1)
    }
    Timer {
        interval: 50; running: true
        onTriggered: {
            // Nothing played: no step, so undo takes back the edit before the take
            fresh()
            rec.stop()
            song.setNotes(0, [{ t: 7, len: 1, key: 60, vel: 100 }])
            rec.start(-1)
            rec.stop()
            song.undo()
            out.emptyTake = notes()

            // Loop A's notes, the loop moved to B, B's notes: one undo takes B's, the next A's
            fresh()
            play(0, 60); play(1, 62)
            song.setSong({ loopStart: 4, loopEnd: 8 })
            eng.beat = 4
            play(4, 64); play(5, 65)
            out.loopAll = notes()
            song.undo()
            out.loopUndo1 = notes()
            song.undo()
            out.loopUndo2 = notes()
            rec.stop()

            // The loop comes round: the second pass is a step of its own
            fresh()
            play(0, 60); play(1, 62)
            eng.beat = 3.9; eng.beat = 0.1
            play(2, 64)
            song.undo()
            out.wrapUndo1 = notes()
            song.undo()
            out.wrapUndo2 = notes()
            rec.stop()

            // The marker put elsewhere, and another track picked, close the step too
            fresh()
            play(0, 60)
            rec.marker = 2
            play(2, 62)
            song.pick(1); song.pick(0)
            play(3, 64)
            song.undo()
            out.pickUndo = notes()
            song.undo()
            out.markerUndo = notes()
            rec.stop()

            // Undo while recording: what is played after it is a step of its own
            fresh()
            play(0, 60)
            song.undo()
            play(1, 62); play(2, 64)
            out.afterUndo = notes()
            song.undo()
            out.afterUndoUndo = notes()
            rec.stop()
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class RecUndo(unittest.TestCase):
    def test_passes_are_steps(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("Song.qml", "Recorder.qml", "knobwords.js", "wavesteps.js", "mix.js", "synthrows.js", "fm_presets.js", "effects.js", "clips.js",
                      "regions.js", "notefx.js", "pieces.js"):
                shutil.copy(HERE / f, d)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertEqual(out["emptyTake"], [])
        self.assertEqual(sorted(out["loopAll"]), [0, 1, 4, 5])
        self.assertEqual(sorted(out["loopUndo1"]), [0, 1])     # B's notes gone, A's in one step
        self.assertEqual(out["loopUndo2"], [])
        self.assertEqual(sorted(out["wrapUndo1"]), [0, 1])
        self.assertEqual(out["wrapUndo2"], [])
        self.assertEqual(sorted(out["pickUndo"]), [0, 2])
        self.assertEqual(out["markerUndo"], [0])
        self.assertEqual(sorted(out["afterUndo"]), [1, 2])
        self.assertEqual(out["afterUndoUndo"], [])


if __name__ == "__main__":
    unittest.main()
