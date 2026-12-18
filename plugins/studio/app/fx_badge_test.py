#!/usr/bin/env python3
"""The effects' count in a badge (#5425, kit's AppBadge): on the bottom panel's Effects tab, filled while that tab shows
and tinted otherwise, none with no effects, centred on the tab's name; and a Mixer column's "2 fx" the same way, filled
on the picked column, its row as high without one so every column's name stays level.

The parts run in Quickshell offscreen, in a copy of the app with its links followed (the kit, the theme).

    .github/ci/check.py --test plugins/studio/app/fx_badge_test.py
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
        implicitWidth: 1000; implicitHeight: 400
        AppLook { id: look }
        PanelTabs { id: tabs; c: look; page: "sound"; count: 2 }
        Row {
            y: 60
            MixerColumn { id: a; c: look; width: 180; height: 300; picked: true
                          track: ({ id: 1, name: "A", volume: 0.5, pan: 0, effects: [{ type: "eq", on: true }, { type: "drive", on: true }] }) }
            MixerColumn { id: b; c: look; width: 180; height: 300
                          track: ({ id: 2, name: "B", volume: 0.5, pan: 0, effects: [] }) }
        }
    }
    property var out: ({})
    function find(item, test) {
        if (test(item)) return item
        for (let i = 0; i < item.children.length; i++) { const f = find(item.children[i], test); if (f) return f }
        return null
    }
    function badgeIn(item) { return find(item, x => x.hasOwnProperty("strong") && x.hasOwnProperty("shown")) }
    function badge(b, label) {
        if (!b) return null
        const r = { shown: b.visible && b.width > 0, text: b.text, strong: b.strong, color: String(b.color) }
        if (label) r.offset = Math.abs((b.y + b.height / 2) - (label.y + label.height / 2))
        return r
    }
    function tabBadge() {
        const tab = find(tabs, x => x.objectName === "tab:Effects")
        return badge(badgeIn(tab), find(tab, x => x.text === "Effects"))
    }
    function nameY(col) { const t = find(col, x => x.text === col.track.name); return t.mapToItem(null, 0, 0).y }
    Timer {
        interval: 200; running: true
        onTriggered: {
            out.sound = tabBadge()
            tabs.page = "effects"
            out.effects = tabBadge()
            tabs.count = 0
            out.none = tabBadge()
            out.mixA = badge(badgeIn(a))
            out.mixB = badge(badgeIn(b))
            out.level = nameY(a) === nameY(b)
            console.warn("RESULT " + JSON.stringify(out))
            Qt.exit(0)
        }
    }
}
'''


@unittest.skipUnless(QS, "needs quickshell (qs)")
class FxBadge(unittest.TestCase):
    def test_badges(self):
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
        sound, effects = out["sound"], out["effects"]
        self.assertTrue(sound["shown"])
        self.assertEqual(sound["text"], "2")
        self.assertFalse(sound["strong"], "tinted while another tab shows")
        self.assertTrue(effects["strong"], "filled while its tab shows")
        self.assertNotEqual(sound["color"], effects["color"])
        self.assertLessEqual(effects["offset"], 1, "centred on the tab's name")
        self.assertFalse(out["none"]["shown"], "no badge without effects")
        self.assertEqual(out["mixA"]["text"], "2 fx")
        self.assertTrue(out["mixA"]["strong"], "filled on the picked column")
        self.assertFalse(out["mixB"]["shown"])
        self.assertTrue(out["level"], "a column's name moved with its badge")


if __name__ == "__main__":
    unittest.main()
