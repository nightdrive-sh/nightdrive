#!/usr/bin/env python3
"""What the keys and menus do to photos in the window (#5746): the files are where they should be on the disk, the window
shows the same, and Undo takes it back."""
import json
import os
import signal
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import windowcase  # noqa: E402
from windowcase import RIGHT  # noqa: E402


class Actions(windowcase.Window):
    def test_to_trash_and_back(self):
        self.app.press("s", "s")
        self.assertEqual(self.state()["marks"], 2)
        self.app.press("d")
        s = self.until(lambda s: s["trash"] == 2)
        self.assertEqual((s["count"], s["file"], s["marks"], s["toast"]), (4, "Trip/c.jpg", 0, "2 photos moved to Trash"))
        self.has(".photos-trash/files/a.jpg", ".photos-trash/files/b.jpg", without=("a.jpg", "b.jpg"))
        self.app.press("ctrl+z")
        self.until(lambda s: s["count"] == 6 and s["trash"] == 0)
        self.has()
        # In the Trash: u puts back, d asks and deletes for good
        self.app.press("Home", "d", "d", "d")           # each key on the next photo, however fast
        self.until(lambda s: s["trash"] == 3 and s["count"] == 3)
        self.app.call("photos", "view", "/trash")
        self.until(lambda s: s["count"] == 3 and s["view"] == "/trash")
        self.assertIn("30 days left", self.app.state()["texts"])
        self.app.press("u")
        self.until(lambda s: s["count"] == 2)
        self.app.press("d")
        time.sleep(0.3)
        self.assertEqual(self.state()["count"], 2)      # asked first
        self.app.press("Escape")
        self.assertEqual(len(self.disk()), len(self.PHOTOS))
        self.app.press("d", "Return")
        self.until(lambda s: s["count"] == 1)
        self.assertEqual(len(self.disk()), len(self.PHOTOS) - 1)
        self.app.press("ctrl+shift+BackSpace", "Return")
        self.until(lambda s: s["count"] == 0 and s["trash"] == 0)
        self.assertEqual(len(self.disk()), len(self.PHOTOS) - 2)
        self.assertEqual(list((self.top / ".photos-trash/info").iterdir()), [])

    def test_a_change_is_read_once(self):
        timeline, folders = self.reads()
        self.app.press("d")                         # its own: as it ends, not again as the watch tells of it
        self.until(lambda s: s["count"] == 5 and s["trash"] == 1)
        self.assertEqual(self.reads(), (timeline + 1, folders + 1))
        self.add("new.jpg", 20)                     # another program's
        self.until(lambda s: s["count"] == 6)
        self.assertGreater(self.reads()[0], timeline + 1)

    def test_a_watch_begun_again_is_followed_by_a_read(self):
        timeline, _ = self.reads()
        self.assertTrue(self.watch)
        for pid in self.watch:                      # thumbnails drawn from here on are told of by nobody
            os.kill(int(pid), signal.SIGKILL)
        end = time.monotonic() + 15
        while self.reads()[0] == timeline:
            self.assertLess(time.monotonic(), end, "nothing read after the watch came back")

    def test_a_folder_that_isnt_there(self):
        self.reads()
        self.app.call("photos", "view", "Gone")     # as one kept over a reload: no change in the folders comes to tell
        self.until(lambda s: s["view"] == "" and s["count"] == 6 and not s["wrong"])

    def test_screenshots_empty(self):
        self.app.press("ctrl+shift+BackSpace")          # nothing on the timeline
        self.app.call("photos", "view", "Screenshots")
        self.until(lambda s: s["view"] == "Screenshots" and s["count"] == 2)
        self.has()
        self.app.press("ctrl+shift+BackSpace")
        self.until(lambda s: s["count"] == 0 and s["trash"] == 2)
        self.has(".photos-trash/files/s1.jpg", ".photos-trash/files/s2.jpg", without=("Screenshots/s1.jpg", "Screenshots/s2.jpg"))
        self.app.press("ctrl+z")
        self.until(lambda s: s["count"] == 2)
        self.has()

    def test_move_by_name(self):
        self.app.press("m", "t", "r", "i", "Return")            # the first that has it
        self.until(lambda s: s["file"] == "Trip/a.jpg")
        self.app.press("ctrl+z")
        self.until(lambda s: s["file"] == "a.jpg")
        self.app.press("m", *"New", "Return")
        self.until(lambda s: s["file"] == "New/a.jpg" and "New" in s["folders"])
        self.assertTrue((self.top / "New").is_dir())
        self.app.press("m", "Escape")
        self.has("New/a.jpg", without=("a.jpg",))

    def test_folders(self):
        self.app.press("n", *"Plans", "Return")
        self.until(lambda s: "Plans" in s["folders"])
        self.assertTrue((self.top / "Plans").is_dir())
        self.app.press("ctrl+shift+n", *"Plans", "Return")
        self.until(lambda s: s["toast"] == "There is already a Plans.")
        # Hidden from its row's menu, and back
        x, y = self.spot("row", "Shots")
        self.app.call("mouse", "press", x, y, RIGHT, 0)
        self.app.call("mouse", "release", x, y, RIGHT, 0)
        self.app.press("Down", "Return")
        self.until(lambda s: s["count"] == 5 and "Shots (hidden)" in s["folders"])
        kept = json.loads((self.app.home / ".config/nightdrive/settings/photos.json").read_text())
        self.assertEqual(kept, {"hidden": ["Shots"]})
        # Undone, it is out of the way of the change before it
        self.app.press("ctrl+z")
        self.until(lambda s: s["count"] == 6 and "Shots" in s["folders"])
        self.app.press("ctrl+z")
        time.sleep(0.5)
        self.assertEqual(self.state()["count"], 6)

    def test_a_finger_on_the_sidebar(self):
        """A tap shows the folder and opens no menu over it; held still, it has the right click's menu and picks nothing"""
        def finger(held):
            at = self.spot("row", "Shots")
            self.app.call("mouse", "finger", *at, "true")
            time.sleep(held)
            self.app.call("mouse", "finger", *at, "false")
        finger(0)
        self.until(lambda s: s["view"] == "Shots" and s["count"] == 1)
        self.assertEqual(self.app.call("mouse", "menuShown"), "false")
        self.app.call("photos", "view", "")
        self.until(lambda s: s["view"] == "" and s["count"] == 6)
        finger(int(self.app.call("mouse", "heldAfter")) / 1000 + 0.3)
        self.assertEqual(self.app.call("mouse", "menuShown"), "true")
        self.assertEqual(self.state()["view"], "")
        self.app.press("Down", "Return")
        self.until(lambda s: s["count"] == 5 and "Shots (hidden)" in s["folders"])

    def test_the_photo_picked_is_followed_through_two_moves(self):
        self.slow("move")
        self.app.ask({"keys": ["m", *"Shots", "Return", "Right", "m", *"Shots", "Return", "Left"], "quiet": 0, "width": 0})
        self.until(lambda s: (self.top / "Shots/b.jpg").exists() and s["file"].startswith("Shots/"))
        self.assertEqual(self.state()["file"], "Shots/a.jpg")

    def test_the_menu_gives_the_keys_back(self):
        self.app.press("shift+F10", "Escape")
        s = self.app.press("s")
        self.assertEqual(self.state()["marks"], 1, s.get("focus"))
        self.click("b.jpg", RIGHT)
        self.app.press("Escape", "o")
        self.until(lambda s: s["open"] == "b.jpg")
        self.app.press("shift+F10", "Escape", "Escape")
        self.until(lambda s: not s["open"])

    def test_a_view_on_its_way(self):
        """The photos in sight are still the last view's: nothing is done to them as if they were the new one's"""
        (self.top / ".photos-trash/files").mkdir(parents=True)
        (self.top / ".photos-trash/info").mkdir()
        (self.top / ".photos-trash/files/a.jpg").write_bytes((self.top / "Shots/x.jpg").read_bytes())
        self.add("new.jpg", 1)
        self.until(lambda s: s["trash"] == 1 and s["count"] == 7)
        self.slow("folder", "trash")
        self.app.call("photos", "view", "Screenshots")
        self.app.ask({"keys": ["ctrl+shift+BackSpace", "d"], "quiet": 0, "width": 0})
        self.until(lambda s: s["count"] == 2)
        self.app.call("photos", "view", "/trash")
        self.app.ask({"keys": ["d", "Return", "ctrl+shift+BackSpace", "Return"], "quiet": 0, "width": 0})
        self.until(lambda s: s["count"] == 1)
        self.has("new.jpg", ".photos-trash/files/a.jpg")

    def test_undo_is_the_last_change_asked_for(self):
        self.app.press("d")
        self.until(lambda s: s["trash"] == 1)
        self.slow("trash")
        self.app.press("d", "ctrl+z")                           # b's is still on its way
        self.until(lambda s: s["count"] == 5 and s["trash"] == 1)
        self.has(".photos-trash/files/a.jpg", without=("a.jpg",))
        self.app.press("ctrl+z")
        self.until(lambda s: s["count"] == 6)
        self.has()
        self.app.press("d", "d", "ctrl+z", "ctrl+z")
        self.until(lambda s: s["count"] == 6 and s["trash"] == 0)
        self.has()

    def test_a_photo_that_comes_leaves_the_folder_picked(self):
        self.app.press("m", "Down", "Down", "Down")             # Shots, Trip, Trip/In, Wallpapers
        self.add("new.jpg", 1)
        self.until(lambda s: s["count"] == 7)
        self.app.press("Return")
        self.until(lambda s: "copied to Wallpapers" in s["toast"])
        self.has("new.jpg", "Wallpapers/a.jpg")

    def test_a_folder_that_starts_with_a_dash(self):
        self.app.press("n", *"-old", "Return")
        self.until(lambda s: "-old" in s["folders"])
        self.app.press("m", *"-old", "Return")
        self.until(lambda s: s["file"] == "-old/a.jpg")
        self.has("-old/a.jpg", without=("a.jpg",))

    def test_what_cant_be_done_is_said(self):
        (self.top / "a.jpg").unlink()
        os.chmod(self.top / "Trip", 0o500)
        self.addCleanup(os.chmod, self.top / "Trip", 0o700)
        self.until(lambda s: s["count"] == 5)
        self.app.call("photos", "view", "Trip")
        self.until(lambda s: s["view"] == "Trip" and s["count"] == 2)
        self.app.press("Home", "d")
        s = self.until(lambda s: "Not done" in s["toast"])
        self.until(lambda s: s["count"] == 2)                   # it is there again
        self.assertIn("c.jpg", s["toast"])


if __name__ == "__main__":
    unittest.main()
