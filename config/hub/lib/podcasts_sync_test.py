"""Podcasts between two devices through a Hub (podcasts_rule.py, #5739): each device a throwaway home with the podcasts
command, the feeds made up on 127.0.0.1, the Hub in memory (testhub.py; the real one, with its own fetching service, in
podcasts_e2e_test.py). A subscription, Up Next, a place and what plays are the same on both; changed on both, the latest
place wins and Up Next keeps what either added; a new episode another device brought is told once.

    .github/ci/check.py --test config/hub/lib/podcasts_sync_test.py
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import devices  # noqa: E402
import testhub  # noqa: E402

sys.path.append(os.path.join(HERE, "../../../plugins/podcasts/lib"))
from testfeeds import Feeds, Listener, item  # noqa: E402


class Case(unittest.TestCase):
    """Two devices with Podcasts on: self.a, self.b; pa, pb their podcasts commands."""

    def devices(self):
        self.feeds = Feeds()
        self.addCleanup(self.feeds.close)
        self.a, self.b = devices.Device("a"), devices.Device("b")
        for d in (self.a, self.b):
            self.addCleanup(d.close)
            cache = os.path.join(d.home, ".cache/nightdrive")
            os.makedirs(cache)
            with open(os.path.join(cache, "plugins"), "w") as f:
                f.write("podcasts\ntasks\n")
        self.pa, self.pb = Listener(self.a.env, self.feeds), Listener(self.b.env, self.feeds)
        self.bread = self.feeds.put("bread", item("b3", 1), item("b2", 5))

    def folder(self, d):
        return os.path.join(d.home, ".local/share/nightdrive/podcasts")


class SyncTest(Case):
    def setUp(self):
        self.devices()
        self.hub = testhub.TestHub()
        self.addCleanup(self.hub.stop)

    def join(self):
        self.a.run("join", self.hub.url)
        self.b.run("join", self.hub.url)

    def round(self):
        """Both synced until each has the other's changes; nothing skipped or failed."""
        for d in (self.a, self.b, self.a):
            r = d.sync()["collections"]["podcasts"]
            self.assertFalse(r["error"] or r.get("skipped"), r)

    def test_subscribed_on_one_is_there_on_the_other(self):
        self.join()
        self.pa("subscribe", self.bread)
        a, b = [e["id"] for e in self.pa("new")]
        self.pa("queue", "add", b)
        self.pa("now", a)
        self.pa("place", a, 321)
        self.round()
        self.assertEqual([p["title"] for p in self.pb("list")], ["Bread"])
        self.assertEqual([(e["title"], e["place"]) for e in self.pb("new")], [("Episode b3", 321), ("Episode b2", 0)])
        self.assertEqual([e["id"] for e in self.pb("queue")], [b])
        self.assertEqual(self.pb("now")["id"], a)
        self.assertEqual(os.stat(os.path.join(self.folder(self.b), "queue.json")).st_mode & 0o777, 0o600)
        self.pb("unsubscribe", "bread")
        self.round()
        self.assertEqual(self.pa("list"), [])
        self.assertEqual([p for p in self.hub.live("podcasts") if p.startswith(("subs/", "feeds/"))], [])

    def test_changed_on_both_before_they_synced(self):
        self.join()
        self.feeds.put("bread", item("b5", 1), item("b4", 2), item("b3", 3), item("b2", 4))
        self.pa("subscribe", self.bread)
        five, four, three, two = [e["id"] for e in self.pa("new")]
        self.pa("queue", "add", five)
        self.pa("queue", "add", four)
        self.round()
        self.pa("place", five, 900)
        self.pb("place", five, 60)              # later, though not as far
        self.pb("queue", "remove", five)
        self.pb("queue", "add", two)
        self.pa("queue", "add", three)
        self.round()
        for p in (self.pa, self.pb):
            self.assertEqual(p("place", five)["place"], 60)
            # a's order, as it changed its last; b's own after the one it came after there
            self.assertEqual([e["id"] for e in p("queue")], [four, two, three])

    def test_what_each_had_before_joining_stays(self):
        engines = self.feeds.put("engines", item("e1", 2))
        self.pa("subscribe", self.bread)
        self.pb("subscribe", self.bread)
        self.pb("subscribe", engines)
        self.pa("queue", "add", self.pa("new")[0]["id"])
        self.pb("queue", "add", [e["id"] for e in self.pb("new") if e["podcast"] == "Engines"][0])
        self.join()
        self.round()
        for p in (self.pa, self.pb):
            self.assertEqual([x["title"] for x in p("list")], ["Bread", "Engines"])
            self.assertEqual(sorted(p.titles("queue")), ["Episode b3", "Episode e1"])

    def test_a_new_episode_is_told_where_it_comes_by_a_sync(self):
        self.join()
        self.addCleanup(self.pb.bus())
        self.b.env["XDG_RUNTIME_DIR"] = self.pb.env["XDG_RUNTIME_DIR"]
        self.pa("subscribe", self.bread)
        self.round()
        self.assertEqual(self.pb.signals(), [])             # the first look
        self.feeds.put("bread", item("b4", 0.1), item("b3", 1), item("b2", 5))
        self.pa("fetch")
        self.round()
        self.round()
        self.assertEqual([s["data"]["title"] for s in self.pb.signals()], ["Episode b4"])

    def test_a_lost_folder_comes_back_and_takes_nothing_from_the_others(self):
        self.join()
        self.pa("subscribe", self.bread)
        a, b = [e["id"] for e in self.pa("new")]
        self.pa("place", a, 321)
        self.pa("queue", "add", b)
        self.round()
        for made_again in (False, True):
            os.rename(self.folder(self.b), "%s-lost-%s" % (self.folder(self.b), made_again))
            if made_again:
                self.pb("queue", "clear")           # makes the folder again, empty
            self.b.sync()
            self.round()
        for p in (self.pa, self.pb):
            self.assertEqual(p.titles("queue"), ["Episode b2"])
            self.assertEqual([(x["title"], p("place", a)["place"]) for x in p("list")], [("Bread", 321)])

    def test_a_lost_or_broken_queue_changed_before_the_sync_keeps_the_others(self):
        self.join()
        self.pa("subscribe", self.feeds.put("bread", *(item("b%d" % n, n) for n in range(1, 6))))
        ids = [e["id"] for e in self.pa("new")]
        self.pa("queue", "add", ids[0])
        self.round()
        path = os.path.join(self.folder(self.b), "queue.json")
        for n, spoil in enumerate((lambda: open(path, "w").write("{half"), lambda: os.rename(path, path + "-lost")), 1):
            spoil()
            self.pb("queue", "add", ids[n])
            self.round()
            for p in (self.pa, self.pb):
                self.assertEqual({e["id"] for e in p("queue")}, set(ids[:n + 1]))
        self.pb("queue", "clear")           # and what is taken out goes from both again
        self.round()
        self.assertEqual((self.pa("queue"), self.pb("queue")), ([], []))

    def test_subscribed_again_and_then_lost_comes_back(self):
        self.join()
        self.pa("subscribe", self.bread)
        self.round()
        self.pb("unsubscribe", "bread")
        self.round()
        self.pa("subscribe", self.bread)
        self.round()
        subs = os.path.join(self.folder(self.b), "subs")
        os.rename(subs, self.folder(self.b) + "-subs-lost")
        self.b.sync()
        self.round()
        self.assertEqual([len(p("list")) for p in (self.pa, self.pb)], [1, 1])

    def test_lost_subscriptions_come_back_though_a_fetch_came_between(self):
        self.join()
        self.pa("subscribe", self.bread)
        self.round()
        subs = os.path.join(self.folder(self.b), "subs")
        os.rename(subs, self.folder(self.b) + "-subs-lost")
        self.pb("fetch")                    # drops the feed that has no subscription
        self.b.sync()
        self.round()
        for p in (self.pa, self.pb):
            self.assertEqual([x["title"] for x in p("list")], ["Bread"])

    def test_the_subscription_coming_after_its_feed_is_the_first_look(self):
        self.join()
        self.addCleanup(self.pb.bus())
        self.b.env["XDG_RUNTIME_DIR"] = self.pb.env["XDG_RUNTIME_DIR"]
        self.pa("subscribe", self.bread)
        subs = os.path.join(self.folder(self.a), "subs")
        os.rename(subs, subs + "-later")
        self.a.sync()
        self.b.sync()
        os.rename(subs + "-later", subs)
        self.round()
        self.feeds.put("bread", item("b4", 0.1), item("b3", 1), item("b2", 5))
        self.pa("fetch")
        self.round()
        self.assertEqual([s["data"]["title"] for s in self.pb.signals()], ["Episode b4"])

    def test_a_broken_file_goes_nowhere(self):
        self.join()
        self.pa("subscribe", self.bread)
        self.round()
        with open(os.path.join(self.folder(self.a), "queue.json"), "w") as f:
            f.write("{half")
        r = self.a.sync()["collections"]["podcasts"]
        self.assertIn("queue.json", json.dumps(r["skipped"]))
        self.assertNotIn("queue.json", self.hub.live("podcasts"))


if __name__ == "__main__":
    unittest.main()
