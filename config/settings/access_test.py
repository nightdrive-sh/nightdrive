#!/usr/bin/env python3
"""Claude › Access, Settings' view of what Claude may do (#5723, before it an app of its own: #5706): the grid of areas and
rights, and what 1 to 3 write. In a home of the test's own, whose access file the keys change."""
# verify-scans: config/settings/access/* config/settings/shell.qml config/settings/ViewPane.qml
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(1, str(ROOT / "config/settings"))
import appkeys  # noqa: E402
import testhome  # noqa: E402

RIGHTS = ("Read", "Modify", "Delete")


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    def setUp(self):
        self.app = appkeys.App("config/settings", testhome.fill, testhome.STUBS)
        self.addCleanup(self.app.close)
        self.app.until(lambda s: s["rows"])
        self.open("apps-files")                     # it has all three rights
        self.app.until(lambda s: "AccessView" in s["focus"] and s["lists"][0]["current"] > 0, 15)
        self.row = self.app.state()["lists"][0]["current"]

    def open(self, what=""):
        self.app.call("settings", "openView", "claude", "claude-access", what)

    def column(self, *keys):
        """The column the keys go to: the right whose menu ⏎ opens there, or the details."""
        self.app.press(*keys)
        s = self.app.press("Return")
        self.app.press("Escape")
        self.assertTrue(self.app.running(), keys)
        if "AreaPanel" in s["panels"]:
            return "details"
        return next(t.split(" · ")[1] for t in s["texts"] if t in ["Apps and files · " + r for r in RIGHTS])

    def test_columns(self):
        for right, left in (("Right", "Left"), ("l", "h"), ("shift+Right", "shift+Left")):
            for to in ("Modify", "Delete", "details", "details"):
                self.assertEqual(self.column(right), to, right)
            for to in ("Delete", "Modify", "Read"):
                self.assertEqual(self.column(left), to, left)
        self.assertEqual(self.column("ctrl+l", "ctrl+Right"), "Read")       # the desktop's

    def test_open(self):
        for key in ("Return", "o", "Space", "shift+Space"):
            self.assertIn("Apps and files · Read", self.app.press(key)["texts"], key)
            self.assertNotIn("Apps and files · Read", self.app.press("Escape")["texts"], key)
        self.assertIn("AreaPanel", self.app.press("i")["panels"])
        self.assertEqual(self.app.press("h")["panels"], [])

    def test_choices(self):
        def value():
            path = self.app.home / ".config/nightdrive/claude-access.json"
            return path.read_text() if path.exists() else ""
        self.column("l")
        seen = []
        for key in ("3", "2", "1"):
            self.app.press(key)
            seen.append(value())
        self.assertEqual(len(set(seen)), 3, seen)
        self.assertIn('"no"', seen[0])
        self.assertTrue(json.loads(seen[0]))
        self.app.press("l", "l", "3")       # on the details they choose nothing
        self.assertEqual(value(), seen[-1])

    def test_rows(self):
        # Up and down from the picked area, ⇧ or not
        for down, up in (("j", "k"), ("Down", "Up"), ("shift+Down", "shift+Up")):
            self.assertEqual(self.app.press(down)["lists"][0]["current"], self.row + 1, down)
            self.assertEqual(self.app.press(up)["lists"][0]["current"], self.row, up)
        self.assertEqual(self.app.press("ctrl+j")["lists"][0]["current"], self.row)

    def test_sheet_up(self):
        # The key that closes the sheet does nothing else, as in the rest of Settings
        self.assertTrue(self.app.press("?")["sheet"])
        s = self.app.press("j")
        self.assertFalse(s["sheet"])
        self.assertEqual(s["lists"][0]["current"], self.row)

    def test_quit_over_details(self):
        self.app.press("i")
        self.app.press("ctrl+q")
        self.assertFalse(self.app.running())

    def test_level(self):
        """⌘1 to ⌘3, over a choice of one's own only after a yes."""
        path = self.app.home / ".config/nightdrive/claude-access.json"
        self.app.press("3")
        s = self.app.press("ctrl+1")
        self.assertIn("Use Strict?", s["texts"])
        self.app.press("Escape")
        self.assertNotIn('"strict"', path.read_text())
        self.app.press("ctrl+1", "Return")
        self.app.until(lambda _: '"strict"' in path.read_text(), 10)
        self.assertIn('"strict"', path.read_text())

    def test_back(self):
        for key in ("Escape", "h", "Left"):
            self.open()
            self.app.until(lambda s: "AccessView" in s["focus"] and s["lists"][0]["count"])
            s = self.app.press(key)
            self.assertNotIn("AccessView", s["focus"], key)
            self.assertIn("Claude", s["texts"], key)

    def test_a_choice_outlives_the_view(self):
        path = self.app.home / ".config/nightdrive/claude-access.json"
        self.app.press("3", "l", "3", "l", "3", "Escape")       # left with the first still being written
        self.app.until(lambda _: path.exists() and path.read_text().count('"no"') == 3, 10)
        self.assertEqual(path.read_text().count('"no"'), 3)

    def test_opened_at_details(self):
        self.open("apps-files details")
        s = self.app.until(lambda s: s["panels"])
        self.assertIn("AreaPanel", s["panels"])
        # Another page asked for over the panel: its keys work
        self.app.call("settings", "openAt", "sound", "volume")
        self.assertEqual(self.app.state(200)["panels"], [])
        s = self.app.press("j")
        self.assertEqual(s["lists"][0]["current"], 1)


if __name__ == "__main__":
    unittest.main()
