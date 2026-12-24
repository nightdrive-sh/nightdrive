#!/usr/bin/env python3
"""The window and another device through a Hub (#5740): an episode listened to in the window is at the same place on the
other client, sent as it is paused and as the window closes with nobody syncing for it; and one the other plays shows
here as playing there. The Hub is in memory (testhub.py) or, with its checkout, the real one.

    .github/ci/check.py --test plugins/podcasts/app/devices_test.py
"""
import json
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import podwindow  # noqa: E402
from podwindow import MOON  # noqa: E402
sys.path.insert(0, str(podwindow.ROOT / "config/hub/lib"))
import devices  # noqa: E402
import e2e_test  # noqa: E402
import testhub  # noqa: E402
from testfeeds import Listener  # noqa: E402

REAL = (Path(e2e_test.SRC) / "hub/podcasts").is_dir()


@unittest.skipUnless(podwindow.READY, "needs Quickshell (qs) and ffmpeg")
class DevicesTest(unittest.TestCase):
    def start(self):
        hub = testhub.TestHub()
        self.addCleanup(hub.stop)
        return hub.url

    def setUp(self):
        self.feeds, _, listener = podwindow.made()
        self.moon, self.url = listener.eps[MOON], self.start()
        self.phone = devices.Device("phone")
        self.addCleanup(self.phone.close)
        self.on(Path(self.phone.home))

        def fill(home, env):
            podwindow.fill(home, env)
            env["NIGHTDRIVE_HUB_NO_TIMER"] = "1"
            self.on(home)
        self.app = podwindow.App(podwindow.FOLDER, fill, stays=podwindow.STAYS)
        self.addCleanup(self.app.close)
        self.hub("join", self.url)
        self.phone.run("join", self.url)
        self.on_phone = Listener(self.phone.env, self.feeds)
        self.app.until(lambda s: s["pod"]["ready"])

    def on(self, home):
        """Podcasts among the plugins that are on there."""
        (home / ".cache/nightdrive").mkdir(parents=True, exist_ok=True)
        (home / ".cache/nightdrive/plugins").write_text("podcasts\n")

    def hub(self, *args):
        """The window's own device's hub command."""
        r = subprocess.run([sys.executable, "-I", devices.CLI, *args], env=self.app.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def until(self, test):
        s = self.app.until(lambda s: test(s["pod"]), 30)["pod"]
        self.assertTrue(test(s), s)
        return s

    def reaches_phone(self, at):
        """Only the phone syncs from here on: what comes, the window sent."""
        end, now = time.monotonic() + 30, None
        while time.monotonic() < end:
            r = self.phone.sync()["collections"]["podcasts"]
            self.assertFalse(r["error"] or r.get("skipped"), r)
            now = self.on_phone("now")
            if now and now["id"] == self.moon and abs(now["place"] - at) < 1.1:
                return
            time.sleep(0.3)
        self.fail("%s, not at %s" % (json.dumps(now), at))

    def listen(self):
        self.app.call("podcasts", "go", "1")
        self.app.press("j", "p")
        self.until(lambda p: p["now"] == self.moon and p["playing"] and p["place"] > 3)

    def test_paused_here_it_is_there(self):
        self.listen()
        self.reaches_phone(self.app.press("Space")["pod"]["place"])
        # Gone on with there: here it shows as playing there, at that place
        self.on_phone("place", self.moon, 42)
        self.phone.sync()
        self.hub("sync", "--only", "podcasts")
        s = self.until(lambda p: p["elsewhere"] != "")
        self.assertEqual((s["elsewhere"], s["place"]), (self.on_phone.env["NIGHTDRIVE_HOST"], 42))

    def test_closed_while_it_plays(self):
        self.listen()
        at = self.app.state()["pod"]["place"]
        self.app.press("ctrl+q")
        self.reaches_phone(at)


@unittest.skipUnless(REAL, "needs the Hub's checkout (%s or NIGHTDRIVE_HUB_SRC)" % e2e_test.SRC)
class RealHubTest(DevicesTest):
    def start(self):
        url, stop = e2e_test.start()
        self.addCleanup(stop)
        return url


if __name__ == "__main__":
    unittest.main()
