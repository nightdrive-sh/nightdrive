#!/usr/bin/env python3
"""The shared keys in Text's window (kit/appkeys_case.py, #5667): with no file open, and in the second of three made-up
files. In a file every plain key is the text's, so there only the keys with ⌘, Ctrl or ⇧ and Esc are the window's."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Text(appkeys_case.Case):
    APP, FOLDER = "text", "plugins/text/app"
    PLACES = {"start": [], "text": [], "narrow text": []}
    STILL = {**{(place, key): "a character to type" for place in ("text", "narrow text") for key in "n?/"},
             ("start", "⌘F"): "no file to search", ("start", "⌘B"): "its sidebar has no rows yet: nothing to read"}
    SKIP = {"⌘A": "the text's own, and its selection isn't read"}
    FILES = ["one.txt", "two.txt", "three.txt"]

    @classmethod
    def fill(cls, home, env):
        for name in cls.FILES:
            (home / name).write_text("Made up.\nSecond line.\n")

    def ready(self, s):
        return any(t.startswith("Open a file") for t in s["texts"])

    def go(self, place):
        app, s = super().go(place)
        if place != "start":
            for i, name in enumerate(self.FILES, 1):
                app.call("text", "open", app.home / name)
                s = app.until(lambda s: len(s["nav"]) == i or i == 1 and s["field"])
            s = app.press("ctrl+shift+Tab")
        return app, s

    def count(self, s):
        return len(s["nav"])

    def did(self, token, a, b):
        # Typed, or deleted, in the text: the key was the text's, not the window's
        if a["field"] and b and a["focus"] == b["focus"] and a["typed"] != b["typed"] and len(a["nav"]) == len(b["nav"]):
            return "nothing"
        return super().did(token, a, b)


if __name__ == "__main__":
    appkeys_case.main()
