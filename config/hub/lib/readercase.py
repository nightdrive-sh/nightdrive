"""Reader's part of two devices for the sync tests (reader_sync_test.py, reader_lost_sync_test.py; #6375): each a throwaway home
with the reader command and stories made up and written in, and the Hub in memory (testhub.py)."""
import hashlib
import json
import os
import subprocess
import sys
import time
import unittest

import devices
import testhub

HERE = os.path.dirname(os.path.abspath(__file__))
READER = os.path.join(HERE, "../../../plugins/reader/lib/reader.py")
NEWS, BLOG = "https://news.invalid/feed", "https://blog.invalid/feed"


def sha(text, n):
    return hashlib.sha1(text.encode()).hexdigest()[:n]


def feed_id(url):
    return sha(url, 10)


def story(url, key, days=1):
    """A story's id, as store.item_id makes it, and its item"""
    iid, t = sha(feed_id(url) + "\n" + key, 16), int(time.time() - days * 86400)
    return iid, {"id": iid, "feed": feed_id(url), "title": "Story " + key, "link": "https://news.invalid/" + key,
                 "author": "", "published": t, "summary": "Short.", "fetched": t, "words": 200, "partial": False,
                 "image": {"path": "/nowhere/x.jpg", "w": 900, "h": 600, "url": "https://news.invalid/%s.jpg" % key}}


ONE, TWO, OLD = (story(NEWS, "one"), story(NEWS, "two"), story(NEWS, "old", 90))


class Reader:
    """The reader command on a device, and its files."""

    def __init__(self, device):
        self.home, self.env = device.home, device.env
        os.makedirs(os.path.join(self.home, ".cache/nightdrive"))
        with open(os.path.join(self.home, ".cache/nightdrive/plugins"), "w") as f:
            f.write("reader\n")
        self.state = os.path.join(self.home, ".local/share/reader/state.json")
        self.feeds = os.path.join(self.home, ".config/reader/feeds.json")
        self.items = os.path.join(self.home, ".local/share/reader/items.json")
        self.folder = os.path.join(self.home, ".local/share/nightdrive/reader")

    def __call__(self, *args):
        r = subprocess.run([sys.executable, READER, *args], env=self.env, capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError("reader %s: %s" % (" ".join(args), r.stderr))
        return r.stdout

    def write(self, path, doc):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(doc if isinstance(doc, str) else json.dumps(doc))

    def read(self, path):
        with open(path) as f:
            return json.load(f)

    def subscribed(self, *urls):
        """feeds.json as an earlier Reader left it"""
        self.write(self.feeds, {"feeds": [{"url": u, "title": u.split("/")[2].split(".")[0]} for u in urls]})

    def has(self, *stories):
        have = self.read(self.items) if os.path.exists(self.items) else {}
        self.write(self.items, {**have, **dict(stories)})

    def text(self, iid, words, src=""):
        """The story's text in the cache, as the fetch keeps it"""
        blocks = [{"t": "p", "h": words}] + ([{"t": "img", "src": src, "path": "/nowhere/p.jpg", "iw": 9, "ih": 9}] if src else [])
        self.write(os.path.join(self.home, ".cache/reader/content/%s.json" % iid),
                   {"blocks": blocks, "source": "page", "imaged": True, "deduped": True})

    def view(self):
        return json.loads(self("view"))

    def names(self):
        return [f["title"] for f in self.view()["feeds"]]

    def marked(self, key):
        return sorted(x["title"][6:] for x in self.view()["items"] if x[key])

    def listed(self, which):
        return [x["title"][6:] for x in json.loads(self(which, "--json"))]


class Case(unittest.TestCase):
    def setUp(self):
        self.url = self.start_hub()
        self.a, self.b = devices.Device("a"), devices.Device("b")
        for d in (self.a, self.b):
            self.addCleanup(d.close)
        self.ra, self.rb = Reader(self.a), Reader(self.b)

    def start_hub(self):
        self.hub = testhub.TestHub()
        self.addCleanup(self.hub.stop)
        return self.hub.url

    def join(self):
        for d in (self.a, self.b):
            d.run("join", self.url)

    def both(self):
        return self.ra, self.rb

    def start(self):
        """Both with the same feed and stories, joined"""
        for r in self.both():
            r.subscribed(NEWS, BLOG)
            r.has(ONE, TWO)
        self.join()
        self.round()

    def sync(self, d):
        r = d.sync()["collections"]["reader"]
        self.assertFalse(r["error"] or r["skipped"] or r["kept_both"], r)
        return r

    def round(self):
        """Both synced until each has the other's changes, and then nothing more goes either way."""
        for d in (self.a, self.b, self.a):
            self.sync(d)
        for d in (self.a, self.b):
            r = self.sync(d)
            self.assertEqual((r["sent"], r["fetched"], r["deleted_there"], r["deleted_here"]), (0, 0, 0, 0), r)
