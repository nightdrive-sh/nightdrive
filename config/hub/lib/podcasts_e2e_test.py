"""Podcasts on the real Hub with its own service (hub/podcasts there, #5739), as they run on its machine but for the port
and the made-up feeds: a subscription made on one computer is on the other, and a new episode comes from the Hub's fetch
with neither computer's Podcasts running.

Needs the Hub's checkout (~/Projects/nightdrive-hub, or NIGHTDRIVE_HUB_SRC) with hub/podcasts; skips itself without (CI).

    .github/ci/check.py --test config/hub/lib/podcasts_e2e_test.py
"""
import json
import os
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e2e_test  # noqa: E402
import podcasts_sync_test  # noqa: E402
from testfeeds import item  # noqa: E402

HAVE = os.path.isfile(os.path.join(e2e_test.SRC, "hub/podcasts/fetcher.py"))
# The service as `hub podcasts --hub URL` runs it, looking at the feeds every second rather than every hour
SERVICE = """
import sys
from hub.podcasts import client, fetcher, net
get = lambda url, etag, modified: net.get(url, etag, modified, local=True)
fetcher.Fetcher(client.Client(sys.argv[1]), get, wait=1, every=1).run()
"""


@unittest.skipUnless(HAVE, "needs the Hub's checkout with hub/podcasts (%s or NIGHTDRIVE_HUB_SRC)" % e2e_test.SRC)
class RealHubTest(podcasts_sync_test.Case):
    def setUp(self):
        self.devices()
        url, stop = e2e_test.start()
        self.addCleanup(stop)
        service = subprocess.Popen([sys.executable, "-c", SERVICE, url], cwd=e2e_test.SRC, stdout=subprocess.DEVNULL)
        self.addCleanup(service.wait, 10)
        self.addCleanup(service.terminate)
        self.a.run("join", url)
        self.b.run("join", url)

    def until(self, device, true):
        """Syncs the device, and only syncs it, until it is so."""
        end = time.monotonic() + 30
        while time.monotonic() < end:
            r = device.sync()["collections"]["podcasts"]
            self.assertFalse(r["error"] or r.get("skipped"), r)
            if true():
                return
            time.sleep(0.2)
        self.fail("it didn't come")

    def test_the_hub_fetches_for_everyone(self):
        self.pa("subscribe", self.bread)
        self.a.sync()
        self.until(self.b, lambda: self.pb.titles("new") == ["Episode b3", "Episode b2"])
        self.until(self.b, lambda: os.path.exists(os.path.join(self.folder(self.b), "fetcher.json")))
        with open(os.path.join(self.folder(self.b), "fetcher.json")) as f:
            self.assertEqual(json.load(f)["by"], "hub")
        # From here on no computer asks for a feed: what the hourly timer does here is nothing
        self.addCleanup(self.pb.bus())
        self.b.env["XDG_RUNTIME_DIR"] = self.pb.env["XDG_RUNTIME_DIR"]
        self.feeds.put("bread", item("b4", 0.1), item("b3", 1), item("b2", 5))
        self.until(self.b, lambda: self.pb.titles("new") == ["Episode b4", "Episode b3", "Episode b2"])
        self.assertEqual([s["data"]["title"] for s in self.pb.signals()], ["Episode b4"])
        self.assertEqual(self.pb("fetch", "--timer")["errors"], {})
        # And unsubscribing on the other one ends it for all
        self.pb("unsubscribe", "bread")
        self.b.sync()
        self.until(self.a, lambda: self.pa("list") == [])


if __name__ == "__main__":
    unittest.main()
