#!/usr/bin/env python3
"""On the Master's page the picked track's Volume and Pan show at the right of the tabs' line, with its name (#5427): a
keyboard's mix button (a Launchkey's Capture MIDI, a Komplete Kontrol A's Shift) + knob 1 or 2 turns them on any page,
and the Master's page has no column of the track, so a touched knob's ring and an uncaught knob's marker showed
nowhere. They fit beside the Master's tab at 968, 720 and 528 px; the Mixer page still leaves them to its columns.
BottomPanel.qml with Song.qml, Recorder.qml and a stub engine, in a Quickshell window, offscreen.

    .github/ci/check.py --test plugins/studio/app/master_level_test.py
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

RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 1400; implicitHeight: 400
        AppLook { id: look }
        QtObject {
            id: eng
            property var levels: ({})
            property real peak: 0
            property int armed: -1
            property real inputPeak: 0
            property var kits: [{ id: "808", name: "808" }, { id: "909", name: "909" }]
            property var programs: Array.from({ length: 128 }, (_, i) => "Program " + i)
            property string soundfont: "Test"
            property bool playing: false
            property bool ready: true
            property bool soundfontOwn: true
            property var inputs: []
            property string defaultInput: ""
            function send(o) {}
        }
        Song { id: song; engine: eng }
        Item {
            id: studio
            readonly property QtObject look: look
            readonly property QtObject engine: eng
            property string panelPage: "sound"
            readonly property bool effectsPage: panelPage === "effects"
            readonly property bool mixerPage: panelPage === "mixer"
            readonly property bool masterPage: panelPage === "master"
            property var noteGroup: null      // the open note-effect group (#5367): none here
            readonly property var track: song.track
            readonly property var project: song.project
            function showPage(p) { panelPage = p }
            function audition(k, v) {}
        }
        Recorder { id: rec; song: song; engine: eng; mixerShown: studio.mixerPage; masterShown: studio.masterPage }
        QtObject { id: takes; property int armed: -1; function toggle(id) {} }
        Item {
            id: all
            anchors.fill: parent
            BottomPanel { id: panel; x: 0; y: 0; width: 968; height: 330; studio: studio; song: song; recorder: rec; takes: takes }
        }
        TestCase {
            id: tc; when: false; name: "masterlevel"
            function find(from, name) {
                if (from.objectName === name && from.visible) return from
                for (const c of from.children || []) { const hit = find(c, name); if (hit) return hit }
                return null
            }
            function xl(it) { return it.mapToItem(panel, 0, 0).x }
            function xr(it) { return it.mapToItem(panel, it.width, 0).x }
            function shown(it, name) { const r = find(it, name); return r !== null && r.opacity > 0 }
            // The page's head at a width: the track's volume and pan shown whole, right of the Master's tab, not over it
            function head() {
                const lv = find(panel, "trackLevel"), tab = find(panel, "masterTab"), name = find(panel, "masterTrackName")
                if (!lv) return { level: false }
                return {
                    level: true,
                    whole: xl(lv) >= -0.5 && xr(lv) <= panel.width + 0.5,
                    clear: tab !== null && xr(tab) <= (name ? xl(name) : xl(lv)) + 0.5,
                    name: name !== null && name.children[1].text === song.track.name
                }
            }
            function go() {
                const out = {}
                song.open({ bars: 8, beatsPerBar: 4, tempo: 110, tracks: [] }, "/nonexistent/x.studio")
                song.addTrack("synth"); song.addTrack("drums")
                song.pick(1)
                studio.panelPage = "master"; wait(150)
                out.wide = head()
                panel.width = 720; wait(150)
                out.mid = head()
                panel.width = 528; wait(150)
                out.narrow = head()
                panel.width = 968; wait(150)

                // The mix button held, knob 1 touched: the Volume handle is ringed here, as there is no column of it
                const lv = find(panel, "trackLevel"), vol = find(lv, "level:Volume"), pan = find(lv, "level:Pan")
                rec.touch(0, true, true); wait(250)
                out.ring = [shown(vol, "touchRing"), shown(pan, "touchRing")]
                rec.touch(0, false, true); wait(250)
                out.ringOff = shown(vol, "touchRing")
                // An absolute knob away from the value (0.8 of 0–1.2): its marker on the Pan groove until it gets there
                rec.knob(1, 0, "1:21", true); wait(50)
                out.ghost = [shown(pan, "ghost"), song.track.pan === undefined || song.track.pan === 0]
                // An endless knob with the mix button turns the picked track's Volume, which the groove shows
                const before = vol.value
                rec.turn(0, 0.1, true); rec.flushKnobs(); wait(50)
                out.turn = vol.value > before + 0.05

                // The Mixer page still has its columns instead
                studio.panelPage = "mixer"; wait(150)
                out.mixer = find(panel, "trackLevel") === null
                // A track's own pages show it without the name beside it (the tabs' line has it at the left)
                studio.panelPage = "sound"; wait(150)
                out.sound = [find(panel, "trackLevel") !== null, find(panel, "masterTrackName") === null]

                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""


HEAD = {"level": True, "whole": True, "clear": True, "name": True}
NARROW = dict(HEAD, name=False)


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class MasterLevel(unittest.TestCase):
    maxDiff = None
    def test_master_page_shows_the_track_mix(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name == "kit":
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(found, log[-3000:])
        self.assertEqual(json.loads(found.group(1)), {
            "wide": HEAD,
            # A narrow window (under 900) leaves out the name, as the tabs' line does a track's
            "mid": NARROW,
            "narrow": NARROW,
            "ring": [True, False],
            "ringOff": False,
            "ghost": [True, True],
            "turn": True,
            "mixer": True,
            "sound": [True, True],
        })
        self.assertNotRegex(log, r"binding loop|TypeError|ReferenceError")


if __name__ == "__main__":
    unittest.main()
