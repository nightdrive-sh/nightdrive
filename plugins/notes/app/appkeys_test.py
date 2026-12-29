#!/usr/bin/env python3
"""The shared keys in Notes' window (kit/appkeys_case.py, #5667), on five made-up notes in three folders, one of them empty."""
import os
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402


@unittest.skipUnless(appkeys.available() and shutil.which("jq"), "needs Quickshell (qs) and jq")
class Notes(appkeys_case.Case):
    APP, FOLDER = "notes", "plugins/notes/app"
    PLACES = {"list": ["j"], "sidebar": ["Tab", "j"], "narrow note": ["j"], "narrow list": ["j", "Escape"]}
    GOES = ((["Tab"], "hom", "Home"), (["Tab", "/", "p"], "wor", "Work"))
    NOTES = ["Plan", "Budget", "Garden", "Paint", "Loose"]       # as the list has them, the newest first

    def anew(self, place):
        # The list once asked for lies over a narrow window's note until one is opened from it
        return ["Home", "j", "l"] if place == "narrow note" else super().anew(place)

    # A narrow window's note has no list beside it: its title says which it is, and the toast that it went
    def pick(self, s):
        shown = [self.NOTES.index(t) for t in s["texts"] if t in self.NOTES]
        return super().pick(s) if s["rows"] or not shown else shown[0]

    def count(self, s):
        if self.side(s):
            return len(s["nav"])        # d takes an empty folder away there
        gone = any(t.endswith("to the trash") for t in s["texts"])
        return len(s["rows"]) or len(self.NOTES) - gone

    @classmethod
    def fill(cls, home, env):
        (home / "Notes/Empty").mkdir(parents=True)
        for i, name in enumerate(("Work/Plan", "Work/Budget", "Home/Garden", "Home/Paint", "Loose")):
            path = home / "Notes" / (name + ".md")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# %s\n\nMade up.\n" % path.stem)
            os.utime(path, (1767260000 - i * 60,) * 2)      # the list's order: the newest first

    def test_go_to_a_note(self):
        """A note outside the folder picked, by its title: every note again, that one open."""
        app = self.fresh()
        app.press("Tab", "2", "ctrl+k", *"loose", "Return")
        s = app.until(lambda s: self.pick(s) == 4)
        self.assertEqual((self.pick(s), self.on_row(s), s["field"]), (4, "All notes", False))

    def test_go_to_a_note_from_the_search(self):
        """The keys leave the field ⌘K was pressed in."""
        app = self.fresh()
        s = app.press("/", "ctrl+k", *"gard", "Return", quiet=300)
        self.assertEqual((self.pick(s), s["field"]), (2, False))

    def test_link_while_writing(self):
        self.link_while_writing("list", "Return")

    def test_from_the_sidebar(self):
        """With the keys in the sidebar, no key acts on what shows beside them (#5667)."""
        app, was = self.go("sidebar")
        for key in ("r", "F2"):
            now = app.press(key, quiet=300)
            self.assertEqual((now["rows"], now["texts"], now["panels"], now["field"], self.side(now)),
                             (was["rows"], was["texts"], was["panels"], was["field"], True), key)


if __name__ == "__main__":
    appkeys_case.main()
