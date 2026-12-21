#!/usr/bin/env python3
"""fetch.py and store.sweep against what a feed may hold and what may happen meanwhile: a page nested thousands deep, or
one that fails to read in a way no one expected, costs only that story or that feed; a story older than the store keeps
isn't new at every fetch (its page isn't read again and again); a feed removed while it is fetched doesn't come back as
orphan stories; the cache's pictures and texts that no story has go, once a day; a feed's older stories, whose feed picture
is only a thumbnail, get their page's picture even when the newer ones before them needed no page (IGN's, #5646).
On a throwaway home, with a server on 127.0.0.1 only."""

import http.server
import os
import shutil
import socketserver
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="reader-fetch-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import article  # noqa: E402
import fetch  # noqa: E402
import reader  # noqa: E402
import store  # noqa: E402

DEEP = "<html><body>" + "<div>" * 30000 + "<p>%s</p>" % ("Deep words here. " * 40) + "</div>" * 30000 + "</body></html>"
HITS = []
WORDS = "<p>%s</p>" % ("Words of a whole story. " * 40)     # past fetch.FULL_WORDS: the feed's text is the story


def png(w, h):
    """A PNG's header, as much of it as images.size reads."""
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", w, h) + b"\x08\x02\x00\x00\x00"


def ign(base, new, old, logo=0):
    """A feed as IGN's: every story's whole text, the new ones with a big picture, the old ones with a thumbnail only
    (160 × 90), whose pages have the big one (og:image), and the last logo ones with a thumbnail whose pages name only
    the site's logo"""
    out = ""
    for i in range(new + old + logo):
        pic = "%s/pic/%s%d.png" % (base, "big" if i < new else "thumb", i)
        out += ("<item><title>s%d</title><guid>s%d</guid><link>%s/ign-page/%d</link><pubDate>%s</pubDate>"
                "<content:encoded><![CDATA[<img src='%s'/>%s]]></content:encoded></item>" % (
                    i, i, base, i, time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime(time.time() - 3600 * (i + 1))),
                    pic, WORDS))
    return ("<?xml version='1.0'?><rss version='2.0' xmlns:content='http://purl.org/rss/1.0/modules/content/'><channel>"
            "<title>I</title><link>%s/</link>%s</channel></rss>" % (base, out)).encode()


def rss(base, *items):
    """items: (key, days old, or None for no date)"""
    out = ""
    for key, days in items:
        date = "" if days is None else "<pubDate>%s</pubDate>" % time.strftime(
            "%a, %d %b %Y %H:%M:%S +0000", time.gmtime(time.time() - days * 86400))
        out += ("<item><title>%s</title><guid>%s</guid><link>%s/page/%s</link>%s"
                "<description>Short.</description></item>" % (key, key, base, key, date))
    return ("<?xml version='1.0'?><rss version='2.0'><channel><title>T</title><link>%s/</link>%s</channel></rss>"
            % (base, out)).encode()


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        HITS.append(self.path)
        base = "http://127.0.0.1:%d" % self.server.server_address[1]
        if self.path == "/ign":
            body, kind = ign(base, fetch.PAGES_PER_FEED + 2, 2, 2), "application/rss+xml"
        elif self.path.startswith("/pic/"):
            body, kind = png(*((1280, 720) if "/big" in self.path else (160, 90))), "image/png"
        elif self.path.startswith("/ign-page/"):
            n = int(self.path.rsplit("/", 1)[1])
            pic = "logo" if n >= fetch.PAGES_PER_FEED + 4 else "page%d" % n
            body, kind = ("<html><head><meta property='og:image' content='%s/pic/big-%s.png'></head><body><article>%s"
                          "</article></body></html>" % (base, pic, WORDS)).encode(), "text/html"
        elif self.path == "/old":
            body, kind = rss(base, ("fresh", 1), ("old", 400)), "application/rss+xml"
        elif self.path == "/many":
            body, kind = rss(base, *[("m%d" % i, i) for i in range(5)], ("undated", None)), "application/rss+xml"
        elif self.path.startswith("/feed"):
            body, kind = rss(base, (self.path[1:], 1)), "application/rss+xml"
        elif self.path == "/page/feed-deep":
            body, kind = DEEP.encode(), "text/html"
        else:
            body, kind = ("<html><body><article><p>%s</p></article></body></html>" % ("Some words. " * 80)).encode(), "text/html"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def setUpModule():
    global httpd, BASE
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    BASE = "http://127.0.0.1:%d" % httpd.server_address[1]


