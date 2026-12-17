#!/usr/bin/env python3
"""The shared reverb and delay in the Mixer's Master column (#5339; they were in the song's settings): a turn of a
Master knob changes the song (reverb.size, delay.feedback, delay.time in its note values) and the engine gets the
song with the new value, one undo step a turn; a turn too small to reach the next delay time changes nothing, but
the turns add up; undoing them puts the old values back, for the engine too.

MixerPanel.qml and Song.qml run in Quickshell offscreen with a stub engine that keeps what it is sent, in a copy of
the app with its links followed (the kit, the theme).

    .github/ci/check.py --test plugins/studio/app/master_fx_test.py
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
import qs.kit
ShellRoot {
    // The engine as the window talks to it: the last project it was sent
    QtObject {
        id: eng
        property bool playing: false
        property var last: null
        function send(o) { if (o.cmd === "project") last = JSON.parse(JSON.stringify(o.project)) }
    }
    Song { id: song; engine: eng }
    FloatingWindow {
        implicitWidth: 1000; implicitHeight: 240
        AppLook { id: look }
        MixerPanel {
            id: mixer
            anchors.fill: parent
            c: look
            tracks: song.project ? song.project.tracks : []
            project: song.project
            onEdit: (i, changes) => song.setTrack(i, changes)
            onEditSong: changes => song.setSong(changes)
            onStarted: song.beginGesture()
            onFinished: song.endGesture()
        }
    }
    property var out: ({})
    function find(item, name) {
        if (item.objectName === name) return item
        for (let i = 0; i < item.children.length; i++) { const f = find(item.children[i], name); if (f) return f }
        return null
    }
    function knob(name) { return find(find(mixer, "mixer:master"), "knob:" + name) }
    Timer {
        interval: 200; running: true
        onTriggered: {
            song.open({ tracks: [{ id: 1, kind: "synth", synth: { wave: 0.5 }, volume: 0.8, notes: [] }],
                        reverb: { size: 0.2, tone: 0.5 }, delay: { time: 0.5, feedback: 0.3, tone: 0.5 } },
                      "/nonexistent/x.studio")
            out.found = ["Room", "Reverb tone", "Time", "Repeats", "Delay tone"].map(n => knob(n) !== null)
            const undo0 = song.undoStack.length
            // 80 px up: half the knob's turn
            knob("Room").turn(80, false)
            out.room = song.project.reverb.size
            out.roomEngine = eng.last ? eng.last.reverb.size : -1
            out.undoRoom = song.undoStack.length - undo0
            knob("Repeats").turn(-40, false)
            out.repeats = song.project.delay.feedback
            out.repeatsEngine = eng.last.delay.feedback
            // A step of Time is a quarter of the turn (40 px): 10 px alone stays on 1/8, three more pass to 1/8 dotted
            knob("Time").turn(10, false)
            out.timeSmall = song.project.delay.time
            for (let i = 0; i < 3; i++) knob("Time").turn(10, false)
            out.time = song.project.delay.time
            out.timeEngine = eng.last.delay.time
            out.undoAll = song.undoStack.length - undo0
            while (song.undoStack.length > undo0) song.undo()
            out.undone = [song.project.reverb.size, eng.last.reverb.size, song.project.delay.time]
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class MasterFx(unittest.TestCase):
    def test_master_knobs_reach_the_engine(self):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d) / "app"
            shutil.copytree(HERE, app, symlinks=False,
                            ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "wordmarks"))
            (app / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(app)], env=env, capture_output=True, text=True, timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertEqual(out["found"], [True] * 5)
        self.assertAlmostEqual(out["room"], 0.7, places=5)
        self.assertAlmostEqual(out["roomEngine"], 0.7, places=5, msg="the engine didn't get the new room")
        self.assertEqual(out["undoRoom"], 1)
        # 0.3 is 1/3 of the turn (× 0.9); 40 px down takes a quarter off
        self.assertAlmostEqual(out["repeats"], 0.9 * (1 / 3 - 0.25), places=5)
        self.assertAlmostEqual(out["repeatsEngine"], out["repeats"], places=5)
        self.assertEqual(out["timeSmall"], 0.5, "a small turn jumped a step")
        self.assertEqual(out["time"], 0.75, "small turns didn't add up to the next time")
        self.assertEqual(out["timeEngine"], 0.75)
        # A step a turn (Room, Repeats, Time's four), as every knob's
        self.assertEqual(out["undoAll"], 6)
        self.assertEqual(out["undone"], [0.2, 0.2, 0.5])


if __name__ == "__main__":
    unittest.main()
