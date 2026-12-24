#!/usr/bin/env python3
"""Settings' search (#5721): it finds a setting by its name, its words or its page, a hit opens its page with the row
picked, and `settings NAME`'s IPC does the same. Pressed in the window, offscreen."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/pages/*.json config/quickshell/Rank.js
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "config/settings")]
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402
import testhome  # noqa: E402

@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Search(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = appkeys.App("config/settings", fill=testhome.fill, stubs=testhome.STUBS)
        cls.addClassCleanup(cls.app.close)
        cls.app.until(lambda s: s["rows"])

    def setUp(self):
        self.app.press("Escape", "Escape")

    def find(self, words):
        self.app.press("/", "ctrl+a", "BackSpace")
        return self.app.press(*["Space" if ch == " " else ch for ch in words], quiet=150)

    def names(self, s):
        return [r["text"].split("\n")[0] for r in s["rows"]]

    def picked(self, s):
        at = appkeys_case.row_pick(s)
        return s["rows"][at]["text"] if at >= 0 else ""

    def page(self, s):
        return next((n["label"] for n in s["nav"] if n["selected"]), "")

    def test_finds(self):
        for words, name in (("night", "Night light"),       # its name
                            ("wallpaper", "Background"),    # its words
                            ("fuzzy", "Fuzzy search"),      # a row of each page that has moved
                            ("mute", "Volume"),
                            ("am pm", "Dates and times"),
                            ("icon opacity", "Icon opacity"),
                            ("ssh", "Remote login"),
                            ("region", "Region"),           # a page
                            ("bar opac", "Opacity"),        # its section and name
                            ("bluetoth", "Bluetooth")):     # a typo
            with self.subTest(words=words):
                self.assertIn(name, self.names(self.find(words))[0])

    def test_none(self):
        s = self.find("qqqq")
        self.assertEqual(s["rows"], [])
        self.assertIn("No such setting", s["texts"])

    def test_a_hit_opens_its_page_with_the_row_picked(self):
        self.find("scale")
        s = self.app.press("Return", quiet=150)
        self.assertEqual((self.page(s), s["field"]), ("Displays", False))
        self.assertIn("Scale", self.picked(s))
        self.assertGreater(len(s["rows"]), 3)               # the whole page, not the hits

    def test_the_second_hit(self):
        self.find("sound")
        s = self.app.press("Down", "Down", quiet=150)
        want = self.picked(s)
        s = self.app.press("Return", quiet=150)
        self.assertTrue(want.startswith(self.picked(s)[:6]), (want, self.picked(s)))

    def test_escape_leaves_the_search(self):
        before = self.names(self.app.state())
        self.find("night")
        s = self.app.press("Escape", quiet=150)
        self.assertEqual((self.names(s), s["field"]), (before, False))

    def test_ipc(self):
        self.app.call("settings", "openAt", "system", "computer-name")
        s = self.app.state(200)
        self.assertEqual(self.page(s), "System")
        self.assertIn("Computer name", self.picked(s))
        self.app.call("settings", "openAt", "sound", "")
        s = self.app.state(200)
        self.assertEqual((self.page(s), appkeys_case.row_pick(s)), ("Sound", 0))

    def test_opens_elsewhere(self):
        """An app's own settings: its command, and never the launcher."""
        self.app.call("settings", "openAt", "sound", "app-volumes")
        self.app.press("Return", quiet=300)
        opened = self.app.home / "opened"
        self.app.until(lambda s: opened.exists(), 5)
        self.assertEqual(opened.read_text(), "pavucontrol\n")
        self.assertFalse((self.app.home / "called").exists())

    def test_ipc_before_the_pages_are_read(self):
        # `settings night-light` starting the window: it answers before pages.py has
        slow = "#!/bin/sh\nsleep 1.5\nexec %s \"$@\"\n" % sys.executable
        with appkeys.App("config/settings", fill=testhome.fill, stubs={**testhome.STUBS, "python3": slow}) as app:
            app.call("settings", "openAt", "displays", "night-light")
            s = app.until(lambda s: s["rows"])
            self.assertEqual(self.page(s), "Displays")
            self.assertIn("Night light", self.picked(s))


if __name__ == "__main__":
    unittest.main()
