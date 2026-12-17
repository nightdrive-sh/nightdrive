#!/usr/bin/env python3
"""← → with nothing selected move the marker (#5354): a grid step, with ⇧ a bar, never before the song's start nor past
its last step; the roll scrolls to keep it in sight, and while playing the engine is told to jump there. With notes
selected the arrows move the notes as before, and the marker stays; Ctrl ← → move it a bar either way.

Studio.qml runs whole in Quickshell offscreen, in a window, with a stub engine and a throwaway home; the keys are
QtTest's, pressed on the window as a user's would be.

    .github/ci/check.py --test plugins/studio/app/playhead_keys_test.py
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

# The stub engine keeps what Studio sends (the locates); a song of 4 bars of 4 beats, one note on beat 2
SHELL = r'''
import QtQuick
import QtTest
import Quickshell
import qs
import qs.kit
ShellRoot {
    QtObject {
        id: eng
        property bool ready: true
        property bool playing: false
        property real beat: 0
        property var midiPorts: []
        property var drumRows: []
        property var programs: []
        property var kits: []
        property var inputs: []
        property var levels: ({})
        property int armed: -1
        property real inputPeak: 0
        property real peak: 0
        property var sent: []
        function send(o) { if (o.cmd === "locate") sent.push(o.beat) }
        function quit() {}
    }
    FloatingWindow {
        id: win
        implicitWidth: 1400; implicitHeight: 900
        Studio {
            id: studio
            anchors.fill: parent
            engine: eng
            folder: Quickshell.env("HOME") + "/songs"
        }
        TestCase { id: tc; when: false; name: "keys" }
    }
    property var out: ({})
    function key(k, mods) { tc.keyClick(k, mods || Qt.NoModifier); return studio.marker }
    Timer {
        interval: 300; running: true
        onTriggered: {
            const song = studio.songModel, roll = studio.pianoRoll
            song.open({ version: 1, name: "t", tempo: 110, bars: 4, beatsPerBar: 4, loopStart: 0, loopEnd: 0,
                        tracks: [{ id: 1, kind: "synth", name: "A", notes: [{ t: 2, len: 1, key: 60, vel: 100 }] }] },
                      Quickshell.env("HOME") + "/songs/t.studio")
            studio.forceActiveFocus()
            out.focus = studio.activeFocus
            // Stopped: a grid step (1/16), back, and not before the start
            out.right = key(Qt.Key_Right)
            out.right2 = key(Qt.Key_Right)
            out.left = key(Qt.Key_Left)
            out.left2 = key(Qt.Key_Left)
            out.atStart = key(Qt.Key_Left)
            // ⇧: a bar, from between bars to the next bar line; at the end, the last bar's start (the song is 16 beats)
            studio.marker = 1.5
            out.bar = key(Qt.Key_Right, Qt.ShiftModifier)
            out.bar2 = key(Qt.Key_Right, Qt.ShiftModifier)
            key(Qt.Key_Right, Qt.ShiftModifier); key(Qt.Key_Right, Qt.ShiftModifier)
            out.lastBar = studio.marker
            out.barBack = key(Qt.Key_Left, Qt.ShiftModifier)
            out.lastStep = (studio.marker = 15.75, key(Qt.Key_Right))
            out.locatesStopped = eng.sent.length
            // The roll zoomed in: the marker taken past the view's right edge is brought into sight
            studio.marker = 0
            for (let i = 0; i < 12; i++) roll.zoomBy(1)
            const z = roll.zoomState()
            out.viewBefore = z.viewX
            for (let i = 0; i < 40; i++) key(Qt.Key_Right)
            const z2 = roll.zoomState(), px = studio.marker * z2.width / 16
            out.inSight = px >= z2.viewX && px <= z2.viewX + z2.view
            out.viewAfter = z2.viewX
            // Playing: from the engine's beat, and the engine told to jump there
            eng.playing = true; eng.beat = 5.3
            out.playing = key(Qt.Key_Right)
            out.located = eng.sent.slice()
            eng.playing = false
            // Notes selected: the arrows move them, the marker stays
            studio.marker = 4
            roll.selectAll()
            out.selected = roll.sel.length
            key(Qt.Key_Right)
            out.markerWithSel = studio.marker
            // Ctrl ← →: a bar, with notes selected too, the notes left where they were
            out.ctrl = [key(Qt.Key_Right, Qt.ControlModifier), key(Qt.Key_Right, Qt.ControlModifier),
                        key(Qt.Key_Left, Qt.ControlModifier)]
            out.noteAfter = song.project.tracks[0].notes.map(n => n.t)
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class PlayheadKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as home:
            # The app's files (its kit and Theme through their links) beside this shell instead of its own
            for f in HERE.iterdir():
                if f.name != "shell.qml" and not f.name.endswith(".py"):
                    os.symlink(f, Path(d) / f.name)
            (Path(d) / "shell.qml").write_text(SHELL, encoding="utf-8")
            (Path(home) / "songs").mkdir()
            env = {k: v for k, v in os.environ.items()
                   if k not in ("WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
            env.update(QT_QPA_PLATFORM="offscreen", HOME=home, XDG_CONFIG_HOME=home + "/.config",
                       XDG_STATE_HOME=home + "/.local/state", XDG_DATA_HOME=home + "/.local/share",
                       XDG_CACHE_HOME=home + "/.cache", XDG_RUNTIME_DIR=home)
            p = subprocess.run([QS, "-p", str(Path(d) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=60)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            assert m, p.stdout + p.stderr
            cls.out = json.loads(m.group(1))

    def test_grid_step_and_start(self):
        o = self.out
        self.assertTrue(o["focus"])
        self.assertEqual([o["right"], o["right2"], o["left"], o["left2"], o["atStart"]], [0.25, 0.5, 0.25, 0, 0])

    def test_bar_step_and_end(self):
        o = self.out
        self.assertEqual([o["bar"], o["bar2"], o["lastBar"], o["barBack"]], [4, 8, 12, 8])
        self.assertEqual(o["lastStep"], 15.75)
        self.assertEqual(o["locatesStopped"], 0)

    def test_roll_scrolls_along(self):
        self.assertGreater(self.out["viewAfter"], self.out["viewBefore"])
        self.assertTrue(self.out["inSight"])

    def test_playing_jumps(self):
        self.assertEqual(self.out["playing"], 5.5)
        self.assertEqual(self.out["located"], [5.5])

    def test_selected_notes_move_instead(self):
        self.assertEqual(self.out["selected"], 1)
        self.assertEqual(self.out["markerWithSel"], 4)
        self.assertEqual(self.out["noteAfter"], [2.25])

    def test_ctrl_moves_a_bar_even_with_notes_selected(self):
        self.assertEqual(self.out["ctrl"], [8, 12, 8])


if __name__ == "__main__":
    unittest.main()
