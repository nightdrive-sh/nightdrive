#!/usr/bin/env python3
"""The keys among Background's pictures (#5900): they move in the grid as it is drawn, and ← in its first column goes back
to the page, where it went on to the end of the row above."""
# verify-scans: config/settings/shell.qml config/settings/WallGrid.qml config/quickshell/kit/AppKeys.qml
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from moved_test import Window, appkeys, appkeys_case  # noqa: E402

THREE, TWO = 960, 720       # the window's widths where the pictures are three and two to a row


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Grid(unittest.TestCase):
    """Four tiles: Add…, mine, dunes and nightdrive, which is in use and so picked first."""
    def opened(self, width):
        w = Window(self)
        w.app.resize(width)
        w.go("appearance", "background")
        w.app.press("Return")
        self.assertTrue(w.app.until(lambda s: len(s["rows"]) == 4 and "nightdrive" in w.picked(s)), w.app.state())
        w.app.press("Home")
        return w

    def walk(self, w, steps):
        for key, want in steps:
            s = w.app.press(key)
            self.assertEqual((len(s["rows"]), appkeys_case.row_pick(s)), (4, want), key)

    def goes_back(self, w, key):
        s = w.app.press(key)
        self.assertIn("Background", w.picked(s), key)
        self.assertFalse(appkeys_case.in_sidebar(s))
        # There it is the page's own ← again: to the sidebar
        self.assertTrue(appkeys_case.in_sidebar(w.app.press(key)))

    def test_three_to_a_row(self):
        w = self.opened(THREE)
        self.walk(w, [("Right", 1), ("Right", 2), ("Right", 2), ("Left", 1), ("Left", 0),
                      ("Down", 3), ("Right", 3), ("Up", 0), ("l", 1), ("j", 3), ("k", 0), ("Down", 3)])
        self.goes_back(w, "Left")       # from the second row, where it went to the first one's end

    def test_two_to_a_row(self):
        w = self.opened(TWO)
        self.walk(w, [("l", 1), ("l", 1), ("j", 3), ("l", 3), ("h", 2), ("k", 0), ("Down", 2)])
        self.goes_back(w, "h")

    def test_from_the_first_picture(self):
        self.goes_back(self.opened(THREE), "Left")


if __name__ == "__main__":
    unittest.main()
