#!/usr/bin/env python3
"""Read later (#5399): a story there outlives the store's 45 days and a removed feed, as a saved one does; it leaves the
queue by `unlater`, and `read-later` lists the queue the newest put there first. On a throwaway home."""

import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="reader-later-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reader  # noqa: E402
import store  # noqa: E402


def item(iid, feed, days):
    return {"id": iid, "feed": feed, "title": iid, "link": "https://example.invalid/" + iid,
            "published": int(time.time() - days * 86400)}


class LaterTest(unittest.TestCase):
    def setUp(self):
        store.save_feeds([{"url": "https://example.invalid/feed", "title": "F"}])
        self.fid = store.feed_id("https://example.invalid/feed")
        store.save(store.ITEMS, {i: item(i, self.fid, d) for i, d in (("old", 90), ("queued", 90), ("new", 1))})
        store.save(store.STATE, {})

    def run_cmd(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            reader.main(list(argv))
        return buf.getvalue()

    def test_prune_keeps_the_queue(self):
        reader.main(["later", "queued"])
        state = store.load(store.STATE, {})
        kept = store.prune(store.load(store.ITEMS, {}), state)
        self.assertEqual(set(kept), {"queued", "new"})

    def test_removed_feed_keeps_the_queue(self):
        reader.main(["later", "queued"])
        with contextlib.redirect_stdout(io.StringIO()):
            reader.main(["remove", self.fid])
        self.assertEqual(set(store.load(store.ITEMS, {})), {"queued"})

    def test_listing_newest_first_and_unlater(self):
        reader.main(["later", "new"])
        state = store.load(store.STATE, {})
        state["later"]["queued"] = state["later"]["new"] + 5      # put there later
        store.save(store.STATE, state)
        rows = json.loads(self.run_cmd("read-later", "--json"))
        self.assertEqual([r["id"] for r in rows], ["queued", "new"])
        view = json.loads(self.run_cmd("view"))
        self.assertTrue(all(x["later"] for x in view["items"] if x["id"] in ("queued", "new")))
        reader.main(["unlater", "queued"])
        self.assertEqual([r["id"] for r in json.loads(self.run_cmd("read-later", "--json"))], ["new"])

    def test_unknown_id_refused(self):
        with self.assertRaises(SystemExit):
            reader.main(["later", "typo123"])
        self.assertNotIn("typo123", store.load(store.STATE, {}).get("later", {}))


if __name__ == "__main__":
    unittest.main()
