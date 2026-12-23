#!/usr/bin/env python3
"""The shared keys in Podcasts' window (kit/appkeys_case.py, #5667), on a made-up shelf: New episodes, Up Next, an
episode's page, the sidebar."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import podwindow  # noqa: E402
import appkeys_case  # noqa: E402

EPISODE = ("episode", "narrow episode")


@unittest.skipUnless(podwindow.READY, "needs Quickshell (qs) and ffmpeg")
class Podcasts(appkeys_case.Case):
    APP, FOLDER, STAYS = "podcasts", podwindow.FOLDER, podwindow.STAYS
    PLACES = {"list": ["j", "j"], "queue": ["2", "j", "j"], "episode": ["j", "Return"], "sidebar": ["Tab", "j"],
              "narrow list": ["j", "j"], "narrow episode": ["j", "Return"], "narrow sidebar": ["Tab", "j"]}
    GOES = [((), "gears", "Small Gears"), (("/",), "gears", "Small Gears"), (("2",), "new", "New episodes")]

    @classmethod
    def fill(cls, home, env):
        podwindow.fill(home, env)

    def ready(self, s):
        return len(s["nav"]) == 8 and len(s["rows"]) > 4 and s["pod"]["ready"]

    def setUp(self):
        # A list shows only the rows in sight, in the order they were made: the window says which is picked
        self.enterContext(mock.patch.object(podwindow.appkeys, "App", podwindow.App))

    def pick(self, s):
        return s["pod"]["index"]

    def count(self, s):
        return s["pod"]["count"]

    def marked(self, s):
        return s["pod"]["marks"]

    def right(self, token, a, b):
        kind, was, now = appkeys_case.OWNER[token], a["pod"], b["pod"]
        if kind == "back" and was["view"] == "episode":     # to the list it was opened from
            return now["view"] == "new" and not self.side(b)
        if kind == "delete" and not self.side(a):           # an episode in Up Next goes from there, seen from any list
            return len(now["queue"]) == len(was["queue"]) - 1
        if kind == "open" and not self.side(a):
            return now["view"] == "episode"
        return super().right(token, a, b)


if __name__ == "__main__":
    appkeys_case.main()
