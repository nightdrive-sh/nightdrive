#!/usr/bin/env python3
"""What Text's keys do where a file differs from a list (#5702), beside appkeys_test.py: in a file only to read a plain key
does nothing, with the key sheet up the keys go on working, and under a question none makes or finds a thing."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402

FIND = "Find in the file"


def fill(home, env):
    for name in ("one.txt", "two.txt"):
        (home / name).write_text("Made up.\n")
    (home / "read.txt").write_text("Only to read.\n")
    (home / "read.txt").chmod(0o444)


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class FileKeys(unittest.TestCase):
    def app(self, *files):
        app = appkeys.App("plugins/text/app", fill)
        self.addCleanup(app.close)
        for i, name in enumerate(files, 1):
            app.call("text", "open", app.home / name)
            app.until(lambda s: len(s["nav"]) == i if i > 1 else not self.start(s))
        return app

    def start(self, s):
        return any(t.startswith("Open a file") for t in s["texts"])

    def test_start_screen(self):
        app = self.app()
        for key in ("ctrl+f", "/", "alt+n", "j", "Tab", "Escape", "ctrl+a"):
            s = app.press(key)
            self.assertTrue(self.start(s), key)
            self.assertNotIn(FIND, s["texts"], key)
        self.assertTrue(app.press("?")["sheet"])
        s = app.press("n")
        self.assertFalse(s["sheet"])
        self.assertFalse(self.start(s), "n closes the sheet and makes a file")

    def test_start_screen_shift_n(self):
        self.assertFalse(self.start(self.app().press("N")))

    def test_only_to_read(self):
        app = self.app("one.txt", "read.txt")
        before = app.state()
        self.assertFalse(before["field"], "the file can be written in (run as root?)")
        for key in ("n", "N", "/", "?", "j", "d", "Tab", "Escape", "ctrl+Up", "ctrl+Down"):
            self.assertEqual(app.press(key), before, key)
        self.assertIn(FIND, app.press("ctrl+f")["texts"])
        app.press("Escape")
        self.assertEqual(len(app.press("ctrl+n")["nav"]), 3)

    def test_sheet_up_in_a_file(self):
        app = self.app("one.txt", "two.txt")
        self.assertTrue(app.press("ctrl+?")["sheet"])
        s = app.press("ctrl+n")
        self.assertEqual((s["sheet"], len(s["nav"])), (True, 3))
        self.assertEqual(app.press("meta+b")["nav"], [])
        self.assertIn(FIND, app.press("meta+f")["texts"])
        self.assertFalse(app.press("ctrl+?")["sheet"])

    def test_question_up(self):
        app = self.app("one.txt", "two.txt")
        app.press("x")
        asked = app.press("ctrl+shift+w")
        self.assertTrue(asked["panels"])
        for key in ("ctrl+n", "ctrl+f", "n"):
            self.assertEqual(app.press(key), asked, key)
        s = app.press("Escape")
        self.assertEqual((s["panels"], len(s["nav"]), s["field"]), ([], 2, True))


if __name__ == "__main__":
    unittest.main()
