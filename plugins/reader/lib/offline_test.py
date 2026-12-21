#!/usr/bin/env python3
"""Reader offline (#5580, offline.py): a fetch keeps every new story's text and its pictures in the cache, so they open
with the server gone; a fetch that reaches no feed is Reader offline (no error on the feeds, the view says so) until
one does; the cache keeps to its limit, the oldest going first, saved stories always staying; the texts kept in the
data folder before move to the cache.
On a throwaway home, with a server on 127.0.0.1 only."""

import contextlib
import http.server
import io
import json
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

HOME = tempfile.mkdtemp(prefix="reader-offline-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch  # noqa: E402
import offline  # noqa: E402
import reader  # noqa: E402
import store  # noqa: E402

STORIES = 12            # more than fetch.PAGES_PER_FEED: the last ones' pages are read by offline.run alone
HITS = []


def png(w=400, h=300, pad=0):
    """A PNG's header with w × h, and pad bytes after it: images.py reads only the header."""
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", w, h) + b"\x08\x02\0\0\0" + b"\0" * (4 + pad)


def rss(base, n, days=1):
    out = ""
    for i in range(n):
        date = time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime(time.time() - days * 86400 - i * 3600))
        out += ("<item><title>Story %d</title><guid>s%d</guid><link>%s/page/s%d</link><pubDate>%s</pubDate>"
                "<description>Short.</description></item>" % (i, i, base, i, date))
    return ("<?xml version='1.0'?><rss version='2.0'><channel><title>T</title><link>%s/</link>%s</channel></rss>"
            % (base, out)).encode()


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        HITS.append(self.path)
        base = "http://127.0.0.1:%d" % self.server.server_address[1]
        if self.path.startswith("/feed"):
            body, kind = rss(base, STORIES), "application/rss+xml"
        elif self.path.startswith("/page/"):
            key = self.path.rsplit("/", 1)[1]
            body = ("<html><body><article><p>%s</p><figure><img src='/pic/%s.png'></figure><p>%s</p></article></body>"
                    "</html>" % ("Words of %s. " % key * 60, key, "More words. " * 30)).encode()
            kind = "text/html"
        elif self.path.startswith("/pic/"):
            body, kind = png(pad=SERVER.get("pad", 0)), "image/png"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


SERVER = {}


def start():
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", SERVER.get("port", 0)), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    SERVER.update(httpd=httpd, port=httpd.server_address[1])
    return "http://127.0.0.1:%d" % SERVER["port"]


def stop():
    SERVER["httpd"].shutdown()
    SERVER["httpd"].server_close()


def setUpModule():
    socketserver.TCPServer.allow_reuse_address = True


def tearDownModule():
    shutil.rmtree(HOME, ignore_errors=True)


def view():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        reader.view()
    return json.loads(buf.getvalue())


def article(iid):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        reader.article_cmd(iid)
    return json.loads(buf.getvalue())