def tearDownModule():
    httpd.shutdown()
    httpd.server_close()
    shutil.rmtree(HOME, ignore_errors=True)


def fresh_store():
    for d in (store.CONFIG_DIR, store.DATA_DIR, store.CACHE_DIR):
        shutil.rmtree(d, ignore_errors=True)
    HITS.clear()


class Fetch(unittest.TestCase):
    def setUp(self):
        fresh_store()

    def by_feed(self, url):
        fid = store.feed_id(url)
        return {k: v for k, v in store.load(store.ITEMS, {}).items() if v["feed"] == fid}

    def test_deep_page_reads(self):
        store.save_feeds([{"url": BASE + "/feed-deep", "title": ""}])
        done = fetch.fetch_all()
        self.assertEqual(done[store.feed_id(BASE + "/feed-deep")]["error"], "")
        [it] = self.by_feed(BASE + "/feed-deep").values()
        self.assertFalse(it["partial"])                       # the page's text, found down there
        self.assertIn("Deep words", store.load(store.content_path(it["id"]), {})["blocks"][0]["h"])

    def test_unexpected_failure_is_one_feeds(self):
        # A page that fails to read: that story without its text. A feed that fails anyhow: that feed's error only,
        # the others fetched and every feed's state saved.
        store.save_feeds([{"url": BASE + "/feed-a", "title": ""}, {"url": BASE + "/feed-b", "title": ""}])
        real_page, real_parse = article.from_page, fetch.feedparse.parse

        def boom(*a):
            raise RecursionError("maximum recursion depth exceeded")

        def parse(data, url):
            if url.endswith("/feed-b"):
                raise ValueError("a feed no one expected")
            return real_parse(data, url)
        article.from_page, fetch.feedparse.parse = boom, parse
        try:
            done = fetch.fetch_all()
        finally:
            article.from_page, fetch.feedparse.parse = real_page, real_parse
        a, b = store.feed_id(BASE + "/feed-a"), store.feed_id(BASE + "/feed-b")
        self.assertEqual(done[a]["error"], "")
        self.assertIn("a feed no one expected", done[b]["error"])
        self.assertEqual(len(self.by_feed(BASE + "/feed-a")), 1)
        self.assertEqual(set(store.load(store.FEED_STATE, {})), {a, b})

    def test_thumbnail_gets_the_pages_picture(self):
        store.save_feeds([{"url": BASE + "/ign", "title": ""}])
        fetch.fetch_all()
        items = {v["title"]: v for v in self.by_feed(BASE + "/ign").values()}
        new = fetch.PAGES_PER_FEED + 2
        self.assertEqual(len(items), new + 4)
        for i in range(new):                                  # the feed's own picture, and no page read for it
            self.assertEqual(items["s%d" % i]["image"]["url"], "%s/pic/big%d.png" % (BASE, i))
        for i in (new, new + 1):                              # the thumbnail passed over for the page's
            self.assertEqual(items["s%d" % i]["image"]["url"], "%s/pic/big-page%d.png" % (BASE, i))
            self.assertEqual((items["s%d" % i]["image"]["w"], items["s%d" % i]["image"]["h"]), (1280, 720))
        self.assertEqual(sorted(h for h in HITS if h.startswith("/ign-page/")),
                         sorted("/ign-page/%d" % i for i in range(new, new + 4)))
        for i in (new + 2, new + 3):                          # the site's logo, two stories': no picture of theirs
            self.assertIsNone(items["s%d" % i]["image"])
        st = store.load(store.FEED_STATE, {})[store.feed_id(BASE + "/ign")]
        self.assertEqual(st["placeholders"], [BASE + "/pic/big-logo.png"])

    def test_old_story_not_new_again(self):
        store.save_feeds([{"url": BASE + "/old", "title": ""}])
        fetch.fetch_all()
        fetch.fetch_all()
        self.assertEqual([v["title"] for v in self.by_feed(BASE + "/old").values()], ["fresh"])
        self.assertEqual(HITS.count("/page/fresh"), 1)        # read once, at the first fetch
        self.assertNotIn("/page/old", HITS)                    # never: it is past what the store keeps
        self.assertEqual(sorted(os.listdir(store.CONTENT_DIR)), [next(iter(self.by_feed(BASE + "/old"))) + ".json"])

    def test_dropped_not_new_again(self):
        # Too many for the store (KEEP_PER_FEED, 3 here), and an undated story once its 45 days are up: dropped,
        # and not new again while the feed still lists them
        keep, store.KEEP_PER_FEED = store.KEEP_PER_FEED, 3
        try:
            store.save_feeds([{"url": BASE + "/many", "title": ""}])
            fetch.fetch_all()
            items = store.load(store.ITEMS, {})
            self.assertEqual(sorted(v["title"] for v in items.values()), ["m0", "m1", "undated"])
            undated = next(k for k, v in items.items() if v["title"] == "undated")
            items[undated]["published"] = int(time.time()) - (store.KEEP_DAYS + 1) * 86400
            store.save(store.ITEMS, items)
            fetch.fetch_all()                       # nothing new: prune drops the undated one
            HITS.clear()
            fetch.fetch_all()
            fetch.fetch_all()
        finally:
            store.KEEP_PER_FEED = keep
        self.assertEqual(sorted(v["title"] for v in self.by_feed(BASE + "/many").values()), ["m0", "m1"])
        self.assertEqual([h for h in HITS if h.startswith("/page/")], [])
        self.assertIn(undated, store.load(store.STATE, {})["gone"])

    def test_removed_while_fetched(self):
        url = BASE + "/feed-gone"
        store.save_feeds([{"url": url, "title": ""}])
        real = fetch.read_page

        def removing(link, *a, **kw):
            page = real(link, *a, **kw)
            sys.stdout, out = open(os.devnull, "w"), sys.stdout
            try:
                reader.remove(store.feed_id(url))               # the user removes it while its pages are read
            finally:
                sys.stdout.close()
                sys.stdout = out
            return page
        fetch.read_page = removing
        try:
            fetch.fetch_all()
        finally:
            fetch.read_page = real
        self.assertEqual(self.by_feed(url), {})
        self.assertEqual(os.listdir(store.CONTENT_DIR) if os.path.isdir(store.CONTENT_DIR) else [], [])


