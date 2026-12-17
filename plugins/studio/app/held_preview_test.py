#!/usr/bin/env python3
"""A sound's change plays no preview note while a MIDI keyboard's key is down on the picked track (#5375): the held note
already lets you hear it. A knob turned with the mouse on the synth's page, and a drum kit picked with the Launchkey's ▼,
each send a preview (a short noteOn) to the engine with no key down, none while one is held, and one again once it is
let go. A key down on another track doesn't hold back the picked one's preview.

Studio.qml runs whole in Quickshell offscreen, in a window, with a stub engine and a throwaway home; the keys come as
the engine's midi events, as from a real keyboard.

    .github/ci/check.py --test plugins/studio/app/held_preview_test.py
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

# The stub engine counts the previews Studio sends (a noteOn with secs, as Studio.audition's)
SHELL = r'''
import QtQuick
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
        property var kits: [{ id: "tr808", name: "808" }, { id: "tr909", name: "909" }]
        property var inputs: []
        property var levels: ({})
        property int armed: -1
        property real inputPeak: 0
        property real peak: 0
        property int previews: 0
        signal midi(var m)
        function send(o) { if (o.cmd === "noteOn" && o.secs) previews++ }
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
    }
    function findNamed(item, name) {
        if (item.objectName === name && item.visible) return item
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
    // Each step, then a pause past the panels' 120 ms wait before they play the preview; previews counted after it
    function knob() { const k = findNamed(studio, "knob:Rise"); if (k) k.turn(20, false); else out.noKnob = true }
    function kit() { eng.midi({ type: "button", button: "rowDown" }) }
    function key(type, k, track) { eng.midi({ type: type, ch: 0, key: k, vel: 100, track: track, beat: 0 }) }
    function count(name) { out[name] = eng.previews; eng.previews = 0 }
    Timer {
        id: tick; interval: 250; repeat: true
        onTriggered: {
            if (root.at < root.steps.length) { root.steps[root.at++](); return }
            console.warn("RESULT " + JSON.stringify(root.out))
            Qt.exit(0)
        }
    }
    id: root
    Timer {
        interval: 300; running: true
        onTriggered: {
            studio.songModel.open({ version: 1, name: "t", tempo: 110, bars: 4, beatsPerBar: 4, loopStart: 0, loopEnd: 0,
                        tracks: [{ id: 1, kind: "synth", name: "A", synth: {}, notes: [] },
                                 { id: 2, kind: "drums", name: "D", kit: "tr808", notes: [] }] },
                      Quickshell.env("HOME") + "/songs/t.studio")
            root.steps = [
                () => { eng.previews = 0; root.knob() }, () => root.count("knobFree"),
                () => { root.key("on", 60, 1); root.knob() }, () => root.count("knobHeld"),
                () => { root.key("on", 64, 1); root.key("off", 60, 1); root.knob() }, () => root.count("knobOneLeft"),
                () => { root.key("off", 64, 1); root.knob() }, () => root.count("knobLetGo"),
                () => { root.key("on", 36, 2); root.knob() }, () => root.count("knobOtherTrack"),
                () => { root.key("off", 36, 2); studio.songModel.pick(1) }, () => { eng.previews = 0; root.kit() },
                () => root.count("kitFree"),
                () => { root.key("on", 36, 2); root.kit() }, () => root.count("kitHeld"),
                () => { root.key("off", 36, 2); root.kit() }, () => root.count("kitLetGo"),
            ]
            tick.start()
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class HeldKeyNoPreview(unittest.TestCase):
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

    def test_found_the_knob(self):
        self.assertNotIn("noKnob", self.out)

    def test_knob_previews_only_with_no_key_held(self):
        o = self.out
        self.assertEqual([o["knobFree"], o["knobHeld"], o["knobOneLeft"], o["knobLetGo"]], [1, 0, 0, 1])

    def test_key_on_another_track_does_not_hold_back(self):
        self.assertEqual(self.out["knobOtherTrack"], 1)

    def test_kit_step_previews_only_with_no_key_held(self):
        o = self.out
        self.assertEqual([o["kitFree"], o["kitHeld"], o["kitLetGo"]], [1, 0, 1])


if __name__ == "__main__":
    unittest.main()
