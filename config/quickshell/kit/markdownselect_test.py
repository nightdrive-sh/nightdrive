#!/usr/bin/env python3
"""The kit's MarkdownEditor keeps its lines still under a selection (#5004): a blank line between paragraphs takes room
only with the cursor on it, and the cursor is a selection's moving end, so a selection dragged up and down over a note
opened and closed its blank lines and the text jumped under the mouse. Now the lines are drawn as they were while text
is selected, and the cursor's line is drawn anew once the selection ends.

The drag is the TextEdit's own moveCursorSelection, as a mouse drag or shift+↓ moves it, in Quickshell offscreen and a
config of its own, as markdowneditor_test.py runs the editor."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUICKSHELL = HERE.parent

TEXT = "First paragraph\n\nSecond paragraph\n\n\nThird paragraph\n\n```\ncode\n```\n\nLast"

SHELL = r'''
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 600; implicitHeight: 600
        AppLook { id: look }
        MarkdownEditor { id: ed; anchors.fill: parent; c: look }
        // The first character of each non-blank line: these must not move while a selection is dragged
        function words() {
            const out = [], t = ed.text
            let p = 0
            for (const line of t.split("\n")) {
                if (line.trim()) out.push(Math.round(ed.rectAt(p).y))
                p += line.length + 1
            }
            return out
        }
        Timer {
            id: go; interval: 100
            onTriggered: {
                const area = ed.doc.area, n = ed.text.length, log = { frames: [] }
                // Pressed in the first paragraph, dragged down to the end, back up to the start and down again: every
                // place on the way, as a slow drag passes them
                area.forceActiveFocus()
                area.cursorPosition = 3
                log.before = w.words()
                const path = []
                for (let p = 3; p <= n; p++) path.push(p)
                for (let p = n; p >= 0; p--) path.push(p)
                for (let p = 0; p <= n; p += 2) path.push(p)
                for (const p of path) {
                    area.moveCursorSelection(p, TextEdit.SelectCharacters)
                    log.frames.push(w.words())
                }
                log.selected = area.selectedText.length
                // The selection ended on a blank line (a click there): its room comes back
                const blank = ed.text.indexOf("\n\n") + 1
                area.cursorPosition = blank
                log.blankLine = Math.round(ed.rectAt(blank + 1).y - ed.rectAt(blank).y)
                log.text = ed.text
                console.warn("RESULT " + JSON.stringify(log))
                Qt.quit()
            }
        }
        Component.onCompleted: { ed.load("a.md", %(text)s, 3); go.start() }
        Timer { running: true; interval: 15000; onTriggered: { console.warn("RESULT {}"); Qt.quit() } }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class SelectionDrag(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            app.mkdir()
            (app / "kit").symlink_to(HERE)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml"):
                (app / name).symlink_to(QUICKSHELL / name)
            (app / "shell.qml").write_text(SHELL % {"text": json.dumps(TEXT)})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found or found.group(1) == "{}":
            raise AssertionError("MarkdownEditor didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_the_lines_stay_where_they_were_while_dragging(self):
        moved = [i for i, f in enumerate(self.out["frames"]) if f != self.out["before"]]
        self.assertEqual(moved, [], f"lines moved in {len(moved)} of {len(self.out['frames'])} steps")

    def test_the_drag_selected_and_left_the_text_alone(self):
        self.assertGreater(self.out["selected"], 0)
        self.assertEqual(self.out["text"], TEXT)

    def test_a_blank_line_opens_once_the_cursor_is_on_it_again(self):
        # Its line's room (well over the 0.1pt a blank line elsewhere takes) once the selection has ended there
        self.assertGreater(self.out["blankLine"], 10)


if __name__ == "__main__":
    unittest.main()
