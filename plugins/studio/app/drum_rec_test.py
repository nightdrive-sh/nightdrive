#!/usr/bin/env python3
"""Recording drums from a Launchkey's pads (#5379). The pads' events, as the engine sends them for the device's own
messages (serve_test.rs a_launchkeys_play_knob_and_pad: the Session pad 99 is GM's 43 on the drum track), go through
Recorder.qml's record path while a synth track is picked: each lands on the drum track at its time, on the key of the
row whose sound it plays (43, a low tom, on Low tom's 45; the engine's drumKeys, drums.rs row_key), and a key no kit
plays isn't recorded. A note held is in Recorder.live from the moment it goes down, and LiveNotes draws it growing
with the playhead; the take stays one undo step. A song saved with notes on 43 shows them in Low tom once opened.

Song.qml, Recorder.qml and LiveNotes.qml run in Quickshell offscreen with a stub engine.

    .github/ci/check.py --test plugins/studio/app/drum_rec_test.py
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

# The engine's drumKeys (serve.rs, from drums.rs row_key, whose own test checks every key): each key a kit plays → its row
DRUM_KEYS = {35: 36, 36: 36, 37: 37, 38: 38, 39: 39, 40: 38, 41: 45, 42: 42, 43: 45, 44: 42, 45: 45, 46: 46, 47: 47,
             48: 47, 49: 49, 50: 50, 51: 51, 52: 49, 53: 51, 55: 49, 56: 56, 57: 49, 59: 51}

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    QtObject { id: eng; property bool playing: true; property real beat: 0; property var kits: []; function send(o) {}
               property var drumKeys: (DRUM_KEYS) }
    Song { id: song; engine: eng }
    Recorder { id: rec; song: song; engine: eng }
    QtObject { id: look; property color primary: "#8080ff"; property color accent: "#ff80ff"; property color text: "white"; property color title: "white" }
    RollCanvas { id: canvas; c: look; rows: [{ key: 45 }, { key: 38 }, { key: 36 }]; rowH: 16; ppb: 40 }
    LiveNotes { id: live; canvas: canvas; notes: rec.live; grid: 0.25; end: 4; beat: eng.beat }
    property var out: ({})
    // A pad's event as the engine sends it: the drum track (1), channel 10, at the playhead
    function pad(type, key, vel) {
        const m = { ev: "midi", type: type, ch: 9, key: key, track: 1, beat: eng.beat }
        if (type === "on") m.vel = vel
        rec.midi(m)
    }
    function drums() { return song.project.tracks[0].notes.map(n => [n.t, n.key, n.vel]).sort((a, b) => a[0] - b[0] || a[1] - b[1]) }
    Timer {
        interval: 50; running: true
        onTriggered: {
            song.open({ bars: 1, beatsPerBar: 4, loopStart: 0, loopEnd: 4,
                        tracks: [{ id: 1, kind: "drums", kit: "808", notes: [] },
                                 { id: 2, kind: "synth", synth: {}, notes: [] }] }, "/nonexistent/x.studio")
            song.pick(1)
            rec.start(-1)
            // The low tom's pad held from beat 1: seen at once, growing with the playhead
            eng.beat = 1.02
            pad("on", 43, 127)
            out.liveDown = rec.live
            out.widthDown = live.children[0] ? live.children.filter(c => c.visible).map(c => c.width) : []
            eng.beat = 1.5
            out.widthHeld = live.children.filter(c => c.visible && c.width > 0).map(c => [c.x, c.y, c.width])
            out.notesHeld = drums()
            eng.beat = 1.52
            pad("off", 43, 0)
            out.liveUp = rec.live
            // The kick and a soft snare's second key (40), and a key no kit plays (60)
            eng.beat = 2; pad("on", 36, 100); eng.beat = 2.1; pad("off", 36, 0)
            eng.beat = 2.25; pad("on", 40, 49); pad("on", 60, 90); eng.beat = 2.4; pad("off", 40, 0); pad("off", 60, 0)
            out.recorded = drums()
            out.synth = song.project.tracks[1].notes.length
            rec.stop()
            song.undo()
            out.undone = drums()

            // A song saved with a recorded low tom on 43 (Song 3's) opens with it in Low tom; one already on 45 at the
            // same time stays one note
            song.open({ bars: 1, beatsPerBar: 4, loopStart: 0, loopEnd: 4,
                        tracks: [{ id: 1, kind: "drums", kit: "808",
                                   notes: [{ t: 1, len: 0.5, key: 43, vel: 127 }, { t: 2, len: 0.25, key: 43, vel: 49 },
                                           { t: 2, len: 0.25, key: 45, vel: 100 }, { t: 0, len: 0.25, key: 42, vel: 100 }] },
                                 { id: 2, kind: "synth", synth: {}, notes: [{ t: 0, len: 1, key: 43, vel: 100 }] }] }, "/nonexistent/y.studio")
            out.opened = drums()
            out.openedSynth = song.project.tracks[1].notes.map(n => n.key)
            // A moved note before the one already on its row at that time: the one there is kept as it is
            song.open({ bars: 1, beatsPerBar: 4, loopStart: 0, loopEnd: 4,
                        tracks: [{ id: 1, kind: "drums", kit: "808",
                                   notes: [{ t: 1, len: 0.25, key: 43, vel: 49 }, { t: 1, len: 1, key: 45, vel: 120 }] }] }, "/nonexistent/z.studio")
            out.keptThere = song.project.tracks[0].notes.map(n => [n.t, n.key, n.vel, n.len])
            // A linked copy's phrase on 43: moved with its notes, so the copies stay linked
            song.open({ bars: 2, beatsPerBar: 4, loopStart: 0, loopEnd: 8,
                        tracks: [{ id: 1, kind: "drums", kit: "808",
                                   notes: [{ t: 0, len: 0.25, key: 43, vel: 100 }, { t: 4, len: 0.25, key: 43, vel: 100 }],
                                   patterns: [{ id: 1, len: 4, notes: [{ t: 0, len: 0.25, key: 43, vel: 100 }] }],
                                   regions: [{ id: 1, pattern: 1, start: 0 }, { id: 2, pattern: 1, start: 4 }] }] }, "/nonexistent/l.studio")
            const lt = song.project.tracks[0]
            out.linked = { regions: (lt.regions || []).length, pattern: lt.patterns ? lt.patterns[0].notes.map(n => n.key) : [],
                           notes: lt.notes.map(n => [n.t, n.key, n.r]) }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''.replace("(DRUM_KEYS)", json.dumps({str(k): v for k, v in DRUM_KEYS.items()}))


@unittest.skipUnless(QS, "needs quickshell (qs)")
class DrumRec(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name == "kit":
                    (Path(d) / f.name).symlink_to(f)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            assert m, p.stdout + p.stderr
            cls.out = json.loads(m.group(1))

    def test_pads_land_on_the_drum_track_in_their_rows(self):
        self.assertEqual(self.out["recorded"], [[1, 45, 127], [2, 36, 100], [2.25, 38, 49]])
        self.assertEqual(self.out["synth"], 0, "the picked synth track gets none of the pads' notes")

    def test_the_held_note_is_seen_growing(self):
        live = self.out["liveDown"]
        self.assertEqual(len(live), 1)
        self.assertEqual((live[0]["track"], live[0]["key"], live[0]["t"]), (1, 45, 1))
        self.assertEqual(self.out["notesHeld"], [], "written into the song only once let go")
        # Low tom's row (the first), from beat 1 to the playhead at 1.5: 40 px a beat
        self.assertEqual(self.out["widthHeld"], [[40, 1, 19]])
        self.assertEqual(self.out["liveUp"], [])

    def test_the_take_is_one_undo_step(self):
        self.assertEqual(self.out["undone"], [])

    def test_a_song_with_43_opens_with_it_in_low_tom(self):
        # At 2 the note already on Low tom stays, the 43 moving onto it is left out
        self.assertEqual(self.out["opened"], [[0, 42, 100], [1, 45, 127], [2, 45, 100]])
        self.assertEqual(self.out["openedSynth"], [43], "a synth's notes are its own")
        self.assertEqual(self.out["keptThere"], [[1, 45, 120, 1]])

    def test_linked_copies_stay_linked(self):
        self.assertEqual(self.out["linked"], {"regions": 2, "pattern": [45], "notes": [[0, 45, 1], [4, 45, 2]]})


if __name__ == "__main__":
    unittest.main()
