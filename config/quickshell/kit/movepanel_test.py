#!/usr/bin/env python3
"""The Move panel (AppMovePanel.qml, #5837): where the highlight starts, a name typed, a new folder, and the folders changing
under it, after which ⏎ never moves to one that wasn't picked."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import appkeys  # noqa: E402

FOLDER = "config/quickshell/kit-example"
# F2 and F10 take the first folder away and add one before the others, as a read of the library would
SHELL = """import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 800; implicitHeight: 600
        AppTestKeys {}
        AppLook { id: c }
        property var folders: ["Top", "Old Trip", "Trip", "Zoo"]
        property string went: "none"
        Shortcut { sequence: "F1"; onActivated: { win.went = "none"; win.folders = ["Top", "Old Trip", "Trip", "Zoo"]
            panel.begin(o => win.went = o.path + (o.made ? "+" : "")) } }
        Shortcut { sequence: "F2"; onActivated: win.folders = win.folders.filter(f => f !== "Old Trip") }
        Shortcut { sequence: "F10"; onActivated: win.folders = ["Aa"].concat(win.folders) }
        Item { id: behind; anchors.fill: parent; Text { text: "went:" + win.went } }
        AppMovePanel {
            id: panel
            anchors.fill: parent
            c: c; behind: behind
            heading: "Move it to"
            rows: t => win.folders.filter(f => f.toLowerCase().includes(t)).map(f => ({ path: f, label: f, glyph: "folder", here: f === "Top" }))
            taken: t => win.folders.some(f => f.toLowerCase() === t)
        }
        Text { text: "at:" + panel.current }
    }
}
"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class MovePanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = appkeys.App(FOLDER, stand_ins={FOLDER + "/shell.qml": SHELL})
        cls.addClassCleanup(cls.app.close)
        cls.app.state(200)

    def went(self, *keys):
        texts = self.app.press("F1", *keys)["texts"]
        return next(t[5:] for t in texts if t.startswith("went:"))

    def test_starts_past_where_it_is(self):
        self.assertEqual(self.went("Return"), "Old Trip")
        self.assertEqual(self.went("Up", "Return"), "Top")
        self.assertEqual(self.went(*["Down"] * 9, "Return"), "Zoo")

    def test_typed(self):
        self.assertEqual(self.went(*"trip", "Return"), "Trip")          # the one so named, before the first that has it
        self.assertEqual(self.went(*"tri", "Return"), "Old Trip")
        self.assertEqual(self.went(*"tri", *["Down"] * 9, "Return"), "tri+")
        self.assertEqual(self.went(*"new", "Return"), "new+")

    def test_escape_moves_nothing(self):
        self.assertEqual(self.went("Escape", "Return"), "none")

    def test_the_folders_change_under_it(self):
        self.assertEqual(self.went("Down", "F10", "Return"), "Trip")     # still that one
        self.assertEqual(self.went("F2", "Return"), "none")             # it has gone: none is picked
        self.assertEqual(self.went("F2", "Down", "Return"), "Top")


if __name__ == "__main__":
    unittest.main(verbosity=2)
