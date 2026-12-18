#!/usr/bin/env python3
"""net.py and fetch.py against what a feed or its server may send: a link to the user's own files isn't read, a broken
HTTP reply fails that feed only (the others are fetched and every feed's state kept), and a small gzip reply that
unpacks to gigabytes is cut at the limit. reader.py remove takes a feed's stories with their text, saved ones apart.
On a throwaway home, with servers on 127.0.0.1 only."""

import gzip
import http.server
import os
import shutil
import socketserver
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="reader-net-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch  # noqa: E402
import net  # noqa: E402
import reader  # noqa: E402
import store  # noqa: E402

RSS = (b"<?xml version='1.0'?><rss version='2.0'><channel><title>Good</title><link>http://example.invalid/</link>"
       b"<item><title>One</title><guid>one</guid><description>Hello there, a short one.</description></item>"
       b"</channel></rss>")


def tearDownModule():
    shutil.rmtree(HOME, ignore_errors=True)


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/broken":          # no status line at all
            self.wfile.write(b"garbage\r\n\r\n")
            return
        if self.path == "/bomb":            # ~40 KB on the wire, 40 MB unpacked
            body = gzip.compress(b"\0" * (40 << 20))
            self.send_response(200)
            self.send_header("Content-Encoding", "gzip")
        else:
            body = RSS
            self.send_response(200)
            self.send_header("Content-Type", "application/rss+xml")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        cls.httpd.daemon_threads = True
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.httpd.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_only_the_web(self):
        secret = Path(HOME, "secret.html")
        secret.write_text("<p>a private key</p>")
        for url in ("file://" + str(secret), "ftp://127.0.0.1/x", "data:text/html,<p>x</p>"):
            with self.assertRaises(net.Error):
                net.get(url)
        with self.assertRaises(net.Error):
            fetch.read_page("file://" + str(secret))

    def test_broken_reply_fails_one_feed(self):
        store.save_feeds([{"url": self.base + "/good", "title": ""}, {"url": self.base + "/broken", "title": ""}])
        done = fetch.fetch_all()
        good, broken = store.feed_id(self.base + "/good"), store.feed_id(self.base + "/broken")
        self.assertEqual(done[good]["error"], "")
        self.assertTrue(done[broken]["error"])
        self.assertEqual(set(store.load(store.FEED_STATE, {})), {good, broken})

    def test_bomb_cut_at_the_limit(self):
        data = net.get(self.base + "/bomb", limit=1 << 20)[0]
        self.assertEqual(len(data), 1 << 20)


class Remove(unittest.TestCase):
    def test_stories_go_with_their_text(self):
        store.save_feeds([{"url": "http://example.invalid/feed", "title": "Gone"}])
        fid = store.feed_id("http://example.invalid/feed")
        items = {}
        for key in ("a", "b"):
            iid = store.item_id(fid, key)
            items[iid] = {"id": iid, "feed": fid, "published": 4102444800}
            store.save(store.content_path(iid), {"blocks": []})
        kept, gone = list(items)
        store.save(store.ITEMS, items)
        store.save(store.STATE, {"saved": {kept: 1}})
        with open(os.devnull, "w") as quiet:
            sys.stdout, real = quiet, sys.stdout
            try:
                reader.remove(fid)
            finally:
                sys.stdout = real
        self.assertTrue(os.path.exists(store.content_path(kept)))     # saved: stays
        self.assertFalse(os.path.exists(store.content_path(gone)))
        self.assertEqual(set(store.load(store.ITEMS, {})), {kept})


if __name__ == "__main__":
    unittest.main()
