#!/usr/bin/env python3
"""The Podcasts window's player (#5740), offscreen and to nowhere: it keeps the place, goes on with Up Next, and gives
way to another device.

    .github/ci/check.py --test plugins/podcasts/app/play_test.py
"""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import podwindow  # noqa: E402
from podwindow import ATLAS, BREAD, MOON  # noqa: E402


class PlayTest(podwindow.Case):
    def test_plays_and_keeps_the_place(self):
        self.app.call("podcasts", "go", "1")
        s = self.app.press("j", "p")
        s = self.until(lambda p: p["playing"] and p["place"] > 1)
        self.assertEqual(s["now"], self.eps[MOON])
        self.assertNotIn(self.eps[MOON], s["queue"])
        self.assertAlmostEqual(s["duration"], podwindow.SECS, delta=1.5)    # its real length, not the feed's
        s = self.app.press("Right")["pod"]
        self.until(lambda p: p["place"] > 31)
        s = self.app.press("Left", "Space")["pod"]
        self.assertFalse(s["playing"])
        self.assertTrue(16 < s["place"] < 30, s["place"])
        self.assertAlmostEqual(self.place(MOON), s["place"], delta=1.1)
        self.app.press("Space")
        self.assertGreater(self.until(lambda p: p["playing"] and not p["loading"])["place"], 15)

    def test_the_next_goes_on(self):
        self.app.call("podcasts", "go", "1")
        self.app.press("j", "p")
        self.until(lambda p: p["playing"] and not p["loading"])
        self.app.call("podcasts", "skip", "57")
        s = self.until(lambda p: p["now"] == self.eps[BREAD] and p["playing"])
        self.assertEqual(s["queue"], [self.eps[ATLAS]])
        self.assertNotIn(MOON, [e["title"] for e in self.cli("new")], "heard to its end")

    def test_another_device_takes_over(self):
        self.app.call("podcasts", "go", "1")
        self.app.press("j", "p")
        self.until(lambda p: p["playing"] and p["place"] > 1)
        self.cli("place", self.eps[MOON], "40", host="phone")
        s = self.until(lambda p: not p["playing"])
        self.assertEqual((s["place"], s["elsewhere"]), (40, "phone"))
        self.assertIn("phone", s["toast"])
        # And back here, from where the phone was
        self.app.press("Space")
        s = self.until(lambda p: p["playing"] and not p["loading"])
        self.assertGreaterEqual(s["place"], 40)

    def test_quitting_keeps_the_place(self):
        self.quits(lambda: self.app.press("ctrl+q"))

    def test_so_does_the_command(self):
        self.quits(lambda: self.app.call("leave", "quit"))          # kit/app.sh's `podcasts quit`

    def quits(self, how):
        self.app.call("podcasts", "go", "1")
        self.app.press("j", "p")
        s = self.until(lambda p: p["playing"] and p["place"] > 3)
        how()
        end = time.monotonic() + 10
        while self.place(MOON) < s["place"] - 1 and time.monotonic() < end:
            time.sleep(0.2)
        self.assertGreaterEqual(self.place(MOON), s["place"] - 1)

    def test_asked_to_play_as_it_opens(self):
        # `podcasts play` with no window: it answers before it knows what plays
        self.app.close()
        self.app = podwindow.App(podwindow.FOLDER, podwindow.fill, stays=podwindow.STAYS)
        self.addCleanup(self.app.close)
        self.app.call("podcasts", "play")
        self.until(lambda p: p["playing"])


if __name__ == "__main__":
    unittest.main()
