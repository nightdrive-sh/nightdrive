#!/usr/bin/env python3
"""What is done in the Podcasts window (#5740), offscreen on a made-up shelf: Up Next, marking as played, searching, an
episode's page and the settings.

    .github/ci/check.py --test plugins/podcasts/app/window_test.py
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import podwindow  # noqa: E402
from podwindow import ATLAS, BREAD, FERRY, MOON  # noqa: E402


class WindowTest(podwindow.Case):
    def test_up_next(self):
        self.app.press("2", "j")
        s = self.app.press("shift+j")["pod"]
        self.assertEqual((s["queue"], s["index"]), ([self.eps[t] for t in (BREAD, MOON, ATLAS)], 1))
        s = self.app.press("d")["pod"]
        self.assertEqual((s["queue"], s["index"]), ([self.eps[t] for t in (BREAD, ATLAS)], 1))
        s = self.app.press("ctrl+z")["pod"]
        self.assertEqual(s["queue"], [self.eps[t] for t in (BREAD, MOON, ATLAS)])
        # Two marked in New episodes, to play next in their order there
        s = self.app.press("1", "Home", "j", "j", "j", "s", "s", "shift+q")["pod"]
        self.assertEqual(s["marks"], 0)
        self.assertEqual(len(s["queue"]), 4)
        self.assertEqual(s["queue"][0], self.eps[ATLAS])
        self.assertEqual([e["id"] for e in self.cli("queue")], s["queue"])

    def test_marked_as_played_and_back(self):
        self.app.press("j", "j")
        s = self.app.press("e")["pod"]
        self.assertNotIn(self.eps[MOON], s["ids"] + s["queue"])
        self.assertEqual((s["count"], s["index"]), (11, 1))
        s = self.app.press("ctrl+z")["pod"]
        self.assertEqual((s["count"], s["queue"][0]), (12, self.eps[MOON]))

    def test_search_and_subscribe(self):
        self.app.press("/", *"moss", quiet=100)
        self.until(lambda p: p["count"] == 1)
        s = self.app.press("Return", "Return")["pod"]
        s = self.until(lambda p: p["view"] == "podcast" and p["count"] == 2)
        self.assertEqual((s["podcast"], s["podcasts"]), ("Moss and Lichen", 5), "only looked at")
        s = self.app.press("j", "q")["pod"]
        self.assertEqual(len(s["queue"]), 4)
        s = self.app.press("h", "/", "ctrl+a", *"zzz", quiet=100)["pod"]
        self.assertEqual(s["view"], "search")
        # A feed's address opens its page as it is
        self.app.call("podcasts", "find", self.feeds.url + "/moss.xml")
        self.until(lambda p: p["view"] == "podcast" and p["count"] == 2)

    def test_settings(self):
        # Rows: Skip back, Skip forward (30 s: → takes the next one), Download episodes (⏎ takes the other)
        self.app.press("ctrl+,", "j", "Right", "j", "Return", "Escape")
        s = self.until(lambda p: p["on"] == 45 and len(p["downloads"]) == 3)
        self.assertEqual(s["back"], 15, "the row above is as it was")
        self.assertEqual(sorted(s["downloads"]), sorted(s["queue"]), "Up Next's come by themselves")
        kept = json.loads((self.app.home / ".config/nightdrive/settings/podcasts.json").read_text())
        self.assertEqual((kept["on"], kept["downloads"]), (45, "queue"))

    def test_an_episodes_page_and_back(self):
        s = self.app.press("j", "j", "Return")["pod"]
        self.assertEqual((s["view"], s["episode"]), ("episode", self.eps[MOON]))
        self.assertNotIn(self.eps[MOON], self.app.press("q")["pod"]["queue"])
        s = self.app.press("h")["pod"]
        self.assertEqual((s["view"], s["index"]), ("new", 1))
        s = self.app.press("n")["pod"]
        self.assertTrue(s["nowOpen"])
        self.assertFalse(self.app.press("Escape")["pod"]["nowOpen"])

    def test_now_playings_keys_are_the_episodes(self):
        s = self.app.press("j", "j", "n", "e")["pod"]
        self.assertNotIn(self.eps[FERRY], s["ids"], "what plays, not the row under it")
        self.assertIn(self.eps[MOON], s["ids"])
        self.assertFalse(s["nowOpen"], "nothing is left to play")


if __name__ == "__main__":
    unittest.main()
