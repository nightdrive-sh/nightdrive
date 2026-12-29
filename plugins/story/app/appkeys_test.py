#!/usr/bin/env python3
"""The shared keys in Story's window (kit/appkeys_case.py, #5667), on a made-up story of six rows. Its tree is the
sidebar and the list in one, and in the text the letters are typed: the keys are pressed in the tree."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Story(appkeys_case.Case):
    APP, FOLDER = "story", "plugins/story/app"
    PLACES = {"tree": ["j"], "narrow tree": ["j"]}
    GOES = ((["j"], "epi", "Epilogue"), (["g", "g", "j", "h"], "day", "Day 1"))
    SKIP = {k: "the tree marks nothing: ⇧ held moves as without it" for k in ("⇧↑", "⇧↓")}

    def back(self, app, now, base, place):
        # Esc goes from the text and Claude's field to the tree, and from the tree to the text again
        if now["field"]:
            now = app.press("Escape")
        now = now and app.press("Home", "j", *self.PLACES[place])     # a fresh window is on the first text, the second row
        return now if now and self.same(now, base) else None

    @classmethod
    def fill(cls, home, env):
        story = home / "Documents/Stories/Island"
        (story / "Chapter 1").mkdir(parents=True)
        for name in ("Overview", "Chapter 1/Day 1", "Chapter 1/Day 2", "Chapter 2", "Epilogue"):
            (story / (name + ".md")).write_text("# %s\n\nMade up.\n" % name.split("/")[-1])

    def ready(self, s):
        return len(s["nav"]) == 7

    # The first row is the story's name, which opens the stories' menu: not one of the tree's
    def tree(self, s):
        return [n for n in s["nav"] if n["label"] != "Island"]

    def nav(self, s):
        return super().nav({**s, "nav": self.tree(s)})

    def count(self, s):
        return len(self.tree(s))

    def right(self, token, a, b):
        if token == "⌘J" and "Claude" in a["texts"]:
            return "Claude" not in b["texts"]       # a wide window has it beside the text already: it hides
        return super().right(token, *({**s, "nav": self.tree(s)} for s in (a, b)))

    def test_link_while_writing(self):
        self.link_while_writing("tree", "Return")

    def test_tab_on_a_group(self):
        """Tab on a group with no text of its own makes none: only ⏎ does (#5667)."""
        app, was = self.go("tree")
        files = sorted(p.name for p in (app.home / "Documents/Stories/Island").rglob("*"))
        app.press("g", "g")
        for _ in range(self.count(was)):
            s = app.press("Tab", quiet=300)
            if s["field"]:
                app.press("Escape")
            app.press("j")
        self.assertEqual(files, sorted(p.name for p in (app.home / "Documents/Stories/Island").rglob("*")))


if __name__ == "__main__":
    appkeys_case.main()
