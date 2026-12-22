#!/usr/bin/env python3
"""Story's own keys, and where the shared ones stop (#5700), beside appkeys_test.py: the tree's keys must do nothing from
the text, from Claude's field or on a tree out of sight, where they would change files unseen. APPKEYS_ROOT: another
checkout's app (one from before #5700 fails where the key sheet is up: its closing key acted too)."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402

HERE = os.environ.get("APPKEYS_ROOT") or ROOT
ROWS = ["Before", "Chapter 1", "Day 1", "Day 2", "Chapter 2", "Epilogue"]


def fill(home, env):
    story = home / "Documents/Stories/Island"
    (story / "Chapter 1").mkdir(parents=True)
    for name in ("Before", "Chapter 1/Day 1", "Chapter 1/Day 2", "Chapter 2", "Epilogue"):
        (story / (name + ".md")).write_text("# %s\n\nMade up.\n" % name.split("/")[-1])


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    def setUp(self):
        self.app = appkeys.App("plugins/story/app", fill, root=HERE)
        self.addCleanup(self.app.close)
        self.app.until(lambda s: len(s["nav"]) == 7)
        self.app.press("Home")

    def rows(self, s=None):
        return [n["label"] for n in (s or self.app.state())["nav"] if n["label"] != "Island"]

    def on(self, s=None):
        return next((n["label"] for n in (s or self.app.state())["nav"] if n["selected"]), None)

    def files(self):
        return sorted(str(p.relative_to(self.app.home)) for p in (self.app.home / "Documents/Stories/Island").rglob("*.md"))

    def test_fold(self):
        self.assertEqual(self.rows(), ROWS)
        for fold, unfold in (("h", "l"), ("Left", "Right")):
            with self.subTest(fold=fold):
                self.app.press("Home", "j", "j", "j")
                self.assertEqual(self.on(), "Day 2")
                self.assertEqual(self.on(self.app.press(fold)), "Chapter 1")    # to its group, then the group folds
                self.assertEqual(self.rows(self.app.press(fold)), ["Before", "Chapter 1", "Chapter 2", "Epilogue"])
                self.assertEqual(self.rows(self.app.press(unfold)), ROWS)

    def test_text_and_back(self):
        for key in ("Return", "o", "e", "l", "Right", "Escape", "Tab", "shift+Tab"):
            with self.subTest(key=key):
                self.assertTrue(self.app.press(key)["field"])
                s = self.app.press("Escape")
                self.assertEqual((s["field"], self.on(s)), (False, "Before"))

    def test_panels(self):
        for key, panel in (("n", "AppPrompt"), ("a", "AppPrompt"), ("shift+n", "AppPrompt"), ("r", "AppPrompt"), ("F2", "AppPrompt"),
                           ("ctrl+n", "AppPrompt"), ("ctrl+shift+n", "AppPrompt")):
            with self.subTest(key=key):
                self.assertEqual(self.app.press(key)["panels"], [panel])
                s = self.app.press("Escape")
                self.assertEqual((s["panels"], self.on(s)), ([], "Before"))

    def test_stories(self):
        for key in ("s", "ctrl+o"):
            with self.subTest(key=key):
                self.app.press("Home", key)
                self.assertEqual(self.on(self.app.press("Down")), "Before")     # the menu has the keys
                self.app.press("Escape")
                self.assertEqual(self.on(self.app.press("Down")), "Chapter 1")

    def test_move(self):
        self.app.press("End")
        self.app.press("alt+Up")
        self.assertEqual(self.rows(self.app.until(lambda s: self.rows(s)[-1] == "Chapter 2")), ROWS[:4] + ["Epilogue", "Chapter 2"])
        self.app.press("alt+Down")
        self.assertEqual(self.rows(self.app.until(lambda s: self.rows(s) == ROWS)), ROWS)

    def test_trash(self):
        was = self.files()
        for key in ("d", "Delete", "meta+BackSpace"):
            with self.subTest(key=key):
                self.app.press("End", key)
                self.app.until(lambda s: len(self.rows(s)) == 5)
                self.assertEqual(len(self.files()), len(was) - 1)
                self.app.press("ctrl+z")
                self.app.until(lambda s: len(self.rows(s)) == 6)
                self.assertEqual(self.files(), was)

    def test_from_the_text(self):
        was = self.files()
        s = self.app.press("Return")
        self.assertTrue(s["field"])
        for key in ("ctrl+Down", "ctrl+Up", "Tab", "meta+BackSpace", "ctrl+b", "ctrl+?"):
            with self.subTest(key=key):
                s = self.app.press(key)
                self.assertEqual((s["field"], s["sheet"], self.on(s), self.rows(s)), (True, False, "Before", ROWS))
        self.assertEqual(self.files(), was)
        for key in ("F2", "ctrl+n"):
            self.assertEqual(self.app.press(key)["panels"], ["AppPrompt"], key)
            self.app.press("Escape", "Return")

    def test_sheet(self):
        for width in (0, 560):
            if width:
                self.app.resize(width)
            for key in ("ctrl+\\", "ctrl+o", "F2", "Return"):
                with self.subTest(key=key, width=width):
                    self.assertTrue(self.app.press("?")["sheet"])
                    s = self.app.press(key)
                    self.assertEqual((s["sheet"], s["field"], s["panels"], self.on(s)), (False, False, [], "Before"))

    def test_hidden_tree(self):
        was = self.files()
        for way in ("ctrl+b", "ctrl+\\"):
            with self.subTest(way=way):
                self.assertEqual(self.app.press(way)["nav"], [])
                for key in ("d", "Delete", "meta+BackSpace", "j", "n", "r", "s", "Tab", "l", "alt+Down", "End"):
                    s = self.app.press(key)
                    self.assertEqual((s["panels"], s["field"], s["nav"]), ([], False, []), key)
                self.assertTrue(self.app.press("?")["sheet"])
                s = self.app.press("Return")        # closes it, and only that
                self.assertEqual((s["sheet"], s["field"]), (False, False))
                self.assertTrue(self.app.press("Return")["field"])
                self.app.press("Escape")
                s = self.app.state()
                if not s["nav"]:
                    s = self.app.press(way)
                self.assertEqual((self.on(s), self.rows(s)), ("Before", ROWS))
        self.assertEqual(self.files(), was)


if __name__ == "__main__":
    unittest.main()
