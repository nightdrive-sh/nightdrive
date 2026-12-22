#!/usr/bin/env python3
"""The shared keys in Reader's window (kit/appkeys_case.py, #5667), on eight made-up feeds of a story each. The front
page's cards aren't the kit's rows: Reader's own IPC says the story and the page."""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(Path(__file__).resolve().parent)]
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402
import feedspage_test  # noqa: E402

FEEDS = 8
MAKE = feedspage_test.MAKE.replace("if i % 2 or", "if")         # every story unread


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Reader(appkeys_case.Case):
    APP, FOLDER = "reader", "plugins/reader/app"
    PLACES = {"front page": ["j"], "list": ["shift+l", "j"], "sidebar": ["Tab", "5"], "article": ["Return"],
              "feeds page": ["ctrl+,", "j"]}
    STILL = {(place, "o"): "it opens the story in the browser" for place in ("front page", "list", "article")}
    # reader.py's commands that go to the network do nothing, nor does the browser
    STUBS = {"python3": """#!/bin/sh
for a in "$@"; do case "$a" in fetch|article|offline|add) exit 0;; esac; done
exec %s "$@"
""" % shutil.which("python3"), "xdg-open": "#!/bin/sh\n"}

    @classmethod
    def fill(cls, home, env):
        subprocess.run([shutil.which("python3"), "-I", "-c", MAKE, str(cls.ROOT / "plugins/reader/lib"), str(FEEDS), ""],
                       env=env, check=True, timeout=30)

    def ready(self, s):
        return len(s["nav"]) > FEEDS

    def fresh(self):
        app = super().fresh()
        press = app.press

        def and_place(*chords, **how):
            s = press(*chords, **how)
            if s:       # a program of its own to start: only where the probe can't tell
                s["place"] = json.loads(app.call("reader", "place") or "{}") if "Front" in s["focus"] and not s["rows"] else {}
            return s
        app.press = and_place
        app.until(lambda s: s["place"].get("pages"))
        return app

    def pick(self, s):
        return s["place"]["current"] if s["place"] else super().pick(s)

    def count(self, s):
        return len(s["rows"]) or FEEDS

    def right(self, token, a, b):
        if a["place"] and b["place"] and token in ("↑", "↓", "j", "k"):
            way = 1 if token in "↓j" else -1            # the front page is a grid: the story below isn't the next one
            return (b["place"]["current"] - a["place"]["current"]) * way > 0
        if a["place"] and b["place"] and token in ("gg", "⇧G", "Home", "End"):
            # the last page's last card, by where it is, isn't the last story
            return b["place"]["page"] == (0 if token in ("gg", "Home") else b["place"]["pages"] - 1)
        if "Front" in a["focus"] and token in ("⇧↑", "⇧↓"):
            return self.marked(b) == 0 and super().right(token[1:], a, b)   # stories aren't marked: ⇧ changes nothing
        if appkeys_case.OWNER[token] == "open" and "FeedsPage" in a["focus"]:
            return "Front" in b["focus"]                # a feed's stories
        if token == "⌘V":
            return "AddFeedPanel" in " ".join(b["panels"])
        if token == "⌘R":
            return self.side(a) == self.side(b)         # what was read leaves New, so the pick may move
        return super().right(token, a, b)


if __name__ == "__main__":
    appkeys_case.main()
