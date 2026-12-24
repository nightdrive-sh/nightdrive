#!/usr/bin/env python3
"""Podcasts subscribed to and not, and what is on this computer (#5740), in the window offscreen: downloads, and what is
undone or removed once the podcast's feed isn't here any more.

    .github/ci/check.py --test plugins/podcasts/app/library_test.py
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import podwindow  # noqa: E402
from podwindow import MOON  # noqa: E402


class LibraryTest(podwindow.Case):
    def test_download(self):
        self.app.press("j", "j", "w")
        s = self.until(lambda p: p["downloads"] == [self.eps[MOON]])
        self.assertEqual(s["coming"], "")
        s = self.app.press("w")["pod"]
        self.assertEqual(s["downloads"], [])

    def test_a_podcast_not_subscribed_to(self):
        """Undone from Up Next and as played though its feed isn't here; its page after unsubscribing."""
        self.app.call("podcasts", "find", self.feeds.url + "/moss.xml")
        self.until(lambda p: p["view"] == "podcast" and p["count"] == 2)
        moss = self.app.press("j", "q")["pod"]["queue"][-1]
        self.app.press("2", "End", "d")
        s = self.app.press("ctrl+z")["pod"]
        self.assertEqual(s["queue"][-1], moss)
        self.app.press("End", "e")
        s = self.app.press("ctrl+z")["pod"]
        self.assertEqual(s["queue"][-1], moss)

    def test_unsubscribed_and_subscribed_again(self):
        self.cli("download", self.eps[MOON])
        self.app.press("ctrl+k", *"slow", "Return")
        self.until(lambda p: p["podcast"] == "Slow Orbit" and p["count"] == 3)
        s = self.app.press("Tab", "d")["pod"]
        self.assertEqual((s["podcasts"], s["count"], s["subscribed"]), (4, 3, False))
        s = self.app.press("Tab", "Home", "w")["pod"]
        s = self.until(lambda p: p["downloads"] == [])
        self.assertNotIn("No episode", s["toast"])
        s = self.app.press("q")["pod"]
        self.assertEqual(len(s["queue"]), 2)
        self.app.call("podcasts", "subscribe")
        self.until(lambda p: p["podcasts"] == 5 and p["subscribed"])

    def test_a_page_opened_again(self):
        for go in (["ctrl+k", *"slow", "Return"], ["1"], ["ctrl+k", *"slow", "Return"]):
            self.app.press(*go)
        s = self.until(lambda p: p["podcast"] == "Slow Orbit" and p["count"] == 3)
        self.assertEqual(s["toast"], "")

    def test_heard_and_downloaded_again(self):
        self.app.press("j", "j", "Return", "e")
        self.app.press("w")
        self.until(lambda p: p["downloads"] == [self.eps[MOON]] and not p["coming"])
        self.assertEqual(self.app.state(500)["pod"]["downloads"], [self.eps[MOON]])

    def test_undone_a_download_comes_back(self):
        self.app.press("j", "j", "w")
        self.until(lambda p: p["downloads"] == [self.eps[MOON]])
        self.assertEqual(self.app.press("e")["pod"]["downloads"], [])
        self.app.press("ctrl+z")
        self.until(lambda p: p["downloads"] == [self.eps[MOON]])


if __name__ == "__main__":
    unittest.main()