class Sweep(unittest.TestCase):
    def setUp(self):
        fresh_store()

    def test_unused_go_once_a_day(self):
        os.makedirs(store.IMAGE_DIR)
        old = time.time() - 3 * 86400
        files = {}
        for name in ("hero.jpg", "inline.png", "gone.jpg", "new.jpg", "tried.none", "tried-long-ago.none"):
            files[name] = os.path.join(store.IMAGE_DIR, name)
            Path(files[name]).write_bytes(b"x")
            os.utime(files[name], (old, old))
        os.utime(files["new.jpg"])                                      # just fetched: a fetch may still merge it
        ago = time.time() - (store.KEEP_DAYS + 1) * 86400
        os.utime(files["tried-long-ago.none"], (ago, ago))
        store.save(store.ITEMS, {"a": {"id": "a", "feed": "f", "image": {"path": files["hero.jpg"]}}})
        store.save(store.content_path("a"), {"blocks": [{"t": "img", "path": files["inline.png"]}]})
        orphan = store.content_path("b")
        store.save(orphan, {"blocks": []})
        os.utime(orphan, (old, old))
        store.sweep()
        left = sorted(os.listdir(store.IMAGE_DIR))
        self.assertEqual(left, ["hero.jpg", "inline.png", "new.jpg", "tried.none"])
        self.assertFalse(os.path.exists(orphan))
        self.assertTrue(os.path.exists(store.content_path("a")))
        # Not again the same day
        os.utime(files["new.jpg"], (old, old))
        store.sweep()
        self.assertIn("new.jpg", os.listdir(store.IMAGE_DIR))
        store.sweep(now=time.time() + store.SWEEP_EVERY + 1)
        self.assertNotIn("new.jpg", os.listdir(store.IMAGE_DIR))


if __name__ == "__main__":
    unittest.main()
