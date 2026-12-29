#!/usr/bin/env python3
"""The shared keys in Viewer's window (kit/appkeys_case.py, #5667), on a made-up book of six pages. Its rows are pages,
which the probe doesn't read: Viewer's own IPC says the page, the place on it and the text selected."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(Path(__file__).resolve().parent)]
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402
import viewer_test  # noqa: E402

PAGES = 6


@unittest.skipUnless(appkeys.available() and viewer_test.cairo, "needs Quickshell (qs) and pycairo")
class Viewer(appkeys_case.Case):
    APP, FOLDER = "viewer", "plugins/viewer/app"
    PLACES = {"page": ["j"], "narrow page": ["j"]}
    SKIP = {k: "a page marks nothing: ⇧ held scrolls as without it" for k in ("⇧↑", "⇧↓")}

    @classmethod
    def fill(cls, home, env):
        viewer_test.make_book(home / "book.pdf")

    def ready(self, s):
        return "No PDF open" in s["texts"]

    def fresh(self):
        app = super().fresh()
        press = app.press

        def and_viewer(*chords, **how):
            s = press(*chords, **how)
            if s:
                s["viewer"] = json.loads(app.call("viewer", "state") or "{}")
            return s
        app.press = and_viewer
        app.call("viewer", "open", app.home / "book.pdf")
        app.first = app.until(lambda s: s["viewer"].get("pages") == PAGES)
        return app

    def pick(self, s):
        return s["viewer"]["page"] - 1

    def count(self, s):
        return PAGES

    def marked(self, s):
        return PAGES if s["viewer"]["selected"] else 0     # ⌘A: all of the page's text

    def right(self, token, a, b):
        if appkeys_case.OWNER[token] == "move":
            way = 1 if token in "↓j" else -1
            return (b["viewer"]["top"] - a["viewer"]["top"]) * way > 0
        return super().right(token, a, b)


if __name__ == "__main__":
    appkeys_case.main()
