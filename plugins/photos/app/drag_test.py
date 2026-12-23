#!/usr/bin/env python3
"""Photos dragged onto the sidebar (#5746), and marked with the mouse: the files are where they should be on the disk."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import windowcase  # noqa: E402
from windowcase import CTRL, LEFT, RIGHT, SHIFT  # noqa: E402


class Drag(windowcase.Window):
    def test_dragged_onto_the_sidebar(self):
        self.drag(self.spot("tile", "a.jpg"), "Trip")
        s = self.until(lambda s: s["file"] == "Trip/a.jpg")     # the same photo is picked in its new place
        self.has("Trip/a.jpg", without=("a.jpg",))
        self.assertEqual(s["toast"], "1 photo moved to Trip")
        self.app.press("ctrl+z")
        self.until(lambda s: s["file"] == "a.jpg")
        self.has()
        # The marked ones go together, and to the Trash
        self.click("b.jpg", mods=CTRL), self.click("e.jpg", mods=SHIFT)
        self.assertEqual(self.state()["marks"], 4)
        self.click("Trip/In/d.jpg", mods=CTRL)
        self.drag(self.spot("tile", "e.jpg"), "/trash")
        self.until(lambda s: s["trash"] == 3 and s["count"] == 3)
        self.assertEqual([f for f in self.disk() if "/" not in f], ["a.jpg"])
        self.app.press("ctrl+z")
        self.until(lambda s: s["count"] == 6)
        # Nowhere, onto Screenshots or its own folder: nothing happens
        for view in (None, "Screenshots", ""):
            self.drag(self.spot("tile", "a.jpg"), view)
        self.has()

    def test_a_wallpaper(self):
        self.drag(self.spot("tile", "a.jpg"), "Wallpapers")
        self.until(lambda s: "copied to Wallpapers" in s["toast"])
        self.has("Wallpapers/a.jpg")
        self.until(lambda s: s["count"] == 6)

    def test_dragged_where_the_sidebar_is_away(self):
        self.app.resize(560)
        self.drag(self.spot("tile", "a.jpg"), "Trip")
        self.until(lambda s: s["file"] == "Trip/a.jpg")
        self.app.resize(1200)
        self.app.call("photos", "open", "b.jpg")
        self.until(lambda s: s["open"] == "b.jpg")
        time.sleep(0.5)
        self.drag((700, 400), "Trip")
        s = self.until(lambda s: s["open"] == "Trip/b.jpg")     # still open, in its new place
        self.has("Trip/a.jpg", "Trip/b.jpg", without=("a.jpg", "b.jpg"))
        # Deleted while open: the next one shows
        self.app.press("d")
        self.until(lambda s: s["open"] == "Trip/c.jpg" and s["count"] == 5)

    def test_the_photo_pressed_is_the_one_moved(self):
        x, y = self.spot("tile", "b.jpg")
        self.app.call("mouse", "press", x, y, LEFT, 0)
        self.add("new.jpg", 10)
        self.until(lambda s: s["count"] == 7)
        self.app.call("mouse", "move", x + 20, y)
        self.assertEqual(self.state()["dragged"], 1)
        x, y = self.spot("row", "Trip")
        self.app.call("mouse", "move", x, y)
        self.app.call("mouse", "release", x, y, LEFT, 0)
        self.until(lambda s: s["file"] == "Trip/b.jpg" and s["dragged"] == 0)
        self.has("new.jpg", "Trip/b.jpg", without=("b.jpg",))

    def test_a_drag_cut_short_moves_nothing(self):
        self.app.call("photos", "open", "a.jpg")
        self.until(lambda s: s["open"] == "a.jpg")
        time.sleep(0.5)
        self.app.call("mouse", "press", 700, 400, LEFT, 0)
        self.app.call("mouse", "move", 720, 405)
        self.app.call("mouse", "move", *self.spot("row", "Trip"))
        self.assertEqual(self.state()["dragged"], 1)
        self.app.press("Escape")                                # the photo closes under the pointer
        self.until(lambda s: not s["open"] and s["dragged"] == 0)
        time.sleep(0.5)
        self.has()

    def test_the_other_button_leaves_no_drag_hanging(self):
        """QtTest's right press says the left one is up, so here the drag ends; with a real mouse it goes on"""
        x, y = self.spot("tile", "b.jpg")
        self.app.call("mouse", "press", x, y, LEFT, 0)
        self.app.call("mouse", "move", x + 20, y)
        self.assertEqual(self.state()["dragged"], 1)
        for button in (RIGHT, LEFT):
            if button == RIGHT:
                self.app.call("mouse", "press", x + 20, y, button, 0)
            self.app.call("mouse", "release", x + 20, y, button, 0)
        self.assertEqual(self.state()["dragged"], 0)
        self.has()


if __name__ == "__main__":
    unittest.main()
