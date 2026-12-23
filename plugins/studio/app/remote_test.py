#!/usr/bin/env python3
"""The control surface's end in Studio (#5726, RemoteControl.qml, remote.js): Song.qml and Recorder.qml with a stub engine
in Quickshell offscreen, and this test at the other end of the real socket, as Companion's server is. A page is told
the song in parts and then only what changed; a change turns the synth, an effect, the mix; one for another era, track,
effect or with no real value changes nothing; a drag of many messages, with two fingers and over two tracks, is one undo
step, also when the connection drops or the page falls silent in the middle; and a second Studio leaves the socket to
the first until that one has gone. An audio track is armed from there, and what goes wrong in Studio is said there (#5767).

    .github/ci/check.py --test plugins/studio/app/remote_test.py
"""
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QS = shutil.which("qs")

SHELL = r'''
import QtQuick
import Quickshell
import "effects.js" as Effects
ShellRoot {
    QtObject {
        id: eng
        property bool playing: false; property real beat: 0; property real peak: 0.5; property real inputPeak: 0
        property var levels: ({ "12": 0.25 })
        property var kits: [{ id: "808", name: "808" }, { id: "909", name: "909" }]
        property var programs: ["Grand piano", "Bright piano"]
        function send(o) {}
    }
    Item {
        id: win
        property bool recording: false; property string noTake: "No keyboard"; signal troubled(string text); property bool counting: false; property int countLeft: 0; property bool metronome: false; property real marker: 4
        property var track: song.track
        function hearChange(key) {}
    }
    Song { id: song; engine: eng }
    Recorder { id: rec; song: song; engine: eng; onTransport: b => {
        // The desk's own drag, for the test: click takes hold, restart moves it a step, punch lets go
        if (b === "click") song.beginGesture()
        else if (b === "restart") song.setTrack(2, { pan: song.project.tracks[2].pan + 0.1 })
        else if (b === "punch") song.endGesture()
        else if (b === "play") eng.playing = !eng.playing
        else if (b === "undo") song.undo()
        // A drum's hit between two tellings of the levels, and its end
        else if (b === "stop") { eng.peak = 0.9; eng.levels = { "12": 0.8 }; eng.peak = 0; eng.levels = {} }
    } }
    QtObject {
        id: tak
        property int armed: -1
        function arm(id) { armed = id; eng.inputPeak = id < 0 ? 0 : 0.6; if (id < 0) win.troubled("Nothing was recorded") }
    }
    RemoteControl { studio: win; song: song; engine: eng; recorder: rec; takes: tak }
    Component.onCompleted: song.open({ name: "Test", tempo: 110, bars: 4, beatsPerBar: 4, loopStart: 0, loopEnd: 0, tracks: [
        { id: 12, name: "Bass", kind: "synth", synth: { wave: 0.67, bright: 0.3 }, volume: 0.8, pan: 0, notes: [{ t: 0, len: 1, key: 60, vel: 100 }],
          effects: [{ type: "delay", on: true, params: { time: 0.3, mix: 0.3 } }] },
        { id: 13, name: "Drums", kind: "drums", kit: "808", volume: 0.8, pan: 0, notes: [] },
        { id: 14, name: "Bell", kind: "fm", fm: {}, volume: 0.8, pan: 0, notes: [],
          effects: Effects.LIST.map(d => Effects.make(d.type)) },
        { id: 15, name: "Voice", kind: "audio", volume: 0.8, pan: 0, notes: [], clips: [] }] }, "/nonexistent/x.studio")
}
'''


class Page:
    """Companion's end: a connection, the state as its messages leave it, and an answer for each message sent"""

    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(5)
        self.s.connect(path)
        self.f = self.s.makefile("r")
        self.parts, self.era, self.levels, self.n, self.said = {}, None, None, 0, []
        self.last = None
        self.read()

    def read(self):
        m = json.loads(self.f.readline())
        if m["ev"] == "state":
            self.parts.update(m["parts"])
            self.era, self.last = m["era"], m
        elif m["ev"] == "levels":
            self.levels = m
        elif m["ev"] == "say":
            self.said.append(m["text"])
        return m

    def send(self, *ops, **kw):
        self.n += 1
        self.s.sendall((json.dumps(dict({"id": self.n, "era": self.era, "ops": list(ops)}, **kw)) + "\n").encode())
        while True:
            m = self.read()
            if m["ev"] == "answer":
                assert m["id"] == self.n, m
                return m

    def until(self, what, most=5):
        end = time.monotonic() + most
        while not what(self):
            if time.monotonic() > end:
                raise AssertionError("it never came: " + json.dumps(self.parts))
            self.read()

    def close(self):
        self.f.close()
        self.s.close()


