#!/usr/bin/env python3
"""AppSegments' glyphs beside the words and equal parts of a given width (#6007):
`.github/ci/check.py --test config/quickshell/kit/segments_test.py`.

In Quickshell offscreen: the parts fill the frame equally, a width too small for both takes the glyphs and not the words,
and a switch that asks for neither is as wide as its words, with no glyph."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

SHELL = r'''
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 600; implicitHeight: 200
        AppLook { id: look }
        component Way: AppSegments {
            c: look
            options: [{ label: "Car", glyph: "car" }, { label: "Bike", glyph: "bike" }, { label: "On foot", glyph: "footprints" }]
        }
        Column {
            Way { id: plain }
            Way { id: own; glyphs: true; fills: true }
            Way { id: wide; glyphs: true; fills: true; width: 400 }
            Way { id: narrow; glyphs: true; fills: true; width: Math.ceil(3 * (widest + 11)) }
        }
        // The parts are the items over a row of two texts, the glyph and the word
        function parts(item) {
            let found = []
            for (const child of item.children) {
                const texts = child.modelData ? find(child) : null
                found = found.concat(texts ? [{ width: child.width, shown: texts.filter(t => t.visible).length, word: texts[1].visible }] : parts(child))
            }
            return found
        }
        function find(part) {
            for (const child of part.children) {
                const texts = Array.from(child.children).filter(t => t.text !== undefined)
                if (texts.length === 2) return texts
            }
            return null
        }
        Timer {
            running: true; interval: 500
            onTriggered: {
                const said = {}
                for (const [name, s] of [["plain", plain], ["own", own], ["wide", wide], ["narrow", narrow]]) said[name] = { width: s.width, parts: win.parts(s) }
                console.warn("RESULT" + JSON.stringify(said))
                Qt.quit()
            }
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Segments(unittest.TestCase):
    def test_glyphs_and_equal_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name in ("kit", "Theme.qml", "Icons.qml", "TouchScroll.qml"):     # as an app links them
                (d / name).symlink_to(HERE.parent / name)
            (d / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(d)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        self.assertIn("RESULT", log)
        self.assertEqual([line for line in log.splitlines() if "AppSegments.qml" in line], [], "no binding loop")
        said = json.JSONDecoder().raw_decode(log.split("RESULT", 1)[1])[0]
        shown = {name: [p["shown"] for p in s["parts"]] for name, s in said.items()}
        self.assertEqual(shown, {"plain": [1] * 3, "own": [2] * 3, "wide": [2] * 3, "narrow": [1] * 3})
        self.assertTrue(all(p["word"] for s in said.values() for p in s["parts"]), "the words stay")
        for name in ("own", "wide", "narrow"):
            widths = [p["width"] for p in said[name]["parts"]]
            self.assertLessEqual(max(widths) - min(widths), 1, name)
        for name, s in said.items():
            self.assertAlmostEqual(sum(p["width"] for p in s["parts"]), s["width"] - 2, places=3, msg=name)
        self.assertEqual(said["wide"]["width"], 400)


if __name__ == "__main__":
    unittest.main()
