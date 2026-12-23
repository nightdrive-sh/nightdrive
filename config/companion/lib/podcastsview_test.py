"""Companion's Podcasts on the computer (podcastsview.py, #5741), against the plugin's own command in a throwaway home with
made-up feeds: a feed looked at has its page, subscribed to it is in the view with its new episodes; Up Next, a place and
heard change as asked, on an episode of a podcast not subscribed to too; a search; a cover comes from the plugin's cache;
what a page sends is never an option of the command; Claude's suggestions (podcastsuggest.py), asked and waited for; the demo.

    .github/ci/check.py --test config/companion/lib/podcastsview_test.py
"""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import podcastsuggest  # noqa: E402
import podcastsview  # noqa: E402
import podcastsview_demo  # noqa: E402

sys.path.append(os.path.join(HERE, "../../../plugins/podcasts/lib"))
from testfeeds import Feeds, fake_claude, item  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40


class ViewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.feeds = Feeds()
        self.addCleanup(self.feeds.close)
        keep = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        env = mock.patch.dict(os.environ, {**keep, "HOME": tmp.name, "NIGHTDRIVE_HOST": "desk", "XDG_RUNTIME_DIR": tmp.name,
                                           "NIGHTDRIVE_PODCASTS_DIRECTORY": self.feeds.url, "NIGHTDRIVE_PODCASTS_TEST_LOCAL": "1",
                                           "PATH": tmp.name + "/bin:" + os.environ["PATH"]}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.bread = self.feeds.put("bread", item("b3", 1), item("b2", 5))

    def get(self, *parts, code=200, **q):
        got = podcastsview.get(list(parts), {k: [v] for k, v in q.items()})
        self.assertEqual(got[0], code, got)
        return got[1]

    def act(self, code=200, **body):
        got = podcastsview.post(["act"], body)
        self.assertEqual(got[0], code, got)
        return got[1]

    def suggested(self, s, state):
        end = time.time() + 30
        while s.get()["state"] == "asking" and time.time() < end:
            time.sleep(0.05)
        self.assertEqual(s.get()["state"], state, s.get())
        return s.get()

    def test_suggestions(self):
        s = podcastsuggest.Suggest()
        self.assertEqual(s.get()["state"], "")
        self.assertEqual([s.ask({"say": w})[0] for w in ("", None, "x" * 600)], [400] * 3)
        self.feeds.list("bread", 1234567)
        home = os.environ["HOME"]
        fake_claude(home + "/bin", ("Bread", "Mill Lane", "Warm."))
        asks = []
        self.assertEqual(s.ask({"say": "--view baking ", "country": "se"}, lambda: asks.append(1))[0], 200)
        self.assertEqual(s.ask({"say": "--view baking"}, lambda: asks.append(1))[0], 200)
        self.assertEqual(asks, [1], "the same words again are the same request")
        got = self.suggested(s, "done")
        self.assertEqual([(p["title"], p["why"], p["newest"]["title"]) for p in got["found"]], [("Bread", "Warm.", "Episode b3")])
        self.assertTrue(any("country=SE" in a for a in self.feeds.asked))
        # Another asked meanwhile takes its place
        with open(home + "/bin/claude", "w") as f:
            f.write("#!/bin/sh\nexec sleep 20\n")
        s.ask({"say": "slow"})
        time.sleep(0.5)
        fake_claude(home + "/bin", say="No.")
        s.ask({"say": "quick"})
        got = self.suggested(s, "failed")
        self.assertEqual(got["say"], "quick")
        self.assertIn("can't be read", got["error"])

    def test_looked_at_then_subscribed(self):
        pid = self.get("look", of=self.bread)["id"]
        view = self.get(page=pid)
        self.assertEqual((view["host"], view["podcasts"], view["page"]["subscribed"]), ("desk", [], False))
        self.assertEqual([e["title"] for e in view["page"]["items"]], ["Episode b3", "Episode b2"])
        self.assertEqual(view["page"]["items"][0]["feed"], self.bread)
        self.act(do="subscribe", podcast=self.bread)
        view = self.get()
        self.assertEqual([p["title"] for p in view["podcasts"]], ["Bread"])
        self.assertEqual([e["title"] for e in view["new"]], ["Episode b3", "Episode b2"])
        self.assertNotIn("downloads", view)
        self.act(do="unsubscribe", podcast=pid)
        self.assertEqual(self.get()["podcasts"], [])

    def test_episodes(self):
        pid = self.get("look", of=self.bread)["id"]
        a, b = [e["id"] for e in self.get(page=pid)["page"]["items"]]
        for ep in (a, b):
            self.act(do="queue", episode=ep, feed=self.bread)
        self.act(do="move", episode=b, at=1)
        self.assertEqual([e["id"] for e in self.get()["queue"]], [b, a])
        self.act(do="unqueue", episode=b)
        self.act(do="queue", episode=b, at=2, feed=self.bread)
        self.assertEqual([e["id"] for e in self.get()["queue"]], [a, b])
        self.act(do="place", episode=a, to=61.24)
        self.assertEqual(self.get()["queue"][0]["place"], 61.2)
        self.act(do="played", episode=a, feed=self.bread)
        view = self.get(page=pid)
        self.assertEqual(([e["id"] for e in view["queue"]], [e["played"] for e in view["page"]["items"]]), ([b], [True, False]))
        self.act(do="unplayed", episode=a, feed=self.bread)
        self.assertFalse(self.get(page=pid)["page"]["items"][0]["played"])

    def test_search(self):
        self.feeds.list("bread", 12345)
        [r] = self.get("search", q="good bread")["found"]
        self.assertEqual((r["title"], r["feed"], r["subscribed"]), ("Bread", self.bread, False))
        self.assertEqual(self.get("search", q=" ")["found"], [])

    def test_errors_are_words(self):
        self.assertIn("error", self.get("look", of=self.feeds.url + "/none.xml", code=502))
        self.assertIn("error", self.act(do="played", episode="x/y", code=502))
        self.act(do="dance", episode="x", code=400)
        self.act(do="move", episode="x", code=400)
        self.act(do="subscribe", code=400)
        self.get("nothing", code=404)

    def test_what_a_page_sends_is_no_option(self):
        self.assertEqual(podcastsview.command({"do": "played", "episode": "--help", "feed": "--json"}), (["played", "--feed=--json"], ["--help"]))
        for of in ("--help", "-h"):
            self.assertIn("error", self.get("look", of=of, code=502))
            self.assertEqual(self.get("search", q=of)["found"], [])
        self.assertNotIn("page", {k: v for k, v in self.get(page="--help").items() if v})

    def test_cover(self):
        self.feeds.pages["/cover.png"] = PNG
        # Only a podcast the user added from their own network may have its pictures there
        url = self.feeds.url + "/cover.png"
        self.feeds.pages["/bread.xml"] = self.feeds.pages["/bread.xml"].replace(b"https://cdn.example.com/cover.jpg", url.encode())
        self.act(do="subscribe", podcast=self.bread)
        path, kind = self.get("cover", of=url)
        self.assertEqual(kind, "image/png")
        with open(path, "rb") as f:
            self.assertEqual(f.read(), PNG)
        with mock.patch.object(podcastsview, "run", side_effect=AssertionError("a command for a cover seen already")):
            self.assertEqual(self.get("cover", of=url), (path, kind))
        self.get("cover", of=self.feeds.url + "/other.png", code=404)
        self.get("cover", of="file:///etc/passwd", code=404)

    def test_fetch_is_in_the_background(self):
        self.act(do="subscribe", podcast=self.bread)
        self.feeds.put("bread", item("b4", 0.1), item("b3", 1), item("b2", 5))
        self.act(do="fetch")
        end = time.time() + 20
        while time.time() < end and (self.get()["fetching"] or len(self.get()["new"]) < 3):
            time.sleep(0.1)
        self.assertEqual(self.get()["new"][0]["title"], "Episode b4")


class DemoTest(unittest.TestCase):
    def test_it_does_what_it_shows(self):
        demo = podcastsview_demo.Demo()
        code, view = podcastsview.get([], {}, demo)
        self.assertEqual((code, len(view["podcasts"]), len(view["queue"]), view["now"]["title"]), (200, 5, 3, "The last wooden ferry"))
        first = view["queue"][0]["id"]
        self.assertEqual(podcastsview.post(["act"], {"do": "move", "episode": first, "at": 3}, demo)[0], 200)
        self.assertEqual(podcastsview.get([], {}, demo)[1]["queue"][2]["id"], first)
        [moss] = podcastsview.get(["search"], {"q": ["moss"]}, demo)[1]["found"]
        self.assertFalse(moss["subscribed"])
        podcastsview.post(["act"], {"do": "subscribe", "podcast": moss["feed"]}, demo)
        self.assertEqual(len(podcastsview.get([], {}, demo)[1]["podcasts"]), 6)
        self.assertIn(b"<svg", podcastsview.get(["cover"], {"of": [moss["image"]]}, demo)[1])


if __name__ == "__main__":
    unittest.main()