def synth(track, **values):
    return {"op": "synth", "track": track, "values": values}


@unittest.skipUnless(QS, "needs quickshell (qs)")
class Remote(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="rc")
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        (d / "app").mkdir()
        for f in HERE.glob("*.js"):
            shutil.copy(f, d / "app")
        for f in ("Song.qml", "Recorder.qml", "RemoteControl.qml"):
            shutil.copy(HERE / f, d / "app")
        (d / "app/shell.qml").write_text(SHELL, encoding="utf-8")
        self.log = open(d / "qs.log", "w+")
        self.addCleanup(self.log.close)
        self.sock = str(d / "nightdrive/studio-remote.sock")
        self.studio = self.start()
        self.page = self.join()
        self.page.until(lambda p: p.parts.get("song"))

    def start(self):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_RUNTIME_DIR=self.tmp.name)
        env.pop("WAYLAND_DISPLAY", None)
        p = subprocess.Popen([QS, "-p", self.tmp.name + "/app/shell.qml"], env=env, stdout=self.log, stderr=self.log)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def join(self, most=8):
        end = time.monotonic() + most
        while True:
            try:
                page = Page(self.sock)
                self.addCleanup(page.close)
                return page
            except (OSError, ValueError):
                if time.monotonic() > end or self.studio.poll() is not None:
                    self.log.seek(0)
                    raise AssertionError("no Studio at the socket: " + self.log.read()[-3000:])
                time.sleep(0.05)

    def test_told_and_changed(self):
        p = self.page
        self.assertEqual([t["id"] for t in p.parts["tracks"]], [12, 13, 14, 15])
        self.assertNotIn("notes", p.parts["tracks"][0])
        self.assertEqual((p.parts["picked"], p.parts["sound"]["synth"]["bright"]), (12, 0.3))
        self.assertFalse(p.parts["song"]["undo"])
        # A knob: only what it changed comes back
        self.assertNotIn("error", p.send(synth(12, cutRest=0.71)))
        p.until(lambda p: p.parts["sound"]["synth"].get("cutRest") == 0.71)
        self.assertEqual(sorted(p.last["parts"]), ["song", "sound"])
        self.assertTrue(p.parts["song"]["undo"])
        # Past its ends it stops there; the mix in its own range
        p.send(synth(12, ampHold=7), {"op": "mix", "track": 13, "values": {"volume": 9, "pan": -4, "mute": True}})
        p.until(lambda p: p.parts["tracks"][1]["mute"])
        self.assertEqual((p.parts["tracks"][1]["volume"], p.parts["tracks"][1]["pan"]), (1.2, -1))
        self.assertEqual(p.parts["sound"]["synth"]["ampHold"], 1)
        # An effect's knob, off, and another preset; the master's has none
        p.send({"op": "effect", "track": 12, "index": 0, "type": "delay", "values": {"mix": 0.9}, "on": False})
        p.until(lambda p: p.parts["effects"][0]["on"] is False)
        self.assertEqual(p.parts["effects"][0]["params"], {"time": 0.3, "mix": 0.9})
        p.send({"op": "effect", "track": 12, "index": 0, "type": "delay", "preset": "Dub"})
        p.until(lambda p: p.parts["effects"][0]["params"]["time"] == 0.6)
        # A preset takes the rows' knobs away; an FM track's and a kit
        p.send({"op": "preset", "track": 12, "name": "Pluck"})
        p.until(lambda p: "cutRest" not in p.parts["sound"]["synth"])
        p.send({"op": "pick", "track": 13})
        p.until(lambda p: p.parts["picked"] == 13)
        p.send({"op": "kit", "track": 13, "kit": "909"})
        p.until(lambda p: p.parts["sound"].get("kit") == "909")
        # The transport, whatever the era; the levels only once asked for
        self.assertNotIn("error", p.send({"op": "button", "name": "play"}, era=-5))
        p.until(lambda p: p.parts["transport"]["playing"])
        self.assertIsNone(p.levels)
        p.send(levels=True)
        p.until(lambda p: p.levels)
        self.assertEqual((p.levels["levels"], p.levels["peak"]), ({"12": 0.25}, 0.5))
        # The loudest since the last telling, however short; then silence, told once
        p.levels = None
        p.send({"op": "button", "name": "stop"})
        p.until(lambda p: p.levels and p.levels["peak"])
        self.assertEqual((p.levels["levels"], p.levels["peak"]), ({"12": 0.8}, 0.9))
        p.until(lambda p: not p.levels["peak"])
        self.assertEqual(p.levels["levels"], {})
        p.levels = None
        p.s.settimeout(0.5)
        with self.assertRaises(TimeoutError):
            p.read()

    def test_where_it_is(self):
        # The marker at rest, the playhead while playing (the stub engine stands at the start)
        p = self.page
        t = p.parts["transport"]
        self.assertEqual((t["beat"], t["canRecord"], t["noTake"], t["armed"]), (4, False, "No keyboard", None))
        p.send({"op": "button", "name": "play"})
        p.until(lambda p: p.parts["transport"]["playing"])
        p.until(lambda p: p.parts["transport"]["beat"] == 0)

    def test_an_audio_track_armed(self):
        p = self.page
        arm = {"op": "arm", "track": 15, "on": True}
        for bad in (dict(arm, track=12), dict(arm, track=99), dict(arm, on=1), dict(arm, track="master")):
            self.assertIn("error", p.send(bad), bad)
        self.assertNotIn("error", p.send(arm, levels=True))
        p.until(lambda p: p.parts["transport"]["armed"] == 15)
        p.until(lambda p: p.levels and p.levels["input"] == 0.6)
        # Not the song's: nothing to undo. Armed already, nothing is done; off, what went wrong is said here
        self.assertFalse(p.parts["song"]["undo"])
        p.send(arm)
        self.assertEqual(p.said, [])
        p.send(dict(arm, on=False))
        p.until(lambda p: p.parts["transport"]["armed"] is None and p.said)
        self.assertEqual(p.said, ["Nothing was recorded"])

    def test_refused(self):
        p = self.page
        good = synth(12, cutRest=0.9)
        got = p.send(good, era=p.era - 1)
        self.assertTrue(got["stale"])
        for bad in (synth(99, cutRest=0.9), synth(13, cutRest=0.9), synth(12, nothing=1), synth(12, cutRest="1"),
                    synth(12, cutRest=True), synth(12, wave=None), {"op": "kit", "track": 13, "kit": "x"},
                    {"op": "effect", "track": 12, "index": 0, "type": "reverb", "values": {"mix": 1}},
                    {"op": "effect", "track": 12, "index": 4, "type": "delay", "values": {"mix": 1}},
                    {"op": "button", "name": "quit"}, {"op": "nothing", "track": 12}, None, 5):
            # A good one beside it isn't done either
            self.assertIn("error", p.send(good, bad), bad)
        self.assertIn("error", p.send(good, {"op": "button", "name": "undo"}))
        # Already so: no undo step
        self.assertNotIn("error", p.send(synth(12, bright=0.3, cutRise=None), {"op": "pick", "track": 12}))
        p.send(levels=True)
        p.until(lambda p: p.levels)
        self.assertNotIn("cutRest", p.parts["sound"]["synth"])
        self.assertFalse(p.parts["song"]["undo"])

    def undone(self, page):
        """One undo takes the drag back whole, and nothing is left to undo"""
        self.assertNotIn("error", page.send({"op": "button", "name": "undo"}))
        page.until(lambda p: not p.parts["song"]["undo"])
        self.assertNotIn("cutRest", page.parts["sound"]["synth"])
        self.assertEqual(page.parts["tracks"][1]["volume"], 0.8)

    def drag(self):
        p = self.page
        for i in range(1, 8):
            p.send(synth(12, cutRest=i / 10), {"op": "mix", "track": 13, "values": {"volume": i / 10}}, held=True)
        p.until(lambda p: p.parts["sound"]["synth"].get("cutRest") == 0.7)

    def test_a_drag_is_one_step(self):
        self.drag()
        self.page.send(held=False)
        self.undone(self.page)
        # What comes after is a step of its own
        self.drag()
        self.page.send(held=False)
        self.page.send(synth(12, cutRest=0.95))
        self.page.until(lambda p: p.parts["sound"]["synth"].get("cutRest") == 0.95)
        self.page.send({"op": "button", "name": "undo"})
        self.page.until(lambda p: p.parts["sound"]["synth"].get("cutRest") == 0.7)
        self.undone(self.page)

    def press(self, *names):
        for n in names:
            self.assertNotIn("error", self.page.send({"op": "button", "name": n}))

    def test_beside_a_drag_on_the_desk(self):
        # The iPad lets go in the middle of the mouse's drag, which stays one step, the iPad's one with it
        self.drag()
        self.press("click", "restart")
        self.page.send(held=False)
        self.press("restart", "restart", "punch")
        self.undone(self.page)
        self.assertEqual(self.page.parts["tracks"][2]["pan"], 0)

    def test_undo_under_a_drag_on_the_desk(self):
        p = self.page
        p.send(synth(12, cutRest=0.2))
        self.press("click", "restart", "undo")
        p.send(synth(12, cutRest=0.9))
        self.press("punch")
        p.until(lambda p: p.parts["sound"]["synth"].get("cutRest") == 0.9)
        self.assertFalse(p.parts["song"]["redo"])
        self.press("undo")
        p.until(lambda p: p.parts["sound"]["synth"].get("cutRest") == 0.2)
        self.undone(p)

    def test_a_preset_and_a_value_of_old(self):
        p = self.page
        p.send({"op": "effect", "track": 12, "index": 0, "type": "delay", "preset": "Dub", "values": {"mix": 0.3}},
               {"op": "preset", "track": 12, "name": "Pluck"}, synth(12, bright=0.3))
        p.until(lambda p: p.parts["effects"][0]["params"]["time"] == 0.6)
        self.assertEqual(p.parts["effects"][0]["params"]["mix"], 0.3)
        self.assertEqual((p.parts["sound"]["synth"]["bright"], p.parts["sound"]["synth"]["wave"]), (0.3, 0.67))
        self.assertEqual(p.parts["sound"]["synth"]["shape"], 0.05)

    def test_every_knob_of_every_effect(self):
        # What an iPad's Effects page turns (#5729): each knob and preset there is, told back as the song has it
        p = self.page
        p.send({"op": "pick", "track": 14})
        p.until(lambda p: len(p.parts["effects"]) > 1)
        for i, fx in enumerate(p.parts["effects"]):
            at = {"op": "effect", "track": 14, "index": i, "type": fx["type"]}
            for n, k in enumerate(fx["params"]):
                self.assertNotIn("error", p.send(dict(at, values={k: 0.91 - n / 100})))
            want = {k: 0.91 - n / 100 for n, k in enumerate(fx["params"])}
            p.until(lambda p: p.parts["effects"][i]["params"] == want)
        self.assertEqual(len(p.parts["effects"]), 10)

    def test_the_connection_drops(self):
        self.drag()
        self.page.close()
        other = self.join()
        other.until(lambda p: p.parts.get("song"))
        other.send(synth(12, cutRest=0.95))
        other.send({"op": "button", "name": "undo"})
        other.until(lambda p: p.parts["sound"]["synth"].get("cutRest") == 0.7)
        self.undone(other)

    def test_silence_ends_the_step(self):
        self.drag()
        time.sleep(3.8)         # RemoteControl.holdFor and a look
        self.page.send(synth(12, cutRest=0.95), held=True)
        self.page.send({"op": "button", "name": "undo"}, held=True)
        self.page.until(lambda p: p.parts["sound"]["synth"].get("cutRest") == 0.7)
        # Undone under the finger: the drag going on is a new step too
        self.page.send(synth(12, cutRest=0.2), held=True)
        self.page.send(held=False)
        self.page.send({"op": "button", "name": "undo"})
        self.page.until(lambda p: p.parts["sound"]["synth"].get("cutRest") == 0.7)
        self.undone(self.page)

    def test_refused_still_lets_go(self):
        self.drag()
        self.assertIn("error", self.page.send(synth(99, cutRest=1), held=False))
        self.page.send(synth(12, cutRest=0.95))
        self.page.send({"op": "button", "name": "undo"})
        self.page.until(lambda p: p.parts["sound"]["synth"].get("cutRest") == 0.7)

    def test_a_second_studio_waits(self):
        self.page.send(synth(12, cutRest=0.95))
        second = self.start()
        time.sleep(2)
        self.assertIsNone(second.poll())
        page = self.join()
        page.until(lambda p: p.parts.get("song"))
        self.assertEqual(page.parts["sound"]["synth"].get("cutRest"), 0.95)     # still the first's
        self.studio.kill()
        self.studio.wait()
        self.studio = second
        page = self.join()
        page.until(lambda p: p.parts.get("song"))
        self.assertNotIn("cutRest", page.parts["sound"]["synth"])


if __name__ == "__main__":
    unittest.main()
