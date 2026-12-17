#!/usr/bin/env python3
"""The Mixer page's columns (#5322) outlive an edit: Song.qml makes a new list of tracks on every change, and a column
built again would take the knob being dragged with it (the drag stopped after one step, and its undo step was never
closed). A column shows its track's new value, and an added track gets a column of its own.

MixerPanel.qml runs in Quickshell offscreen, in a copy of the app with its links followed (the kit, the theme).

    .github/ci/check.py --test plugins/studio/app/mixer_panel_test.py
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
        implicitWidth: 1000; implicitHeight: 240
        AppLook { id: look }
        MixerPanel {
            id: mixer
            anchors.fill: parent
            c: look
            tracks: [{ id: 1, name: "A", volume: 0.5, pan: 0, reverb: 0, delay: 0, mute: false, solo: false },
                     { id: 2, name: "B", volume: 0.8, pan: 0, reverb: 0, delay: 0, mute: false, solo: false }]
        }
    }
    property var out: ({})
    property var before: null
    function find(item, name) {
        if (item.objectName === name) return item
        for (let i = 0; i < item.children.length; i++) { const f = find(item.children[i], name); if (f) return f }
        return null
    }
    Timer {
        id: added
        interval: 100
        onTriggered: {
            out.columns = ["A", "B", "C"].map(n => find(mixer, "mixer:" + n) !== null)
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
    Timer {
        id: edited
        interval: 100
        onTriggered: {
            const now = find(mixer, "mixer:A")
            out.same = now !== null && now === before
            out.volume = now ? now.track.volume : -1
            // Another track added: a column of its own (the count changed, so the columns may be built again)
            mixer.tracks = mixer.tracks.concat([{ id: 3, name: "C", volume: 0.8, pan: 0, reverb: 0, delay: 0, mute: false, solo: false }])
            added.start()
        }
    }
    Timer {
        interval: 200; running: true
        onTriggered: {
            before = find(mixer, "mixer:A")
            out.found = before !== null
            // As Song.setTrack does: a new list, a new object for the changed track
            const ts = mixer.tracks.slice()
            ts[0] = Object.assign({}, ts[0], { volume: 0.9 })
            mixer.tracks = ts
            edited.start()
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class MixerPanel(unittest.TestCase):
    def test_columns_outlive_an_edit(self):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d) / "app"
            shutil.copytree(HERE, app, symlinks=False,
                            ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "wordmarks"))
            (app / "shell.qml").write_text(SHELL, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            env.pop("WAYLAND_DISPLAY", None)
            p = subprocess.run([QS, "-p", str(app)], env=env, capture_output=True, text=True, timeout=30)
            m = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
            self.assertIsNotNone(m, p.stdout + p.stderr)
            out = json.loads(m.group(1))
        self.assertTrue(out["found"])
        self.assertTrue(out["same"], "the column was built again")
        self.assertAlmostEqual(out["volume"], 0.9)
        self.assertEqual(out["columns"], [True, True, True])


if __name__ == "__main__":
    unittest.main()
