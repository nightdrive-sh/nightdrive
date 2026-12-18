#!/usr/bin/env python3
"""On the Mixer page (#5430) a column's controls leave the picked track as it is: dragging or wheeling another track's
Volume or Pan, and clicking its Mute or Solo, change that track only, while the picked one (and so the roll) stays. A
click on a column's name or an empty spot still picks its track, and a MIDI keyboard's knobs (#5423, the picked track's
Volume and Pan) don't move the pick either. Real mouse input (QtTest) on MixerPanel.qml wired to Song.qml as
BottomPanel.qml has it, with Recorder.qml and a stub engine, in a Quickshell window, offscreen.

    .github/ci/check.py --test plugins/studio/app/mixer_pick_test.py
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
        implicitWidth: 900; implicitHeight: 300
        AppLook { id: look }
        QtObject { id: eng; property bool playing: false; function send(o) {} }
        Song { id: song; engine: eng }
        Recorder { id: rec; song: song; engine: eng; mixerShown: true }
        Item {
            id: all
            anchors.fill: parent
            // Wired as BottomPanel.qml has it
            MixerPanel {
                id: mixer
                anchors.fill: parent
                c: look
                tracks: song.project ? song.project.tracks : []
                project: song.project
                picked: song.picked
                onPick: i => song.pick(i)
                onEdit: (i, changes) => song.setTrack(i, changes)
                onStarted: song.beginGesture()
                onFinished: song.endGesture()
            }
        }
        TestCase {
            id: tc; when: false; name: "mixerpick"
            function find(from, test) {
                if (test(from)) return from
                for (const c of from.children || []) { const hit = find(c, test); if (hit) return hit }
                return null
            }
            function column(n) { return find(mixer, x => x.objectName === "mixer:" + n) }
            function knob(n, label) { return find(column(n), x => x.moved !== undefined && x.label === label) }
            function chip(n, text) { return find(column(n), x => x.clicked !== undefined && x.text === text) }
            function at(item, x, y) { return item.mapToItem(all, x, y) }
            function picked() { return song.project.tracks[song.picked].name }
            function track(n) { return song.project.tracks.find(t => t.name === n) }
            function go() {
                const out = {}
                const t = (id, n) => ({ id: id, kind: "synth", name: n, volume: 0.6, pan: 0, notes: [] })
                song.open({ tracks: [t(1, "A"), t(2, "B")] }, "/nonexistent/x.studio")
                song.pick(0)
                wait(200)
                // B's Volume dragged up
                const vol = knob("B", "Volume"), p = at(vol, vol.width / 2, vol.height / 2)
                mousePress(all, p.x, p.y); mouseMove(all, p.x, p.y - 20); mouseMove(all, p.x, p.y - 40)
                mouseRelease(all, p.x, p.y - 40); wait(50)
                out.drag = [picked(), track("B").volume > 0.6]
                // B's Pan turned by the wheel
                const pan = knob("B", "Pan"), q = at(pan, pan.width / 2, pan.height / 2)
                mouseWheel(all, q.x, q.y, 0, 120); wait(50)
                out.wheel = [picked(), track("B").pan > 0]
                // B's Mute and Solo clicked
                const m = chip("B", "Mute"), mp = at(m, m.width / 2, m.height / 2)
                mouseClick(all, mp.x, mp.y); wait(50)
                out.mute = [picked(), !!track("B").mute]
                const s = chip("B", "Solo"), sp = at(s, s.width / 2, s.height / 2)
                mouseClick(all, sp.x, sp.y); wait(50)
                out.solo = [picked(), !!track("B").solo]
                // A keyboard's knobs 1 and 2 turn the picked A's Volume and Pan, and leave it picked
                rec.midi({ type: "cc", ch: 15, cc: 21, value: 50, knob: 0 }); rec.midi({ type: "cc", ch: 15, cc: 21, value: 90, knob: 0 })
                rec.flushKnobs(); wait(50)
                out.keyboard = [picked(), track("A").volume !== 0.6]
                // B's name picks it, and an empty spot low in A's column picks A
                const b = column("B"), bp = at(b, 30, 16)
                mouseClick(all, bp.x, bp.y); wait(50)
                out.name = picked()
                const a = column("A"), ap = at(a, a.width / 2, a.height - 12)
                mouseClick(all, ap.x, ap.y); wait(50)
                out.empty = picked()
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class MixerPick(unittest.TestCase):
    def test_controls_leave_the_pick(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name in ("kit", "qmldir"):
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=40)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(found, log[-3000:])
        self.assertEqual(json.loads(found.group(1)), {
            "drag": ["A", True],
            "wheel": ["A", True],
            "mute": ["A", True],
            "solo": ["A", True],
            "keyboard": ["A", True],
            "name": "B",
            "empty": "A",
        })
        self.assertNotRegex(log, r"binding loop|TypeError|ReferenceError")


if __name__ == "__main__":
    unittest.main()
