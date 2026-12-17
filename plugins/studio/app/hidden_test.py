#!/usr/bin/env python3
"""A track hidden from the faint background (h, #5348): its notes no longer show behind the other tracks' in the roll
(Song.background, which Studio.qml gives the roll and an audio lane), it shows again when toggled back, the change is
one undo step and goes into the song saved, and its row in the track list has a crossed-out eye whose click shows it
again. A hidden track is still drawn as ever when picked.

Song.qml, PianoRoll.qml and TrackList.qml run in Quickshell offscreen with a stub engine.

    .github/ci/check.py --test plugins/studio/app/hidden_test.py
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

# Three synths and a drum track; the roll on track 0 binds its ghosts as Studio.qml does. The engine stub keeps the
# song each save sends.
SHELL = r'''
import QtQuick
import Quickshell
import qs
import qs.kit
ShellRoot {
    QtObject {
        id: eng
        property bool playing: false
        property var saved: null
        function send(o) { if (o.cmd === "save") saved = JSON.parse(JSON.stringify(o.project)) }
    }
    Song { id: song; engine: eng }
    AppLook { id: look }
    PianoRoll {
        id: roll
        width: 1200; height: 600
        c: look
        track: song.track
        ghosts: song.track && song.track.kind !== "drums"
                ? song.background("drums").map(t => ({ notes: t.notes, color: "red", id: t.id })) : []
        beats: song.beats
    }
    TrackList {
        id: list
        width: 210; height: 600
        c: look
        tracks: song.project ? song.project.tracks : []
        picked: song.picked
        onUnhide: i => song.toggleHidden(i)
    }
    property var out: ({})
    function ghostIds() { return roll.ghosts.map(g => g.id) }
    function find(item, name) {
        if (item.objectName === name) return item
        for (const ch of item.children) { const f = find(ch, name); if (f) return f }
        return null
    }
    function eyes() {
        const r = []
        for (let i = 0; i < song.project.tracks.length; i++) {
            const e = find(list, "hiddenEye" + i)
            r.push(e !== null && e.visible)
        }
        return r
    }
    Timer {
        interval: 50; running: true
        onTriggered: {
            const n = (t, k) => ({ t: t, len: 1, key: k, vel: 100 })
            song.open({ bars: 2, beatsPerBar: 4, tracks: [
                { id: 1, kind: "synth", notes: [n(0, 60)] },
                { id: 2, kind: "synth", notes: [n(0, 40)] },
                { id: 3, kind: "synth", notes: [n(1, 67)] },
                { id: 4, kind: "drums", notes: [n(0, 36)] }] }, "/nonexistent/x.studio")
            out.before = ghostIds()
            out.eyesBefore = eyes()
            song.toggleHidden(1)
            out.hidden = ghostIds()
            out.eyesHidden = eyes()
            song.saveTimer.stop(); song.save()
            out.saved = eng.saved.tracks.map(t => !!t.hidden)
            // Picked, the hidden track's own notes are drawn as ever, and the others behind it
            song.pick(1)
            out.pickedNotes = roll.track.notes.length
            out.pickedGhosts = ghostIds()
            song.pick(0)
            song.undo()
            out.undone = ghostIds()
            song.redo()
            out.redone = ghostIds()
            // The eye's click shows it again
            const eye = find(list, "hiddenEye1")
            find(eye, "hiddenEyeMouse").clicked(null)
            out.afterEye = ghostIds()
            out.eyesAfter = eyes()
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class HiddenTrack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            # The app's files (its kit and Theme through their links) beside this shell instead of its own
            for f in HERE.iterdir():
                if f.name != "shell.qml" and not f.name.endswith(".py"):
                    os.symlink(f, Path(d) / f.name)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            assert m, p.stdout + p.stderr
            cls.out = json.loads(m.group(1))

    def test_hidden_notes_leave_the_background(self):
        # The drums are never behind a melodic track; the other two synths are, until one is hidden
        self.assertEqual(self.out["before"], [2, 3])
        self.assertEqual(self.out["hidden"], [3])

    def test_picked_hidden_track_draws_as_ever(self):
        self.assertEqual(self.out["pickedNotes"], 1)
        self.assertEqual(self.out["pickedGhosts"], [1, 3])

    def test_saved_and_undoable(self):
        self.assertEqual(self.out["saved"], [False, True, False, False])
        self.assertEqual(self.out["undone"], [2, 3])
        self.assertEqual(self.out["redone"], [3])

    def test_eye_on_its_row_shows_it_again(self):
        self.assertEqual(self.out["eyesBefore"], [False] * 4)
        self.assertEqual(self.out["eyesHidden"], [False, True, False, False])
        self.assertEqual(self.out["afterEye"], [2, 3])
        self.assertEqual(self.out["eyesAfter"], [False] * 4)


if __name__ == "__main__":
    unittest.main()
