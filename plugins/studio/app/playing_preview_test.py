#!/usr/bin/env python3
"""While the song plays (or records) an edit plays no preview note (#5432): the song already lets you hear it. Stopped,
each of these sends one or more previews (a short noteOn) to the engine; playing, none: a note drawn and dragged up in
the roll, a note clicked and dragged, a knob turned on the synth's Sound page, a drum kit picked (the Launchkey's ▼). The
bottom panel's Volume and Pan and an effect's knob preview nothing either way. A click on the roll's own keyboard plays
its key both ways: that is playing, not a preview.

Studio.qml runs whole in Quickshell offscreen, in a window, with a stub engine and a throwaway home; the mouse is real
(QtTest).

    .github/ci/check.py --test plugins/studio/app/playing_preview_test.py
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
import QtTest
import Quickshell
import qs
import qs.kit
ShellRoot {
    id: root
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
        TestCase {
            id: tc; when: false; name: "playingpreview"
            function find(item, test) {
                if (test(item) && item.visible) return item
                for (const k of item.children || []) { const hit = find(k, test); if (hit) return hit }
                return null
            }
            function named(name) { return find(studio, x => x.objectName === name) }
            function roll() { return named("studioKeys").roll }
            function at(item, x, y) { return item.mapToItem(studio, x, y) }
            // A grid cell of the roll, from its top left (past the keys and the ruler)
            function cell(r, col, row) { return at(r, r.keysW + 40 + col * r.ppb, r.rulerH + 60 + row * r.rowH) }
            function count() { wait(300); const n = eng.previews; eng.previews = 0; return n }

            // Each edit once, the previews it sent counted after the panels' 120 ms wait
            function pass(out) {
                const song = studio.songModel
                song.pick(0); studio.showPage("sound"); wait(200)
                eng.previews = 0
                // A note drawn on the empty grid and dragged up a row as it is drawn
                const r = roll(), a = cell(r, 0, 0), up = cell(r, 0, -1)
                mousePress(studio, a.x, a.y); mouseMove(studio, up.x, up.y); mouseRelease(studio, up.x, up.y)
                out.draw = count()
                // That note clicked and dragged a row down (a move)
                mousePress(studio, up.x + 4, up.y); mouseMove(studio, a.x + 4, a.y); mouseRelease(studio, a.x + 4, a.y)
                out.move = count()
                // A key of the roll's own keyboard clicked
                const k = at(r, r.keysW / 2, r.rulerH + 60)
                mouseClick(studio, k.x, k.y)
                out.keyStrip = count()
                // The synth's Rise knob turned
                const knob = named("knob:Rise")
                if (knob) knob.turn(20, false); else out.noKnob = true
                out.knob = count()
                // The bottom panel's Volume and Pan, scrolled
                const lv = named("trackLevel")
                const v = at(lv, lv.width * 0.25, lv.height / 2), p = at(lv, lv.width * 0.8, lv.height / 2)
                mouseWheel(studio, v.x, v.y, 0, -120); mouseWheel(studio, p.x, p.y, 0, 120)
                out.level = count()
                // An effect's knob, on the Effects page
                studio.showPage("effects"); wait(200)
                const fx = named("knob:Size")
                if (fx) fx.turn(20, false); else out.noFxKnob = true
                out.fxKnob = count()
                // The drum track's kit, a step down
                song.pick(1); studio.showPage("sound"); wait(200); eng.previews = 0
                eng.midi({ type: "button", button: "rowDown" })
                out.kit = count()
                song.undo(); song.undo(); song.undo(); song.undo(); song.undo(); song.undo()
            }
            function go() {
                studio.songModel.open({ version: 1, name: "t", tempo: 110, bars: 4, beatsPerBar: 4, loopStart: 0, loopEnd: 0,
                        tracks: [{ id: 1, kind: "synth", name: "A", synth: {}, notes: [], effects: [
                                     { type: "reverb", on: true, params: { size: 0.35, decay: 0.35, tone: 0.55, mix: 0.25 } }] },
                                 { id: 2, kind: "drums", name: "D", kit: "tr808", notes: [] }] },
                      Quickshell.env("HOME") + "/songs/t.studio")
                wait(300)
                const out = { stopped: {}, playing: {} }
                pass(out.stopped)
                eng.playing = true
                pass(out.playing)
                console.warn("RESULT " + JSON.stringify(out))
                Qt.exit(0)
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.exit(0) } } }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class PlayingNoPreview(unittest.TestCase):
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
                               timeout=90)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            assert m, (p.stdout + p.stderr)[-3000:]
            cls.out = json.loads(m.group(1))

    def test_ran(self):
        self.assertNotIn("error", self.out)
        for k in ("noKnob", "noFxKnob"):
            self.assertNotIn(k, self.out["stopped"])

    def test_stopped_edits_preview(self):
        s = self.out["stopped"]
        for k in ("draw", "move", "knob", "kit"):
            self.assertGreaterEqual(s[k], 1, k)

    def test_playing_edits_preview_nothing(self):
        p = self.out["playing"]
        for k in ("draw", "move", "knob", "kit", "level", "fxKnob"):
            self.assertEqual(p[k], 0, k)

    def test_level_and_effects_never_preview(self):
        self.assertEqual([self.out["stopped"]["level"], self.out["stopped"]["fxKnob"]], [0, 0])

    def test_roll_keyboard_plays_either_way(self):
        self.assertEqual([self.out["stopped"]["keyStrip"], self.out["playing"]["keyStrip"]], [1, 1])


if __name__ == "__main__":
    unittest.main()
