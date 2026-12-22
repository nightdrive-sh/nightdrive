#!/usr/bin/env python3
"""Recording's count-in (#5378), the window's side: Record from a stop asks the engine for the count (play with countIn,
one bar unless set), shows the bar's beats left, records no MIDI note played during the count but one the grid snaps
onto the start, and records from the start once the engine says the count is over. Esc during it stops with nothing
recorded; Off records at once as before; the setting is kept in Studio's settings; past the loop's end the count leads
to the loop's start. The engine's own side (the clicks, the take starting exactly on the bar) is its Rust tests,
count_in_test.rs and tests/take.rs.

Studio.qml runs whole in Quickshell offscreen, with a stub engine and a throwaway home.

    .github/ci/check.py --test plugins/studio/app/count_in_test.py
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
        property var plays: []
        signal midi(var m)
        function send(o) {
            if (o.cmd === "play") plays.push(o)
            if (o.cmd === "stop") { playing = false; counting = false }
        }
        function quit() {}
    }
    FloatingWindow {
        id: win
        implicitWidth: 1400; implicitHeight: 900
        Studio { id: studio; anchors.fill: parent; engine: eng; folder: Quickshell.env("HOME") + "/songs" }
    }
    function findNamed(item, name) {
        if (item.objectName === name) return item
        const kids = item.children || []
        for (let i = 0; i < kids.length; i++) {
            const k = findNamed(kids[i], name)
            if (k) return k
        }
        return null
    }
    property var out: ({})
    property var steps: []
    property int at: 0
    function key(type, k, beat) { eng.midi({ type: type, ch: 0, key: k, vel: 100, track: 1, beat: beat }) }
    function lastPlay() { const p = eng.plays[eng.plays.length - 1]; eng.plays = []; return p }
    function state() { return { counting: studio.counting, recording: studio.recording, left: studio.countLeft } }
    function esc() {
        const e = { key: Qt.Key_Escape, text: "", modifiers: 0, isAutoRepeat: false, accepted: false }
        findNamed(studio, "studioKeys").pressed(e)
        return e.accepted
    }
    Timer {
        id: tick; interval: 150; repeat: true
        onTriggered: {
            if (root.at < root.steps.length) { root.steps[root.at++](); return }
            console.warn("RESULT " + JSON.stringify(root.out))
            Qt.exit(0)
        }
    }
    Timer {
        interval: 300; running: true
        onTriggered: {
            studio.songModel.open({ version: 1, name: "t", tempo: 120, bars: 8, beatsPerBar: 4, loopStart: 0, loopEnd: 0,
                        tracks: [{ id: 1, kind: "synth", name: "A", synth: {}, notes: [] }] },
                      Quickshell.env("HOME") + "/songs/t.studio")
            const o = root.out
            root.steps = [
                // Never set: one bar, from the marker at bar 2
                () => { o.defaultBars = studio.countIn; studio.marker = 4; studio.record()
                        o.countPlay = root.lastPlay(); o.atStart = root.state() },
                () => { eng.playing = true; eng.counting = true; eng.beat = 1.2; o.mid = root.state()
                        root.key("on", 60, 3.5); root.key("off", 60, 3.8)      // in the count: left out
                        root.key("on", 62, 3.95) },                              // snaps onto beat 4: kept
                () => { eng.beat = 4.1; eng.counting = false; o.after = root.state()
                        root.key("off", 62, 4.5); root.key("on", 64, 5); root.key("off", 64, 5.5) },
                () => { studio.stop(); o.notes = studio.songModel.project.tracks[0].notes.map(n => [n.t, n.key]) },
                // Esc in the count: stopped, nothing recorded
                () => { studio.record(); eng.plays = []; eng.playing = true; eng.counting = true; eng.beat = 2
                        root.key("on", 67, 2.5); root.key("off", 67, 3); o.escTaken = root.esc(); o.afterEsc = root.state()
                        o.escStopped = !eng.playing; o.notesAfterEsc = studio.songModel.project.tracks[0].notes.length },
                // Off: plays and records at once
                () => { studio.setCountIn(0) },
                () => { studio.record(); o.offPlay = root.lastPlay(); o.off = root.state(); studio.stop() },
                // Two bars, kept in Studio's settings
                () => { studio.setCountIn(2) },
                () => { studio.record(); o.twoPlay = root.lastPlay(); studio.stop() },
                // Past the loop's end: to the loop's start
                () => { studio.songModel.setSong({ loopStart: 8, loopEnd: 16 }) },
                () => { studio.marker = 20; studio.record(); o.loopPlay = root.lastPlay(); studio.stop() },
                // Past the song's end with no loop (a song made shorter keeps the marker): to the song's start
                () => { studio.songModel.setSong({ loopStart: 0, loopEnd: 0 }) },
                () => { studio.marker = 40; studio.record(); o.endPlay = root.lastPlay(); studio.stop() },
                // The open song moved to the trash during the count: stopped, the keyboard no longer recording
                () => { studio.marker = 0; studio.record(); eng.playing = true; eng.counting = true
                        findNamed(studio, "songFiles").trash(studio.songModel.path)
                        o.trashed = { counting: studio.counting, recorderOn: studio.knobs.on, stopped: !eng.playing } },
            ]
            tick.start()
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class CountIn(unittest.TestCase):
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
            f = Path(home) / ".config/nightdrive/settings/studio.json"
            cls.saved = json.loads(f.read_text()) if f.exists() else {}

    def test_record_counts_in_a_bar_by_default(self):
        o = self.out
        self.assertEqual(o["defaultBars"], 1)
        self.assertEqual(o["countPlay"], {"cmd": "play", "from": 4, "countIn": 4})
        self.assertEqual(o["atStart"], {"counting": True, "recording": False, "left": 4})

    def test_the_count_shows_the_beats_left(self):
        self.assertEqual(self.out["mid"], {"counting": True, "recording": False, "left": 3})

    def test_recording_once_the_count_is_over(self):
        self.assertEqual(self.out["after"], {"counting": False, "recording": True, "left": 0})

    def test_a_note_in_the_count_is_left_out_unless_it_snaps_onto_the_start(self):
        self.assertEqual(sorted(self.out["notes"]), [[4, 62], [5, 64]])

    def test_esc_stops_the_count_with_nothing_recorded(self):
        o = self.out
        self.assertTrue(o["escTaken"])
        self.assertEqual(o["afterEsc"], {"counting": False, "recording": False, "left": 0})
        self.assertTrue(o["escStopped"])
        self.assertEqual(o["notesAfterEsc"], 2)

    def test_off_records_at_once(self):
        o = self.out
        self.assertEqual(o["offPlay"], {"cmd": "play", "from": 4})
        self.assertEqual(o["off"], {"counting": False, "recording": True, "left": 0})

    def test_the_setting_is_kept(self):
        self.assertEqual(self.out["twoPlay"]["countIn"], 8)
        self.assertEqual(self.saved.get("countIn"), 2)

    def test_past_the_songs_end_it_leads_to_its_start(self):
        self.assertEqual(self.out["endPlay"], {"cmd": "play", "from": 0, "countIn": 8})

    def test_trashing_the_open_song_in_the_count_stops_it(self):
        self.assertEqual(self.out["trashed"], {"counting": False, "recorderOn": False, "stopped": True})

    def test_past_the_loop_it_leads_to_the_loops_start(self):
        self.assertEqual(self.out["loopPlay"], {"cmd": "play", "from": 8, "countIn": 8})


if __name__ == "__main__":
    unittest.main()
