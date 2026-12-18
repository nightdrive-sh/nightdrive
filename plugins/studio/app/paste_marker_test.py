#!/usr/bin/env python3
"""⌘V and ⌘⌥V move the marker to the end of the pasted copy, on to the next bar's start (#5421), so ⌘V ⌘V ⌘V lays a
phrase's copies one after another: a four-bar phrase from bar 5 lands at bars 5, 9 and 13 and the marker at 17, in
sight. A phrase ending mid-bar goes on at the next bar; at the song's end the marker stays there. Undo takes the paste
back, not the marker.

Studio.qml runs whole in Quickshell offscreen, in a window, with a stub engine and a throwaway home; the keys are
QtTest's, pressed on the window as a user's would be.

    .github/ci/check.py --test plugins/studio/app/paste_marker_test.py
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

# A song of 20 bars of 4 beats; on the track a four-bar phrase (its last note ends at beat 16) and a short one at bar 19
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
            const phrase = [{ t: 0, len: 1, key: 60, vel: 100 }, { t: 6, len: 2, key: 64, vel: 100 },
                            { t: 15, len: 1, key: 67, vel: 100 }]
            song.open({ version: 1, name: "t", tempo: 110, bars: 20, beatsPerBar: 4, loopStart: 0, loopEnd: 0,
                        tracks: [{ id: 1, kind: "synth", name: "A",
                                   notes: phrase.concat([{ t: 72, len: 1.5, key: 72, vel: 100 }]) }] },
                      Quickshell.env("HOME") + "/songs/t.studio")
            studio.forceActiveFocus()
            out.focus = studio.activeFocus
            for (let i = 0; i < 12; i++) roll.zoomBy(1)
            // The phrase copied, ⌘V three times from bar 5 (beat 16)
            roll.sel = [0, 1, 2]
            key(Qt.Key_C, Qt.ControlModifier)
            studio.marker = 16
            out.markers = [key(Qt.Key_V, Qt.ControlModifier), key(Qt.Key_V, Qt.ControlModifier),
                           key(Qt.Key_V, Qt.ControlModifier)]
            const t = () => song.project.tracks[0]
            out.regions = (t().regions || []).map(g => g.start)
            out.notes = t().notes.length
            const z = roll.zoomState(), px = studio.marker * z.ppb
            out.inSight = px >= z.viewX && px <= z.viewX + z.view
            // Undo: the last copy gone, the marker left where it is
            song.undo()
            out.undoRegions = (t().regions || []).map(g => g.start)
            out.undoMarker = studio.marker
            // ⌘⌥V of the short phrase (1.5 beats) at beat 33: on at bar 10's start (beat 36)
            roll.sel = [t().notes.findIndex(n => n.key === 72)]
            key(Qt.Key_C, Qt.ControlModifier)
            studio.marker = 33
            out.plain = key(Qt.Key_V, Qt.ControlModifier | Qt.AltModifier)
            // Near the song's end (80): cut at the end, the marker at the end, not past it
            studio.marker = 79
            out.atEnd = key(Qt.Key_V, Qt.ControlModifier | Qt.AltModifier)
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class PasteMarker(unittest.TestCase):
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

    def test_copies_one_after_another(self):
        o = self.out
        self.assertTrue(o["focus"])
        self.assertEqual(o["markers"], [32, 48, 64])
        self.assertEqual(sorted(o["regions"]), [0, 16, 32, 48])
        self.assertEqual(o["notes"], 4 * 3 + 1)

    def test_marker_in_sight(self):
        self.assertTrue(self.out["inSight"])

    def test_undo_takes_the_paste_not_the_marker(self):
        self.assertEqual(sorted(self.out["undoRegions"]), [0, 16, 32])
        self.assertEqual(self.out["undoMarker"], 64)

    def test_mid_bar_end_goes_to_the_next_bar(self):
        self.assertEqual(self.out["plain"], 36)

    def test_stays_at_the_song_end(self):
        self.assertEqual(self.out["atEnd"], 80)


if __name__ == "__main__":
    unittest.main()
