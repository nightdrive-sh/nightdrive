#!/usr/bin/env python3
"""A Komplete Kontrol A's Shift + ◀M S▶ (#5426): the engine's `prevPage` and `nextPage` step the bottom panel's pages
in the tabs' order, Sound, Effects, Mixer and then the tab open on its own (a note group's, the Master's), round at
the ends as the Launchkey's ▶ (`nextPage`) goes; the display's top line names the page a moment, then the track
again. The engine's side (Shift + ◀ ▶ to these buttons, ◀ ▶ alone still the track) is a49_test.rs.

Studio.qml runs whole in Quickshell offscreen, with a stub engine and a throwaway home.

    .github/ci/check.py --test plugins/studio/app/a49_pages_test.py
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
import qs
import qs.kit
ShellRoot {
    id: root
    QtObject {
        id: eng
        property bool ready: true
        property int engineProtocol: 12
        property bool playing: false
        property bool counting: false
        property real beat: 0
        property var midiPorts: ["keys"]
        property var drumRows: []
        property var programs: []
        property var kits: []
        property var inputs: []
        property var levels: ({})
        property int armed: -1
        property real inputPeak: 0
        property real peak: 0
        signal midi(var m)
        function send(o) {}
        function quit() {}
    }
    FloatingWindow {
        id: win
        implicitWidth: 1400; implicitHeight: 900
        Studio { id: studio; anchors.fill: parent; engine: eng; folder: Quickshell.env("HOME") + "/songs" }
    }
    property var out: ({})
    function press(b) { eng.midi({ type: "button", button: b }); return studio.panelPage }
    function walk(b, n) { const p = []; for (let i = 0; i < n; i++) p.push(press(b)); return p }
    Timer {
        interval: 300; running: true
        onTriggered: {
            studio.songModel.open({ version: 1, name: "t", tempo: 120, bars: 8, beatsPerBar: 4,
                        tracks: [{ id: 1, kind: "synth", name: "Bass", synth: {},
                                   notes: [{ t: 0, len: 1, key: 60, vel: 100, fx: 1 }],
                                   noteFx: [{ id: 1, key: "k1", effects: [{ type: "delay", on: true, params: {} }] }] }] },
                      Quickshell.env("HOME") + "/songs/t.studio")
            const o = root.out
            o.start = studio.panelPage
            o.trackLine = studio.knobs.display[0]
            o.next = walk("nextPage", 4)
            o.prev = walk("prevPage", 4)
            // The display names the page turned to, then goes back to the track after a moment
            press("prevPage")
            o.named = studio.knobs.display[0]
            studio.knobs.pageIdle.stop(); studio.knobs.pageIdle.triggered()
            o.after = studio.knobs.display[0]
            // A note group's tab, after the Mixer's: Shift + ◀ to the Mixer, Shift + ▶ from it round to Sound
            studio.openNoteFx(1)
            o.notesPrev = press("prevPage")
            studio.openNoteFx(1)
            o.notesNext = press("nextPage")
            o.notesName = studio.knobs.display[0]
            // Shift + ▶ from the Mixer to the Sound page: the notes' tab, closed, isn't on the way
            studio.showPage("mixer"); o.mixerNext = press("nextPage")
            // The Master's page, also after the Mixer's
            studio.showPage("master")
            o.masterPrev = press("prevPage")
            studio.showPage("master")
            o.masterNext = press("nextPage")
            // ◀ ▶ alone still pick the track (#5416)
            press("nextTrack"); o.picked = studio.songModel.picked
            console.warn("RESULT " + JSON.stringify(o))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class A49Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as home:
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

    def test_next_steps_the_tabs_in_order_and_round(self):
        self.assertEqual(self.out["start"], "sound")
        self.assertEqual(self.out["next"], ["effects", "mixer", "sound", "effects"])

    def test_prev_steps_back_and_round(self):
        self.assertEqual(self.out["prev"], ["sound", "mixer", "effects", "sound"])

    def test_the_display_names_the_page_a_moment(self):
        self.assertEqual(self.out["trackLine"], "1 Bass")
        self.assertEqual(self.out["named"], "Page: Mixer")
        self.assertEqual(self.out["after"], "1 Bass")

    def test_a_note_groups_tab_comes_after_the_mixer(self):
        self.assertEqual(self.out["notesPrev"], "mixer")
        self.assertEqual(self.out["notesNext"], "sound")
        self.assertEqual(self.out["notesName"], "Page: Sound")
        self.assertEqual(self.out["mixerNext"], "sound")

    def test_the_masters_tab_comes_after_the_mixer(self):
        self.assertEqual(self.out["masterPrev"], "mixer")
        self.assertEqual(self.out["masterNext"], "sound")

    def test_track_buttons_unchanged(self):
        self.assertEqual(self.out["picked"], 0, "one track: nothing after it")


if __name__ == "__main__":
    unittest.main()
