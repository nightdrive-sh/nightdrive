#!/usr/bin/env python3
"""A note with its own effect is heard through it when clicked, dragged or turned with the velocity wheel (#5373): the
roll's audition carries the note's fx (its group's id), and Studio's noteOn passes it to the engine, which plays it on
the group's instrument (engine note_fx_test.rs). A note without one, or one just drawn, auditions with fx 0. Real mouse
events (QtTest) on PianoRoll.qml with Song.qml and a stub engine, in a Quickshell window, offscreen, in a throwaway
home.

    .github/ci/check.py --test plugins/studio/app/note_fx_preview_test.py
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
import qs
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 1000; implicitHeight: 320
        property var heard: []
        QtObject { id: eng; property bool playing: false; function send(o) {} }
        Song { id: song; engine: eng }
        PianoRoll {
            id: roll
            anchors.fill: parent
            c: Theme
            track: song.project ? song.project.tracks[0] : null
            root: 9; scale: "minor"; grid: 0.5; beats: song.beats
            onCommit: notes => song.setNotes(0, notes, true)
            onGestureBegin: song.beginGesture()
            onGestureEnd: song.endGesture()
            onAudition: (key, vel, fx) => win.heard.push([key, fx])
        }
        TestCase {
            id: tc; when: false; name: "notefxpreview"
            function at(t, key) {
                return Qt.point(roll.keysW + t * roll.ppb - roll.viewX + 2, roll.rulerH + roll.yOf(key) - roll.viewY)
            }
            // What a gesture auditioned, the list emptied for the next
            function took() { wait(50); const h = win.heard.slice(); win.heard = []; return h }
            function go() {
                const out = {}
                song.open({ bars: 2, beatsPerBar: 4, tracks: [{ id: 1, kind: "synth", notes: [
                    { t: 0, len: 1, key: 57, vel: 90, fx: 3 }, { t: 2, len: 1, key: 57, vel: 50 }],
                    noteFx: [{ id: 3, effects: [{ type: "drive", on: true, params: { drive: 0.8 } }] }] }] },
                    "/nonexistent/x.studio")
                wait(100)
                let p = at(0.5, 57)
                mouseClick(roll, p.x, p.y)
                out.clickFx = took()
                p = at(2.5, 57)
                mouseClick(roll, p.x, p.y)
                out.clickPlain = took()
                // The note with its effect dragged up a row: heard at its new key, still through its effect
                p = at(0.5, 57); const up = at(0.5, 59)
                mousePress(roll, p.x, p.y); mouseMove(roll, up.x, up.y); mouseRelease(roll, up.x, up.y)
                out.drag = took()
                // The velocity wheel over it, heard once the turn stops
                mouseWheel(roll, up.x, up.y, 0, 120, Qt.NoButton, Qt.NoModifier)
                wait(roll.velocity.idle + 150)
                out.wheel = took()
                // A note drawn on the empty grid has no effect
                p = at(5, 64)
                mouseClick(roll, p.x, p.y)
                mouseClick(roll, p.x, p.y)
                out.draw = took()
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class NoteFxPreview(unittest.TestCase):
    def test_audition_carries_the_notes_effect(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as home:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name == "kit":
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            (Path(tmp) / "shell.qml").write_text(RUNNER, encoding="utf-8")
            env = {k: v for k, v in os.environ.items()
                   if k not in ("WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
            env.update(QT_QPA_PLATFORM="offscreen", NO_COLOR="1", HOME=home, XDG_CONFIG_HOME=home + "/.config",
                       XDG_STATE_HOME=home + "/.local/state", XDG_DATA_HOME=home + "/.local/share",
                       XDG_CACHE_HOME=home + "/.cache", XDG_RUNTIME_DIR=home)
            run = subprocess.run(["qs", "-p", str(Path(tmp) / "shell.qml")], env=env, capture_output=True,
                                 text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(found, log[-3000:])
        out = json.loads(found.group(1))
        self.assertNotIn("error", out)
        self.assertEqual(out["clickFx"], [[57, 3]])
        self.assertEqual(out["clickPlain"], [[57, 0]])
        self.assertEqual(out["drag"], [[57, 3], [59, 3]])
        self.assertEqual(out["wheel"], [[59, 3]])
        self.assertTrue(out["draw"], "a note drawn is heard")
        self.assertTrue(all(fx == 0 for _, fx in out["draw"]), out["draw"])


if __name__ == "__main__":
    unittest.main()
