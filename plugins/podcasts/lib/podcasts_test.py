#!/usr/bin/env python3
"""The podcasts command in a throwaway home, with made-up feeds on 127.0.0.1 and no Hub: search, subscribing, Up Next,
places, what plays, the hourly fetch and the podcast.episode signal.

    .github/ci/check.py --test plugins/podcasts/lib/podcasts_test.py
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
from testfeeds import Feeds, Listener, item  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="podcasts-")
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.feeds = Feeds()
        self.addCleanup(self.feeds.close)
        self.pod = Listener({"HOME": self.home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "fi_FI.UTF-8",
                             "XDG_RUNTIME_DIR": self.home}, self.feeds)
        self.root = Path(self.home, ".local/share/nightdrive/podcasts")
        self.bread = self.feeds.put("bread", item("b3", 1), item("b2", 5), item("b1", 40))

    def error(self, *args):
        d = self.pod(*args, ok=False)
        return d.get("error", "") if isinstance(d, dict) else ""


class CommandTest(Case):
    def test_search_and_subscribe(self):
        self.feeds.list("bread", 1234567)
        self.feeds.directory.append({"collectionId": 9999999, "collectionName": "Paid", "artistName": "x"})     # no feed
        found = self.pod("search", "night", "baker")
        self.assertEqual([(p["title"], p["feed"], p["subscribed"]) for p in found], [("Bread", self.bread, False)])
        self.assertIn("term=night+baker", self.feeds.asked[-1])
        self.assertIn("country=FI", self.feeds.asked[-1])
        p = self.pod("subscribe", "https://podcasts.apple.com/fi/podcast/bread/id1234567?i=1")
        self.assertEqual((p["title"], p["episodes"], p["new"]), ("Bread", 3, True))
        self.assertFalse(self.pod("subscribe", self.bread)["new"])
        self.assertTrue(self.pod("search", "bread")[0]["subscribed"])
        self.assertEqual([p["title"] for p in self.pod("list")], ["Bread"])
        self.assertEqual(self.pod.titles("new"), ["Episode b3", "Episode b2"])      # not the one from 40 days ago
        self.assertIn("Bread", self.pod.run("list").stdout)
        for f in self.root.rglob("*.json"):
            self.assertEqual(f.stat().st_mode & 0o777, 0o600, f)

    def test_a_look_doesnt_subscribe(self):
        d = self.pod("show", self.bread)
        self.assertEqual((d["title"], d["subscribed"], [e["title"] for e in d["items"]]),
                         ("Bread", False, ["Episode b3", "Episode b2", "Episode b1"]))
        self.assertEqual(self.pod("list"), [])
        self.pod("queue", "add", d["items"][0]["id"], "--feed", self.bread)
        self.assertEqual(self.pod.titles("queue"), ["Episode b3"])       # shown without its feed

    def test_a_looked_at_episode_whose_address_moved(self):
        first = item("b9", 1, url="https://cdn.example.com/old.mp3")
        far = self.feeds.put("far", first)
        ep = self.pod("show", far)["items"][0]["id"]
        self.pod("place", ep, 5, "--feed", far)
        self.feeds.put("far", first.replace("old.mp3", "new.mp3"))
        self.pod("show", far)
        self.assertIn("new.mp3", self.pod("now", ep, "--feed", far)["url"])

    def test_an_open_page_after_the_hour(self):
        d = self.pod("show", self.bread)
        look = Path(self.home, ".cache/nightdrive/podcasts/looks", d["id"] + ".json")
        os.utime(look, (time.time() - 7200,) * 2)
        ep = d["items"][0]["id"]
        r = json.loads(self.pod.run("played", ep, "--feed", self.bread, "--view", d["id"]).stdout)
        self.assertTrue(next(e for e in r["page"]["items"] if e["id"] == ep)["played"])

    def test_what_isnt_a_podcast(self):
        self.feeds.pages["/page"] = b"<html>Hello</html>"
        self.assertIn("web page", self.error("subscribe", self.feeds.url + "/page"))
        self.assertIn("404", self.error("subscribe", self.feeds.url + "/gone.xml"))
        self.assertIn("isn't a web address", self.error("subscribe", "file:///etc/passwd"))
        self.assertIn("No subscription", self.error("unsubscribe", "bread"))
        self.assertEqual(self.pod("list"), [])

    def test_unsubscribe_keeps_what_was_heard(self):
        self.pod("subscribe", self.bread)
        ep = self.pod("new")[0]["id"]
        self.pod("place", ep, "12:30")
        self.pod("unsubscribe", "bread")
        self.assertEqual((self.pod("list"), self.pod("new")), ([], []))
        self.pod("subscribe", self.bread)
        self.assertEqual(self.pod("new")[0]["place"], 750)

    def test_unsubscribing_is_undone_offline(self):
        self.pod("subscribe", self.bread)
        self.pod("unsubscribe", "bread")
        self.feeds.close()
        self.assertTrue(self.pod("subscribe", self.bread)["new"])
        self.assertEqual(self.pod("list")[0]["episodes"], 3)

    def test_up_next(self):
        self.pod("subscribe", self.bread)
        a, b, c = [e["id"] for e in self.pod("show", "bread")["items"]]
        self.pod("queue", "add", a)
        self.pod("queue", "add", b.partition("/")[2][:8])       # as the lists print it
        self.pod("queue", "add", c, "--first")
        self.assertEqual([e["id"] for e in self.pod("queue")], [c, a, b])
        self.assertEqual([e["id"] for e in self.pod("queue", "move", b, 1)], [b, c, a])
        self.pod("queue", "add", b)         # again: to the end, once
        self.assertEqual([e["id"] for e in self.pod("queue", "remove", c)], [a, b])
        self.assertEqual(self.pod("queue", "clear"), [])
        self.assertIn("isn't in Up Next", self.error("queue", "move", a, 1))
        self.assertIn("Which episode", self.error("queue", "add"))
        self.assertIn("No episode", self.error("queue", "add", "ffffffff"))

    def test_playing(self):
        self.pod("subscribe", self.bread)
        a, b, c = [e["id"] for e in self.pod("show", "bread")["items"]]
        self.pod("queue", "add", b)
        self.pod("now", b)
        self.assertEqual(self.pod("queue"), [])
        self.pod("place", b, 90, "--length", 1805)
        self.assertEqual({k: self.pod("now")[k] for k in ("id", "place", "secs", "played")},
                         {"id": b, "place": 90, "secs": 1805, "played": False})
        self.pod("now", a)                  # the half-heard one waits first
        self.assertEqual([e["id"] for e in self.pod("queue")], [b])
        self.assertTrue(self.pod("played", a)["played"])
        self.assertIsNone(self.pod("now"))
        self.assertEqual(self.pod.titles("new"), ["Episode b2"])
        self.pod("now", a)                  # heard, and played again: from the start
        self.assertEqual((self.pod("now")["played"], self.pod("now")["place"]), (False, 0))
        self.pod("now", "--none")
        self.assertIsNone(self.pod("now"))

    def test_a_place_goes_on_from_a_clock_ahead(self):
        self.pod("subscribe", self.bread)
        ep = self.pod("new")[0]["id"]
        self.pod("place", ep, 10)
        f = self.root / ("places/%s.json" % ep)
        d = json.loads(f.read_text())
        f.write_text(json.dumps({**d, "at": d["at"] + 10 ** 9}))
        self.assertEqual(self.pod("place", ep, 20)["at"], d["at"] + 10 ** 9 + 1)


class FetchTest(Case):
    """No Hub joined: this computer's own fetch, and the signal."""

    def setUp(self):
        super().setUp()
        self.addCleanup(self.pod.bus())

    def fetch(self):
        r = self.pod.run("fetch", "--timer")
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)

    def test_new_episodes_once(self):
        self.pod("subscribe", self.bread)
        self.assertEqual(self.pod("fetch")["new"], [])          # the subscription's own episodes are no news
        self.feeds.put("bread", item("b5", 20), item("b4", 0.1), item("b3", 1), item("b2", 5))
        got = self.pod("fetch")["new"]
        self.assertEqual([e["title"] for e in got], ["Episode b4"])      # nor one from twenty days ago
        self.assertEqual(self.pod("fetch")["new"], [])
        self.assertEqual(self.pod.titles("new")[0], "Episode b4")
        [s] = self.pod.signals()
        self.assertEqual((s["t"], s["key"], s["data"]["podcast"], s["data"]["title"], s["data"]["secs"]),
                         ("podcast.episode", got[0]["id"], "Bread", "Episode b4", 1800))

    def test_a_feed_that_fails_keeps_its_episodes(self):
        self.pod("subscribe", self.bread)
        del self.feeds.pages["/bread.xml"]
        self.fetch()
        p = self.pod("list")[0]
        self.assertEqual((p["episodes"], "404" in p["error"]), (3, True))
        self.feeds.put("bread", item("b3", 1))
        self.fetch()
        self.assertEqual(self.pod("list")[0]["error"], "")

    def test_one_bad_feed_doesnt_stop_the_others(self):
        other = self.feeds.put("other", item("o1", 1))
        self.pod("subscribe", self.bread)
        self.pod("subscribe", other)
        self.feeds.pages["/bread.xml"] = b'<rss><channel><title>B</title><item><enclosure url="http://[bad/x.mp3" type="audio/mpeg"/></item></channel></rss>'
        self.feeds.put("other", item("o2", 0.1), item("o1", 1))
        self.assertEqual([e["title"] for e in self.pod("fetch")["new"]], ["Episode o2"])

    def test_an_episode_its_feed_drops_for_a_while_is_told_once(self):
        self.pod("subscribe", self.bread)
        told = 0
        for eps in (("b4", "b3"), ("b3",), ("b4", "b3")):
            self.feeds.put("bread", *(item(n, 1) for n in eps))
            told += len(self.pod("fetch")["new"])
        self.assertEqual(told, 1)

    def test_the_first_episode_of_an_empty_feed_is_news(self):
        url = self.feeds.put("fresh")
        self.pod("subscribe", url)
        self.feeds.put("fresh", item("f1", 0.1))
        self.assertEqual([e["title"] for e in self.pod("fetch")["new"]], ["Episode f1"])

    def test_offline_is_no_feeds_failure(self):
        self.pod("subscribe", self.bread)
        self.feeds.close()
        self.fetch()
        self.assertEqual(self.pod("list")[0]["error"], "")

    def test_the_hub_fetches_instead(self):
        self.pod("subscribe", self.bread)
        cfg = Path(self.home, ".config/nightdrive/hub.json")
        cfg.parent.mkdir(parents=True)
        cfg.write_text("{}")

        def says(ago):
            (self.root / "fetcher.json").write_text(json.dumps({"v": 1, "by": "hub", "at": int(time.time()) - ago,
                                                                "errors": {}}))
            n = len(self.feeds.asked)
            self.fetch()
            return len(self.feeds.asked) - n
        self.assertEqual(says(3600), 0)
        self.assertEqual(says(4 * 86400), 1)        # its service has been silent for days
        cfg.unlink()
        self.assertEqual(says(3600), 1)             # this computer left the Hub


if __name__ == "__main__":
    unittest.main()
