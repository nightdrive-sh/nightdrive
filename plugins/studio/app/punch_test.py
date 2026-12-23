#!/usr/bin/env python3
"""A keyboard's Rec and ⇧ Rec (#5428), the window's side: Rec alone (the engine's `punch`) while the song plays starts
recording at once where the playhead is and a second press ends it, the song and the playhead going on (nothing sent
to the engine: no stop, play or locate), and only the notes played between are recorded; from a stop it is Record,
after the count-in. ⇧ Rec (`record`) while playing stops and, once the engine says it has, records from the marker
after the count-in; during the count it stops. The window's Record and r still start at once while playing. The
engine's side (Rec to `punch`, ⇧ Rec to `record` on a Komplete Kontrol A and a Launchkey) is a49_test.rs and
launchkey.rs.

Studio.qml runs whole in Quickshell offscreen, with a stub engine and a throwaway home.

    .github/ci/check.py --test plugins/studio/app/punch_test.py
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
        property var sent: []
        signal midi(var m)
        signal recorded(var m)
        signal recordBegun()
        signal failed(string message)
        signal armAnswered(string error)
        property string takeError: ""
        property bool slow: false           // as the real one: it says it has stopped a moment later
        property int took: 0                // takes begun (record)
        function send(o) {
            // Only the transport: the song itself goes to the engine on every edit
            if (["play", "stop", "locate"].indexOf(o.cmd) >= 0) sent.push(o)
            if (o.cmd === "record") took++
            if (o.cmd === "stop" && !slow) { playing = false; counting = false }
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
    function press(b) { eng.midi({ type: "button", button: b }) }
    function key(k, beat) {
        eng.midi({ type: "on", ch: 0, key: k, vel: 100, track: 1, beat: beat })
        eng.midi({ type: "off", ch: 0, key: k, vel: 0, track: 1, beat: beat + 0.5 })
    }
    function sent() { const s = eng.sent; eng.sent = []; return s }
    function state() { return { counting: studio.counting, recording: studio.recording, playing: eng.playing } }
    function notes() { return studio.songModel.project.tracks[0].notes.map(n => [n.t, n.key]).sort((a, b) => a[0] - b[0]) }
    function playAt(b) { eng.sent = []; eng.playing = true; eng.counting = false; eng.beat = b }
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
                // From a stop, Rec is Record: the count-in from the marker
                () => { studio.marker = 4; root.press("punch"); o.fromStop = { sent: root.sent(), state: root.state() }
                        studio.stop(); root.sent() },
                // Playing, not recording: a note before the punch is left out; Rec punches in at the playhead
                () => { root.playAt(2); root.key(60, 2)
                        eng.beat = 5; root.press("punch"); o.punchIn = { sent: root.sent(), state: root.state() }
                        eng.beat = 6; root.key(62, 6) },
                // Rec again: out, the song going on; a note after it is left out
                () => { eng.beat = 8; root.press("punch"); o.punchOut = { sent: root.sent(), state: root.state() }
                        eng.beat = 9; root.key(64, 9) },
                // And in again later in the same pass
                () => { eng.beat = 12; root.press("punch"); o.punchAgain = root.state(); eng.beat = 13; root.key(65, 13) },
                () => { root.press("punch"); o.notes = root.notes(); o.afterPunches = root.state() },
                // ⇧ Rec while playing and recording: stopped, then the count-in from the marker once the engine has
                () => { root.press("punch"); root.press("record"); o.againStop = root.sent() },
                () => { o.again = { sent: root.sent(), state: root.state() } },
                // ⇧ Rec in the count: stopped
                () => { eng.playing = true; eng.counting = true; root.press("record")
                        o.againInCount = { sent: root.sent(), state: root.state() } },
                // The window's Record and r while playing: at once, as before, nothing sent
                () => { root.playAt(20); studio.record(); o.record = { sent: root.sent(), state: root.state() }
                        studio.record(); root.sent() },
                () => { root.playAt(22)
                        findNamed(studio, "studioKeys").pressed({ key: Qt.Key_R, text: "r", modifiers: 0, isAutoRepeat: false, accepted: false })
                        o.rKey = { sent: root.sent(), state: root.state() }; studio.stop() },
                // Stop and Rec before the engine has stopped (#5728): the count-in once it has, not a punch-in
                () => { root.playAt(6); eng.slow = true; studio.stop(); root.press("punch")
                        o.stopRec = { sent: root.sent(), state: root.state() }; eng.playing = false },
                () => { o.stopRecThen = { sent: root.sent(), state: root.state() }; studio.stop(); root.sent() },
                // And a Stop after them takes it back
                () => { root.playAt(6); studio.stop(); root.press("punch"); studio.stop(); root.sent(); eng.playing = false },
                () => { o.takenBack = { sent: root.sent(), state: root.state() } },
                // Rec and Play, or from the start, before the engine has said a word: stopped; recording from there
                () => { root.press("punch"); root.press("play"); o.recPlay = { sent: root.sent(), state: root.state() } },
                () => { root.press("punch"); root.press("restart"); o.recRestart = { sent: root.sent(), state: root.state() }
                        studio.stop(); root.sent() },
                // An audio take: out and in again before the first is put down, the second after it and ended by Stop
                () => { studio.audioTakes.armed = 1; eng.armed = 1; eng.took = 0; root.playAt(2)
                        root.press("punch"); root.press("punch"); root.press("punch")
                        o.outIn = [eng.took, studio.audioTakes.recording, studio.recording]
                        eng.recorded({ track: 1, path: "", start: 2, len: 0, dropped: 0 })
                        o.outInThen = [eng.took, studio.audioTakes.recording, studio.recording]
                        studio.stop(); o.outInStop = [studio.audioTakes.ending, studio.recording]
                        eng.recorded({ track: 1, path: "", start: 2, len: 0, dropped: 0 }) },
                // Nothing would be recorded (#5767): an audio track picked and none armed, its input still opening, no
                // keyboard. Not begun from a stop, while it plays or by ⇧ Rec, the song playing on, and said why
                () => { const s = studio.songModel
                        eng.slow = false; eng.playing = false; studio.audioTakes.armed = -1; eng.armed = -1
                        s.addTrack("audio"); s.setTrack(s.picked, { name: "Voice" }); root.sent()
                        const tried = name => { studio.message = ""; root.press(name)
                            return { sent: root.sent(), state: root.state(), said: studio.message, bad: studio.messageBad } }
                        o.unarmed = [tried("punch")]
                        root.playAt(3); o.unarmed.push(tried("punch"), tried("record"))
                        eng.playing = false; studio.audioTakes.armed = studio.track.id; o.opening = tried("punch")
                        eng.armed = studio.track.id; o.armed = tried("punch"); studio.stop()
                        eng.recorded({ track: studio.track.id, path: "", start: 0, len: 0, dropped: 0 })
                        studio.audioTakes.armed = -1; eng.armed = -1; s.pick(0); eng.midiPorts = []; root.sent()
                        o.nothing = tried("punch"); o.shown = studio.canRecord
                        // An audio take alone, ended or never begun without Stop: Record goes out with it
                        const t = studio.audioTakes, voice = s.project.tracks[1].id
                        const end = () => { eng.recorded({ track: voice, path: "", start: 0, len: 0, dropped: 0 }); return [studio.recording, studio.counting, studio.message] }
                        const go = beat => { t.arm(voice); eng.armed = voice; eng.armAnswered(""); eng.takeError = ""
                                             if (beat) root.playAt(beat); else eng.playing = false
                                             studio.message = ""; root.press("punch") }
                        s.pick(1)
                        go(); o.wasCounting = studio.counting; t.arm(-1); o.cutCount = end()
                        go(3); eng.recordBegun(); o.wasRed = studio.recording; t.arm(-1); o.cutTake = [end()[0], eng.playing]
                        go(3); eng.failed("No room"); o.neverBegun = [studio.recording, t.recording, t.ending]
                        go(3); eng.recordBegun(); eng.failed("Another thing"); o.goesOn = [studio.recording, t.recording]
                        // A full disk stays the reason
                        eng.takeError = "No space left"; root.press("punch"); o.full = end()[2]
                        // With a keyboard on a track of its own, Record goes on; the track armed meanwhile says so
                        eng.midiPorts = ["keys"]; s.pick(0)
                        go(3); eng.recordBegun(); t.arm(-1); end(); o.keysOn = studio.recording
                        t.arm(voice); o.late = studio.message; root.press("punch"); t.arm(-1)
                        // An input that failed to open late, another track armed since
                        t.arming = 0; t.arm(1); t.arm(voice)
                        while (t.arming > 1) eng.armAnswered("No such input")
                        o.other = t.armed === voice; eng.armAnswered("No such input"); o.own = t.armed },
            ]
            tick.start()
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class KeyboardRec(unittest.TestCase):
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

    def test_rec_from_a_stop_counts_in_as_record(self):
        o = self.out["fromStop"]
        self.assertEqual(o["sent"], [{"cmd": "play", "from": 4, "countIn": 4}])
        self.assertTrue(o["state"]["counting"])

    def test_rec_while_playing_punches_in_at_once(self):
        o = self.out["punchIn"]
        self.assertEqual(o["sent"], [], "no stop, play or locate: the song goes on")
        self.assertEqual(o["state"], {"counting": False, "recording": True, "playing": True})

    def test_rec_again_punches_out_and_the_song_goes_on(self):
        o = self.out["punchOut"]
        self.assertEqual(o["sent"], [])
        self.assertEqual(o["state"], {"counting": False, "recording": False, "playing": True})
        self.assertEqual(self.out["punchAgain"], {"counting": False, "recording": True, "playing": True})
        self.assertEqual(self.out["afterPunches"]["recording"], False)

    def test_only_the_notes_between_punches_are_recorded(self):
        self.assertEqual(self.out["notes"], [[6, 62], [13, 65]])

    def test_shift_rec_while_playing_stops_and_counts_in(self):
        self.assertEqual(self.out["againStop"], [{"cmd": "stop"}])
        o = self.out["again"]
        self.assertEqual(o["sent"], [{"cmd": "play", "from": 4, "countIn": 4}])
        self.assertTrue(o["state"]["counting"])

    def test_shift_rec_in_the_count_stops(self):
        o = self.out["againInCount"]
        self.assertEqual(o["sent"], [{"cmd": "stop"}])
        self.assertEqual(o["state"], {"counting": False, "recording": False, "playing": False})

    def test_the_windows_record_and_r_still_start_at_once_while_playing(self):
        for name in ("record", "rKey"):
            o = self.out[name]
            self.assertEqual(o["sent"], [], name)
            self.assertEqual(o["state"], {"counting": False, "recording": True, "playing": True}, name)

    def test_rec_right_after_stop_counts_in_once_stopped(self):
        still = {"counting": False, "recording": False}
        o = self.out["stopRec"]
        self.assertEqual((o["sent"], o["state"]), ([{"cmd": "stop"}], dict(still, playing=True)))
        o = self.out["stopRecThen"]
        self.assertEqual(o["sent"][0]["countIn"], 4)
        self.assertTrue(o["state"]["counting"])
        self.assertEqual(self.out["takenBack"], {"sent": [], "state": dict(still, playing=False)})

    def test_play_or_restart_right_after_rec(self):
        o = self.out["recPlay"]
        self.assertEqual([s["cmd"] for s in o["sent"]], ["play", "stop"])
        self.assertEqual(o["state"], {"counting": False, "recording": False, "playing": False})
        o = self.out["recRestart"]
        self.assertEqual([s["cmd"] for s in o["sent"]], ["play", "locate"])
        self.assertEqual(o["state"], {"counting": False, "recording": True, "playing": False})

    def test_an_audio_take_waits_for_the_one_before(self):
        self.assertEqual(self.out["outIn"], [1, False, True])
        self.assertEqual(self.out["outInThen"], [2, True, True])
        self.assertEqual(self.out["outInStop"], [True, False])

    def test_a_take_that_would_record_nothing(self):
        still = {"counting": False, "recording": False}
        for o, playing in zip(self.out["unarmed"], (False, True, True)):
            self.assertEqual((o["sent"], o["state"], o["bad"]), ([], dict(still, playing=playing), True))
            self.assertIn("Voice isn't armed", o["said"])
        self.assertEqual(self.out["opening"]["sent"], [])
        self.assertIn("still opening", self.out["opening"]["said"])
        self.assertEqual((self.out["armed"]["said"], self.out["armed"]["state"]["counting"]), ("", True))
        self.assertIn("no MIDI keyboard", self.out["nothing"]["said"])
        self.assertEqual((self.out["nothing"]["sent"], self.out["shown"]), ([], False))

    def test_a_take_ended_without_stop_leaves_no_red_record(self):
        o = self.out
        self.assertEqual((o["wasCounting"], o["cutCount"]), (True, [False, False, ""]))
        self.assertEqual((o["wasRed"], o["cutTake"]), (True, [False, True]))
        self.assertEqual((o["neverBegun"], o["goesOn"]), ([False, False, False], [True, True]))
        self.assertIn("No space left", o["full"])
        self.assertTrue(o["keysOn"])
        self.assertIn("record again", o["late"])

    def test_a_late_failure_leaves_the_track_armed_since(self):
        self.assertEqual((self.out["other"], self.out["own"]), (True, -1))


if __name__ == "__main__":
    unittest.main()
