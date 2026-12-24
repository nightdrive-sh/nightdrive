#!/usr/bin/env python3
"""The media keys reach the Podcasts window (#5869): hypr/scripts/media finds its player on a session bus of the test's own.

    .github/ci/check.py --test plugins/podcasts/app/mediakeys_test.py
"""
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import podwindow  # noqa: E402
from podwindow import BREAD, FERRY, MOON  # noqa: E402  (it puts lib/ on the path)
import mprisbus  # noqa: E402


@unittest.skipUnless(podwindow.READY, "needs Quickshell (qs) and ffmpeg")
class WindowTest(mprisbus.BusCase):
    def setUp(self):
        super().setUp()

        def fill(home, env):
            podwindow.fill(home, env)
            env["DBUS_SESSION_BUS_ADDRESS"] = self.address
            # The moment between two episodes, long enough to press a key in
            slow = Path(home, "claude-bin/python3")
            slow.write_text('#!/bin/bash\n[[ $1 == */cli.py && $2 == played ]] && sleep 3\nexec %s "$@"\n' % shutil.which("python3"))
            slow.chmod(0o755)
        self.app = podwindow.App(podwindow.FOLDER, fill, stays=podwindow.STAYS)
        self.addCleanup(self.app.close)

    def until(self, test):
        s = self.app.until(lambda s: test(s["pod"]), 30)["pod"]
        self.assertTrue(test(s), s)
        return s

    def test_the_keys(self):
        self.until(lambda p: p["ready"])
        self.app.call("podcasts", "go", "1")
        self.app.press("j", "p")
        self.until(lambda p: p["playing"] and p["place"] > 1)
        self.wait(lambda: self.ctl("status") == "Playing")
        self.assertEqual(self.ctl("metadata", "title"), MOON)
        self.key("play")                                            # F8
        self.until(lambda p: not p["playing"])
        self.wait(lambda: self.ctl("status") == "Paused")
        self.key("play")
        self.until(lambda p: p["playing"] and not p["loading"])
        self.wait(lambda: self.ctl("status") == "Playing")
        self.key("next")                                            # F9
        self.until(lambda p: p["place"] > 30)
        self.wait(lambda: float(self.ctl("position")) > 30)
        self.key("previous")
        self.until(lambda p: 15 < p["place"] < 30)
        self.key("pause")                                           # a headset taken off
        self.until(lambda p: not p["playing"])
        self.key("pause")
        self.assertFalse(self.app.state()["pod"]["playing"])

    def test_a_pause_between_two(self):
        self.until(lambda p: p["ready"])
        self.app.call("podcasts", "go", "1")
        self.app.press("j", "p")
        self.until(lambda p: p["playing"] and not p["loading"])
        self.app.call("podcasts", "skip", "57")
        self.wait(lambda: not json.loads(self.app.call("podcasts", "state"))["playing"])
        self.assertEqual(self.ctl("status"), "Playing")             # the next is on its way
        self.key("pause")
        # The one half heard before it, which is next
        s = self.until(lambda p: self.title(p["now"]) == FERRY)
        self.assertFalse(s["playing"])
        self.wait(lambda: self.ctl("status") == "Paused" and self.ctl("metadata", "title") == FERRY)
        self.key("play")            # its made-up sound is shorter than its place: over at once, and the next goes on
        self.until(lambda p: p["playing"] and self.title(p["now"]) == BREAD)

    def title(self, ep):
        return next((t for t, e in podwindow.made()[2].eps.items() if e == ep), "")


if __name__ == "__main__":
    unittest.main()
