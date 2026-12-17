#!/usr/bin/env python3
"""The bottom panel's Volume and Pan sliders (TrackLevel.qml) show a Launchkey knob turned with Capture MIDI held that
hasn't caught the value yet (#5368): a ring on the groove where the knob is, as a knob's ghost ring, gone once it
catches; the picture to look at with STUDIO_SHOT=FILE.

Song.qml, Recorder.qml and TrackLevel.qml run in Quickshell offscreen with a stub engine.

    .github/ci/check.py --test plugins/studio/app/track_level_ghost_test.py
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
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 420; implicitHeight: 40
        color: look.bg
        AppLook { id: look }
        QtObject { id: eng; property bool playing: false; function send(o) {} }
        Song { id: song; engine: eng }
        Recorder { id: rec; song: song; engine: eng }
        TrackLevel { id: lv; c: look; track: song.track; ghosts: rec.ghosts; x: 10 }
        property var out: ({})
        function mix(n, v) { rec.midi({ type: "mix", ch: 15, cc: 21 + n, value: v, knob: n }); rec.flushKnobs() }
        function ring(label) {
            const find = (it) => {
                if (it.objectName === "level:" + label) return it
                for (const ch of it.children) { const f = find(ch); if (f) return f }
                return null
            }
            const g = find(lv)
            for (const ch of g.children) if (ch.objectName === "ghost") return ch
            return null
        }
        Timer {
            id: tick
            interval: 300; running: true
            onTriggered: {
                song.open({ tracks: [{ id: 31, kind: "synth", synth: {}, volume: 0.6, pan: 0, notes: [] }] }, "/nonexistent/x.studio")
                // Volume at 0.6 (63.5 of 127): knob 1 far below waits, its ring on the groove's left
                win.mix(0, 20)
                const r = win.ring("Volume")
                win.out.shown = r.visible
                win.out.left = r.x + r.width / 2 < r.parent.width * 0.3
                win.out.pan = win.ring("Pan").visible
                if (Quickshell.env("STUDIO_SHOT")) {
                    lv.grabToImage(img => { img.saveToFile(Quickshell.env("STUDIO_SHOT")); tick.next() })
                } else tick.next()
            }
            function next() {
                // Turned to the value: caught, the ring gone and the slider follows
                win.mix(0, 63); win.mix(0, 100)
                win.out.caught = !win.ring("Volume").visible
                win.out.vol = Math.round(song.project.tracks[0].volume / 1.2 * 127)
                console.warn("RESULT " + JSON.stringify(win.out))
                Qt.exit(0)
            }
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class TrackLevelGhost(unittest.TestCase):
    def test_uncaught_knob_rings_the_groove(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name == "kit":
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            (Path(tmp) / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(Path(tmp) / "shell.qml")], env=env, capture_output=True, text=True,
                               timeout=30)
        m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
        self.assertIsNotNone(m, (p.stdout + p.stderr)[-3000:])
        self.assertEqual(json.loads(m.group(1)),
                         {"shown": True, "left": True, "pan": False, "caught": True, "vol": 100})


if __name__ == "__main__":
    unittest.main()
