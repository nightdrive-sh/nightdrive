#!/usr/bin/env python3
"""Claude's tools for Reader (#5548, claude.py): stories listed and filtered, a story's text as plain text, a story put
in Saved and back as it was, a feed added (one already there refused) and removed, and the removal undone back in its
place with its name. On a throwaway home, without the network: the fetch is a stand-in."""

import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HOME = tempfile.mkdtemp(prefix="reader-claude-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch  # noqa: E402
import reader  # noqa: E402
import store  # noqa: E402

A, B = "https://a.example.invalid/feed", "https://b.example.invalid/feed"


def item(iid, feed, hours, summary=""):
    return {"id": iid, "feed": feed, "title": "Story " + iid, "link": "https://example.invalid/" + iid,
            "author": "", "summary": summary, "published": int(time.time() - hours * 3600), "words": 0}


class ClaudeTools(unittest.TestCase):
    def setUp(self):
        store.save_feeds([{"url": A, "title": "Alpha"}, {"url": B, "title": ""}])
        self.a, self.b = store.feed_id(A), store.feed_id(B)
        store.save(store.FEED_STATE, {self.b: {"title": "Beta Blog - All Stories"}})
        store.save(store.ITEMS, {"new": item("new", self.a, 2, "<p>Fresh &amp; " + "word " * 300 + "</p>"),
                                 "old": item("old", self.a, 50), "bee": item("bee", self.b, 5)})
        store.save(store.STATE, {"read": {"old": 1}, "saved": {"bee": 1}})

    def run_cmd(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            reader.main(list(argv))
        return json.loads(buf.getvalue())

    def test_items_newest_first_with_names(self):
        got = self.run_cmd("items", "--json")
        self.assertEqual([x["id"] for x in got["items"]], ["new", "bee", "old"])
        self.assertEqual(got["items"][1]["feed_name"], "Beta Blog")
        self.assertTrue(got["items"][1]["saved"])
        first = got["items"][0]["summary"]
        self.assertTrue(first.startswith("Fresh & word") and first.endswith("…") and len(first) < 520, first)

    def test_items_filters(self):
        ids = lambda *a: [x["id"] for x in self.run_cmd("items", "--json", *a)["items"]]   # noqa: E731
        self.assertEqual(ids("--since", "24"), ["new", "bee"])
        self.assertEqual(ids("--unread"), ["new", "bee"])
        self.assertEqual(ids("--feed", self.a), ["new", "old"])
        self.assertEqual(ids("--feed", B), ["bee"])
        self.assertEqual(ids("--in", "saved"), ["bee"])
        self.assertEqual(ids("--limit", "1"), ["new"])
        self.assertEqual(self.run_cmd("items", "--json", "--limit", "1")["total"], 3)
        with self.assertRaises(SystemExit):
            self.run_cmd("items", "--json", "--feed", "nope")

    def test_text_plain(self):
        blocks = {"blocks": [{"t": "h2", "h": "Head &amp; more"}, {"t": "p", "h": "A <a href='x'>link</a><br>next"},
                             {"t": "img", "src": "x", "cap": "A cat"}, {"t": "li", "h": "one"}]}
        with mock.patch.object(fetch, "article_text", return_value=blocks):
            got = self.run_cmd("text", "--json", "--", "new")
        self.assertEqual(got["text"], "## Head & more\n\nA link\nnext\n\n[Picture: A cat]\n\n- one")
        self.assertEqual((got["title"], got["feed_name"], got["partial"]), ("Story new", "Alpha", False))

    def test_put_and_back(self):
        got = self.run_cmd("put", "--json", "later", "on", "--", "new")
        self.assertEqual((got["before"], got["said"]), ("off", "Put Story new in Read later"))
        self.assertIn("new", store.load(store.STATE, {})["later"])
        self.run_cmd("put", "--json", "later", got["before"], "--", "new")     # its undo
        self.assertNotIn("new", store.load(store.STATE, {})["later"])
        # Saved already: putting it there again changes nothing, and its undo leaves it there
        again = self.run_cmd("put", "--json", "saved", "on", "--", "bee")
        self.assertEqual(again["before"], "on")
        with self.assertRaises(SystemExit):
            self.run_cmd("put", "--json", "saved", "on", "--", "nope")

    def test_out_of_saved_and_back_after_a_prune(self):
        """Taken out of Saved, an old story stays for its undo though a fetch prunes meanwhile, and goes back to its
        place in the list, not to the top."""
        store.save(store.ITEMS, {**store.load(store.ITEMS, {}), "ancient": item("ancient", self.a, 24 * 90)})
        store.save(store.STATE, {"saved": {"ancient": 100, "bee": 200}})
        got = self.run_cmd("put", "--json", "saved", "off", "--", "ancient")
        self.assertEqual((got["before"], got["at"]), ("on", 100))
        with store.locked():
            state = store.load(store.STATE, {})
            store.save(store.ITEMS, store.prune(store.load(store.ITEMS, {}), state))
            store.save(store.STATE, state)
        self.assertIn("ancient", store.load(store.ITEMS, {}))
        self.run_cmd("put", "--json", "saved", got["before"], "--at", str(got["at"]), "--", "ancient")     # its undo
        self.assertEqual([x["id"] for x in self.run_cmd("items", "--json", "--in", "saved")["items"]], ["bee", "ancient"])
        # Past the hour, prune drops it as before
        state = store.load(store.STATE, {})
        state["saved"].pop("ancient")
        state["released"] = {"ancient": int(time.time() - store.RELEASE_KEEP - 1)}
        self.assertNotIn("ancient", store.prune(store.load(store.ITEMS, {}), state))

    def test_remove_forgets_the_etag(self):
        """Added again, the feed is fetched whole: with its old etag the server would answer 304 and it stayed empty."""
        store.save(store.FEED_STATE, {self.a: {"etag": "x", "modified": "y"}, self.b: {"etag": "z"}})
        self.run_cmd("remove-feed", "--json", "--", self.a)
        self.assertEqual(set(store.load(store.FEED_STATE, {})), {self.b})

    def test_local_asks(self):
        for url, want in (("http://127.0.0.1/feed", "yes"), ("localhost:8080/rss", "yes"), ("http://192.168.1.2/", "yes"),
                          ("https://93.184.215.14/feed", "no")):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                reader.main(["local", "--", url])
            self.assertEqual(buf.getvalue().strip(), want, url)

    def test_add_new_refuses_one_there(self):
        with mock.patch.object(reader, "find_feed", return_value=(A, {"title": "Alpha"})):
            with self.assertRaises(SystemExit) as e:
                self.run_cmd("add-new", "--json", "--", "a.example.invalid")
        self.assertIn("Already among the feeds: Alpha", str(e.exception))

    def test_add_new(self):
        c = "https://c.example.invalid/rss"
        with mock.patch.object(reader, "find_feed", return_value=(c, {"title": "Gamma - Latest"})), \
             mock.patch.object(fetch, "fetch_all", return_value={store.feed_id(c): {"new": 4}}) as fetched:
            got = self.run_cmd("add-new", "--json", "--", "c.example.invalid")
        self.assertEqual((got["id"], got["new"]), (store.feed_id(c), 4))
        self.assertEqual(fetched.call_count, 1)
        self.assertEqual([f["url"] for f in store.feeds()], [A, B, c])

    def test_remove_and_restore_in_place(self):
        got = self.run_cmd("remove-feed", "--json", "--", self.a)
        self.assertEqual((got["at"], got["title"], got["name"]), (0, "Alpha", "Alpha"))
        self.assertEqual([f["url"] for f in store.feeds()], [B])
        self.assertEqual(set(store.load(store.ITEMS, {})), {"bee"})
        with mock.patch.object(fetch, "fetch_all", return_value={self.a: {"new": 2}}):
            back = self.run_cmd("restore", "--json", "--", got["url"], str(got["at"]), got["title"])
        self.assertEqual((back["name"], back["new"]), ("Alpha", 2))
        self.assertEqual([(f["url"], f["title"]) for f in store.feeds()], [(A, "Alpha"), (B, "")])
        # A feed without a name of its own comes back without one
        gone = self.run_cmd("remove-feed", "--json", "--", B)
        with mock.patch.object(fetch, "fetch_all", return_value={}):
            self.run_cmd("restore", "--json", "--", gone["url"], str(gone["at"]), gone["title"])
        self.assertEqual([(f["url"], f["title"]) for f in store.feeds()], [(A, "Alpha"), (B, "")])

    def test_story_mark(self):
        self.assertEqual(self.run_cmd("story", "new")["mark"], "unseen")
        self.assertEqual(self.run_cmd("story", "old")["mark"], "seen")

    def test_feeds_counts(self):
        got = {f["name"]: f for f in self.run_cmd("feeds", "--json")}
        self.assertEqual((got["Alpha"]["count"], got["Alpha"]["unread"]), (2, 1))
        self.assertEqual(got["Beta Blog"]["unread"], 1)
        self.assertTrue(got["Alpha"]["newest"])


if __name__ == "__main__":
    unittest.main()
