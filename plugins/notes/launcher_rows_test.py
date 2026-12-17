#!/usr/bin/env python3
"""A note found in the launcher is an ordinary row that Enter and a click open (#5347): its rows had kind "note", the
launcher's own kind for a line of help, so every note (a title-only one as well as one with a body) was drawn low and
dimmed, couldn't be selected, and a click did nothing.

NotesLevels.qml runs in Quickshell (offscreen) with the real `notes list` over a made-up ~/Notes in a throwaway HOME;
`notes show` is a stand-in that writes down what it was asked to open. The kinds the launcher draws and treats as
lines rather than rows are read from Launcher.qml and LauncherRow.qml, so a new one there is checked too."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QS = HERE.parent.parent / "config/quickshell"

# list goes to the real notes.py; show only writes down the note it was asked for
NOTES_BIN = """#!/bin/sh
case "$1" in
  list) exec python3 "%(lib)s/notes.py" "$@" ;;
  show) printf '%%s\\n' "$2" >> "$HOME/shown" ;;
esac
"""

RUNNER = """
import QtQuick
import Quickshell
ShellRoot {
    NotesLevels {
        id: lv
        launcher: QtObject { property var prefs: ({ notes: true }); property bool open: true }
    }
    Component.onCompleted: lv.opened()
    Timer {
        running: true; interval: 2500
        onTriggered: {
            const rows = lv.rootRows().map(x => x.item)
            console.warn("STEP rows " + JSON.stringify(rows))
            for (const r of rows) if (r.from === "Notes" && r.id) console.warn("STEP activate " + JSON.stringify([r.id, lv.activate(r)]))
            done.running = true
        }
    }
    Timer { id: done; interval: 1500; onTriggered: Qt.quit() }
}
"""


def fixed_kinds():
    """The kinds the launcher draws as a header, a line of help or a quote, or without an icon: not a note's row."""
    lines = [l for l in (QS / "Launcher.qml").read_text().splitlines() if "function fixedRow" in l]
    lines += [l for l in (QS / "LauncherRow.qml").read_text().splitlines()
              if re.search(r"property bool (isHeader|isNote|isQuote|noIcon):", l)]
    kinds = {k for l in lines for k in re.findall(r'kind === "(\w+)"', l)}
    assert {"header", "note", "quote"} <= kinds, kinds      # the parse still finds them
    return kinds


def run():
    with tempfile.TemporaryDirectory() as tmp:
        home, shell = Path(tmp) / "home", Path(tmp) / "shell"
        (home / "Notes/Työ").mkdir(parents=True)
        (shell / "bin").mkdir(parents=True)
        (home / "Notes/Testi.md").write_text("# Testi\n")                        # a title and nothing more
        (home / "Notes/Työ/Testilista.md").write_text("# Testilista\n\nMaitoa\n")  # one with a body, in a folder
        shutil.copy(HERE / "NotesLevels.qml", shell)
        shutil.copy(QS / "Sh.qml", shell)
        notes = shell / "bin/notes"
        notes.write_text(NOTES_BIN % {"lib": HERE / "lib"})
        notes.chmod(0o755)
        (shell / "shell.qml").write_text(RUNNER)
        env = {k: v for k, v in os.environ.items()
               if k == "XDG_RUNTIME_DIR" or not k.startswith(("XDG_", "WAYLAND_", "HYPRLAND_", "DBUS_"))}
        env.update(HOME=str(home), QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
        out = subprocess.run(["qs", "-p", str(shell / "shell.qml")], env=env, capture_output=True, text=True, timeout=60)
        steps = {"activate": []}
        for line in (out.stdout + out.stderr).splitlines():
            if "STEP " in line:
                what, _, values = line.split("STEP ", 1)[1].partition(" ")
                if what == "activate":
                    steps["activate"].append(json.loads(values))
                else:
                    steps[what] = json.loads(values)
        if "rows" not in steps:
            raise AssertionError("NotesLevels didn't run:\n" + out.stdout + out.stderr)
        shown = home / "shown"
        for _ in range(20):                       # execDetached: the stand-in may write a moment later
            if shown.exists() and len(shown.read_text().splitlines()) >= 2:
                break
            time.sleep(0.1)
        steps["shown"] = shown.read_text().splitlines() if shown.exists() else []
        return steps


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class NoteRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.steps = run()
        cls.notes = {r["name"]: r for r in cls.steps["rows"] if r.get("id")}

    def test_both_notes_are_found(self):
        self.assertEqual(sorted(self.notes), ["Testi", "Testilista"])
        self.assertEqual(self.notes["Testilista"].get("summary"), "Työ")

    def test_a_notes_row_is_an_ordinary_row(self):
        fixed = fixed_kinds()
        for name in ("Testi", "Testilista"):            # the title-only note too
            with self.subTest(name):
                self.assertNotIn(self.notes[name]["kind"], fixed)
                self.assertEqual(self.notes[name]["glyph"], "file-text")

    def test_enter_and_a_click_open_it_in_notes(self):
        self.assertEqual(sorted(self.steps["activate"]), [["Testi.md", True], ["Työ/Testilista.md", True]])
        self.assertEqual(sorted(self.steps["shown"]), ["Testi.md", "Työ/Testilista.md"])


if __name__ == "__main__":
    unittest.main()