class Offline(unittest.TestCase):
    def setUp(self):
        for d in (store.CONFIG_DIR, store.DATA_DIR, store.CACHE_DIR):
            shutil.rmtree(d, ignore_errors=True)
        HITS.clear()
        SERVER.clear()
        self.base = start()
        self.addCleanup(lambda: SERVER.get("httpd") and stop())
        store.save_feeds([{"url": self.base + "/feed", "title": "T"}])

    def items(self):
        return store.load(store.ITEMS, {})

    def fetched(self):
        fetch.fetch_all()
        return offline.run()

    def test_fetch_keeps_texts_and_pictures_and_they_open_offline(self):
        got = self.fetched()
        items = self.items()
        # fetch read the first stories' pages (fetch.PAGES_PER_FEED), offline.run the rest's and every picture
        self.assertEqual((got["ready"], got["failed"]), (STORIES, 0))
        self.assertEqual(len(items), STORIES)
        for iid in items:
            self.assertTrue(offline.ready(iid), iid)
        # The text is in the cache, not the data folder the backup takes
        self.assertTrue(store.content_path(next(iter(items))).startswith(store.CACHE_DIR))
        stop()
        SERVER.pop("httpd")
        HITS.clear()
        for iid, it in items.items():
            a = article(iid)
            self.assertFalse(a["error"], iid)
            words = " ".join(b.get("h", "") for b in a["blocks"])
            key = it["link"].rsplit("/", 1)[1]
            self.assertIn("Words of %s." % key, words)
            pics = [b for b in a["blocks"] if b["t"] == "img"]
            self.assertEqual(len(pics), 1, iid)
            self.assertTrue(os.path.exists(pics[0]["path"]))
        self.assertEqual(HITS, [])

    def test_no_network_is_offline_without_feed_errors(self):
        fetch.fetch_all()
        fid = store.feed_id(self.base + "/feed")
        before = store.load(store.FEED_STATE, {})[fid]
        stop()
        SERVER.pop("httpd")
        fetch.fetch_all()
        self.assertTrue(offline.since())
        self.assertEqual(store.load(store.FEED_STATE, {})[fid], before)     # no error on the feed
        v = view()
        self.assertTrue(v["offline"])
        self.assertEqual(v["feeds"][0]["error"], "")
        self.assertEqual(len(v["items"]), STORIES)
        self.assertEqual(offline.run()["ready"], 0)                         # nothing tried meanwhile
        start()                                                             # the network back: the same port
        fetch.fetch_all()
        self.assertFalse(offline.since())
        self.assertFalse(view()["offline"])

    def test_a_picture_missed_offline_is_fetched_later(self):
        fetch.fetch_all()
        iid = next(iter(self.items()))
        port = SERVER["port"]
        stop()
        SERVER.pop("httpd")
        data = fetch.article_text(self.items()[iid])
        self.assertTrue(data["down"])
        self.assertFalse(offline.ready(iid))
        # Not taken for the hero's copy while it isn't there: that is told once it has come
        self.assertFalse(store.load(store.content_path(iid), {}).get("deduped"))
        self.assertFalse(any(b["t"] == "img" and "path" not in b for b in article(iid)["blocks"]))  # no empty frame
        SERVER["port"] = port
        start()
        offline.run()
        self.assertTrue(offline.ready(iid))

    def test_days_limit_trims_the_old_but_not_saved_ones(self):
        self.fetched()
        items = self.items()
        old = sorted(items.values(), key=lambda it: it["published"])
        old_kept, old_gone = old[0]["id"], old[1]["id"]
        reader.mark([old_kept], "saved", True)
        store.save(offline.SETTINGS, {"offlineDays": 30})
        offline.trim(now=time.time() + 31 * 86400)     # every story past 30 days now
        self.assertTrue(offline.ready(old_kept))
        self.assertFalse(os.path.exists(store.content_path(old_gone)))
        # Trimmed stays trimmed: the next run doesn't fetch it again
        HITS.clear()
        offline.prefetch()
        self.assertEqual(HITS, [])
        self.assertFalse(os.path.exists(store.content_path(old_gone)))

    def test_size_limit_drops_the_oldest_first(self):
        SERVER["pad"] = 300 * 1024          # each story's picture 300 KB: 12 of them are 3.6 MB
        self.fetched()
        items = sorted(self.items().values(), key=lambda it: it["published"], reverse=True)
        self.assertTrue(all(offline.ready(it["id"]) for it in items))
        store.save(offline.SETTINGS, {"offlineMB": 1})
        dropped = offline.trim()
        kept = [it["id"] for it in items if offline.ready(it["id"])]
        self.assertEqual(kept, [it["id"] for it in items[:len(kept)]])     # the newest stay
        self.assertTrue(1 <= len(kept) <= 3, kept)
        self.assertEqual(dropped, STORIES - len(kept))
        size = sum(os.path.getsize(os.path.join(d, f)) for d in (store.CONTENT_DIR, store.IMAGE_DIR)
                   for f in os.listdir(d))
        self.assertLessEqual(size, 1024 * 1024)
        self.assertEqual(len(view()["items"]), STORIES)    # the stories themselves stay in the list

    def test_one_feed_gone_is_its_error_not_offline(self):
        store.save_feeds([{"url": self.base + "/feed", "title": "T"}, {"url": "http://127.0.0.1:9/feed", "title": "D"}])
        dead = store.feed_id("http://127.0.0.1:9/feed")
        fetch.fetch_all({dead})                 # `reader add`, `fetch ID`: one feed alone tells nothing of the network
        self.assertFalse(offline.since())
        self.assertTrue(store.load(store.FEED_STATE, {})[dead]["error"])
        fetch.fetch_all()
        self.assertFalse(offline.since())

    def test_only_the_networks_failures_are_unreachable(self):
        import errno
        import socket
        import ssl
        import urllib.error
        import net
        for e, want in ((urllib.error.URLError(socket.gaierror(-2, "Name or service not known")), True),
                        (urllib.error.URLError(ConnectionRefusedError(111, "refused")), True),
                        (TimeoutError("timed out"), True),
                        (OSError(errno.ENETUNREACH, "Network is unreachable"), True),
                        (urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate has expired")), False),
                        (ConnectionResetError(104, "reset"), False),
                        (ValueError("bad"), False)):
            self.assertEqual(net.unreachable(e), want, repr(e))

    def test_saved_texts_are_copied_for_the_backup(self):
        self.fetched()
        iid, other = list(self.items())[:2]
        reader.mark([iid], "saved", True)
        offline.trim()
        self.assertTrue(os.path.exists(store.saved_path(iid)))
        self.assertFalse(os.path.exists(store.saved_path(other)))
        self.assertTrue(store.saved_path(iid).startswith(store.DATA_DIR))
        os.remove(store.content_path(iid))      # the cache lost (a restore from the backup, which leaves it out)
        stop()
        SERVER.pop("httpd")
        self.assertIn("Words of", " ".join(b.get("h", "") for b in article(iid)["blocks"]))
        reader.mark([iid], "saved", False)
        offline.trim()
        self.assertFalse(os.path.exists(store.saved_path(iid)))

    def test_bad_settings_are_the_defaults(self):
        store.save(offline.SETTINGS, {"offlineDays": "x", "offlineMB": -1})
        self.assertEqual(offline.limits(), (offline.DAYS, offline.MB))

    def test_old_texts_move_to_the_cache(self):
        os.makedirs(store.OLD_CONTENT)
        with open(os.path.join(store.OLD_CONTENT, "abc.json"), "w") as f:
            json.dump({"blocks": []}, f)
        store._moved = False
        self.assertTrue(os.path.exists(store.content_path("abc")))
        self.assertFalse(os.path.exists(store.OLD_CONTENT))


if __name__ == "__main__":
    unittest.main()
