#!/usr/bin/env python3
"""The zoom's 4 bars (#5380, zoomfit.js): the button between − and + and the 0 key zoom so 4 whole bars fill the view,
from the bar the playhead is in while it is in sight, else the bar at the view's left edge. zoomfit.js in node, and the
key and the button on PianoRoll.qml with StudioKeys.qml and Song.qml in a Quickshell window, offscreen.

    .github/ci/check.py --test plugins/studio/app/zoomfit_test.py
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
NODE = shutil.which("node")


def fit(*args):
    src = (HERE / "zoomfit.js").read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(fit(%s)))\n" % ", ".join(map(json.dumps, args)),
                        encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True).stdout)


@unittest.skipUnless(NODE, "needs node")
class Fit(unittest.TestCase):
    # A 1000 px view over 32 bars of 4 (128 beats): zoom 1 is 1000/128 px a beat; 4 bars at 1000/16
    def test_from_the_playhead_in_sight(self):
        out = fit(1000, 1000 / 128, 1000 / 128, 0, 128, 4, 41, 1, 32, 4, 0)
        self.assertAlmostEqual(out["zoom"], 8)
        self.assertAlmostEqual(out["x"], 40 * 1000 / 16)    # bar 11 (beat 40) at the left edge

    def test_from_the_left_edge_with_the_playhead_out_of_sight(self):
        # Zoomed in at 125 px a beat, the view from beat 82.4: the playhead at 0 is off screen, so bar 21 (beat 80)
        out = fit(1000, 1000 / 128, 125, 82.4 * 125, 128, 4, 0, 1, 32, 4, 0)
        self.assertAlmostEqual(out["zoom"], 8)
        self.assertAlmostEqual(out["x"], 80 * 1000 / 16)

    def test_kept_in_the_grid_and_the_zoom_limits(self):
        # Near the song's end: the last 4 bars, the grid's pad after them
        out = fit(1000, 1000 / 128, 1000 / 128, 0, 128, 4, 126, 1, 32, 4, 12)
        self.assertAlmostEqual(out["x"], 112 * 1000 / 16 + 12)
        # A song of 2 bars: the whole of it (zoom 1); 3/4 time: 12 beats are 4 bars
        self.assertEqual(fit(1000, 125, 125, 0, 8, 4, 0, 1, 16, 4, 0), {"zoom": 1, "x": 0})
        self.assertAlmostEqual(fit(1200, 10, 10, 0, 120, 3, 0, 1, 64, 4, 0)["zoom"], 10)
        # No further in than the zoom allows
        self.assertEqual(fit(1000, 1, 1, 0, 1000, 4, 0, 1, 16, 4, 0)["zoom"], 16)


RUNNER = """
import QtQuick
import Quickshell
import qs
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 1000; implicitHeight: 320
        QtObject { id: eng; property bool playing: false; function send(o) {} }
        Song { id: song; engine: eng }
        PianoRoll {
            id: roll
            anchors.fill: parent
            c: Theme
            track: song.project ? song.project.tracks[0] : null
            root: 9; scale: "minor"; grid: 0.25; beats: song.beats; beatsPerBar: 4
        }
        Item {
            id: studio
            readonly property var track: song.track
            readonly property bool audioTrack: false
            readonly property var project: song.project
            readonly property bool panelOpen: false
            readonly property QtObject look: QtObject { function moved(e) {} }
            function say(text) {}
        }
        Item { id: sheet; property bool shown: false; function pressed(e) {} }
        StudioKeys { id: keys; studio: studio; song: song; roll: roll; lane: sheet; sheet: sheet; sections: sheet }
        function press(text) { keys.pressed({ key: 0, text: text, modifiers: Qt.NoModifier, isAutoRepeat: false, accepted: false }) }
        function named(item, name) {
            if (item.objectName === name) return item
            for (let i = 0; i < item.children.length; i++) { const f = named(item.children[i], name); if (f) return f }
            return null
        }
        // The view's first and last beat in sight, and the zoom
        function seen() { const z = roll.zoomState(); return [z.viewX / z.ppb, (z.viewX + z.view) / z.ppb, z.zoom] }
        function go() {
            const out = {}
            song.open({ bars: 32, beatsPerBar: 4, tempo: 120, tracks: [{ id: 1, kind: "synth", notes: [] }] }, "/nonexistent/x.studio")
            // Zoomed out, the playhead in bar 11: 0 shows bars 11–14
            roll.playBeat = 41
            press("0"); out.key = seen()
            // Zoomed further in, the view scrolled to beat ~82 and the playhead (0) out of sight: the button, bar 21 on
            press("+"); press("+"); press("+")
            roll.playBeat = 0
            roll.reveal(100)
            out.edge = Math.floor(roll.zoomState().viewX / roll.zoomState().ppb / 4) * 4
            named(roll, "zoom:fit").press(); out.button = seen()
            out.max = roll.maxZoom
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        Timer { running: true; interval: 300; onTriggered: { try { win.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Roll(unittest.TestCase):
    def test_key_and_button(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name == "kit":
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            done = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60)
        log = done.stdout + done.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(found, log[-3000:])
        out = json.loads(found.group(1))
        self.assertNotIn("error", out)
        # 4 whole bars, the view's width exactly
        self.assertAlmostEqual(out["key"][0], 40, places=3)
        self.assertAlmostEqual(out["key"][1], 56, places=3)
        self.assertGreater(out["edge"], 0)
        self.assertAlmostEqual(out["button"][0], out["edge"], places=3)
        self.assertAlmostEqual(out["button"][1], out["edge"] + 16, places=3)
        self.assertEqual(out["button"][2], out["key"][2])
        self.assertEqual(out["max"], 32)    # 32 bars: room for 1 to fill the view, past the old 16


if __name__ == "__main__":
    unittest.main()
