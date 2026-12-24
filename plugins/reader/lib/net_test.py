#!/usr/bin/env python3
"""net.py and fetch.py against what a feed or its server may send: a link to the user's own files isn't read, a broken
HTTP reply fails that feed only (the others are fetched and every feed's state kept), and a small gzip reply that
unpacks to gigabytes is cut at the limit. A public feed's links, pictures and redirects never reach this machine or the
local network (one the user added there may), and a server that drips its reply is cut off at the deadline.
reader.py remove takes a feed's stories with their text, saved ones apart.
On a throwaway home, with servers on 127.0.0.1 and 127.0.0.2 only."""

import gzip
import http.server
import os
import shutil
import socket
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="reader-net-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
for k in [k for k in os.environ if k.lower().endswith("_proxy")]:      # the socket's own address is what is checked
    del os.environ[k]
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


HITS = []          # paths asked of 127.0.0.2, the "local network" in Inward


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        HITS.append((self.server.server_address[0], self.path))
        if self.path.startswith("/to/"):     # a redirect to what follows
            self.send_response(302)
            self.send_header("Location", self.path[4:].replace("_", "/"))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path == "/slowredir":       # a redirect whose headers drip on past the deadline (then /drip)
            try:
                self.wfile.write(b"HTTP/1.1 302 Found\r\nLocation: /drip\r\nContent-Length: 0\r\n")
                for _ in range(20):
                    self.wfile.write(b"X-Pad: y\r\n")
                    self.wfile.flush()
                    time.sleep(0.5)
                self.wfile.write(b"\r\n")
            except OSError:
                pass
            self.close_connection = True
            return
        if self.path == "/drip":            # headers, then a byte every half second for a minute
            self.send_response(200)
            self.send_header("Content-Length", "120")
            self.end_headers()
            for _ in range(120):
                try:
                    self.wfile.write(b"x")
                    self.wfile.flush()
                except OSError:
                    return
                time.sleep(0.5)
            return
        if self.path == "/linked":          # a feed whose story and picture are on the "local network"
            inner = "http://127.0.0.2:%d" % self.server.inner_port
            body = ("<?xml version='1.0'?><rss version='2.0'><channel><title>L</title><item><title>In</title>"
                    "<guid>in</guid><link>%s/page</link><enclosure url='%s/pic.jpg' type='image/jpeg'/>"
                    "<description>Short.</description></item></channel></rss>" % (inner, inner)).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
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
        data = net.get(self.base + "/bomb", limit=1 << 20, local=True)[0]
        self.assertEqual(len(data), 1 << 20)


class Inward(unittest.TestCase):
    """127.0.0.1 plays a public server (net.public says so here), 127.0.0.2 the local network."""

    @classmethod
    def setUpClass(cls):
        cls.servers = []
        for host in ("127.0.0.2", "127.0.0.1"):
            s = socketserver.ThreadingTCPServer((host, 0), Handler)
            s.daemon_threads = True
            threading.Thread(target=s.serve_forever, daemon=True).start()
            cls.servers.append(s)
        cls.servers[1].inner_port = cls.servers[0].server_address[1]
        cls.outer = "http://127.0.0.1:%d" % cls.servers[1].server_address[1]
        cls.inner = "http://127.0.0.2:%d" % cls.servers[0].server_address[1]
        cls.real_public = net.public
        net.public = lambda ip: ip == "127.0.0.1" or cls.real_public(ip)

    @classmethod
    def tearDownClass(cls):
        net.public = cls.real_public
        for s in cls.servers:
            s.shutdown()
            s.server_close()

    def setUp(self):
        HITS.clear()

    def inner_hits(self):
        return [p for host, p in HITS if host == "127.0.0.2"]

    def test_not_in(self):
        with self.assertRaisesRegex(net.Error, "local address"):
            net.get(self.inner + "/x")
        for to in (self.inner + "/x", "ftp://127.0.0.2/x", "file:///etc/passwd"):
            with self.assertRaises(net.Error):
                net.get(self.outer + "/to/" + to.replace("/", "_"))
        self.assertEqual(self.inner_hits(), [])

    def test_checked_where_it_connects(self):
        # A name that looked public when checked and leads in when connected (DNS rebinding): the socket's address
        real = net.is_local
        net.is_local = lambda url: False
        try:
            with self.assertRaisesRegex(net.Error, "local address"):
                net.get(self.inner + "/x")
        finally:
            net.is_local = real
        self.assertEqual(self.inner_hits(), [])

    def test_feeds_links_not_followed_in(self):
        store.save_feeds([{"url": self.outer + "/linked", "title": ""}])
        fetch.fetch_all()
        self.assertEqual(self.inner_hits(), [])
        self.assertTrue(store.load(store.ITEMS, {}))            # the story is there, without its page and picture
        store.save_feeds([])

    def test_checked_with_no_proxy_alone(self):
        # no_proxy alone isn't a proxy: the connection is direct, and its address is checked
        os.environ["no_proxy"] = "localhost"
        try:
            self.test_checked_where_it_connects()
        finally:
            del os.environ["no_proxy"]

    def test_public_feed_cant_say_it_is_local(self):
        # Its DNS may say local (every address, or one answer then another); the server it reaches is public: refused,
        # and its links aren't read with the local network open
        real = net.is_local
        net.is_local = lambda url: True
        try:
            with self.assertRaisesRegex(net.Error, "Not on the local network"):
                net.get(self.outer + "/good", local=True, pin=True)
            store.save_feeds([{"url": self.outer + "/linked", "title": ""}])
            done = fetch.fetch_all()
            store.save_feeds([])
        finally:
            net.is_local = real
        self.assertIn("Not on the local network", list(done.values())[0]["error"])
        self.assertEqual(self.inner_hits(), [])

    def test_users_own_local_feed(self):
        # One the user added on the local network is theirs: it and what it points at are read
        self.assertEqual(net.get(self.inner + "/good", local=True, pin=True)[0][:5], b"<?xml")
        self.assertTrue(net.is_local(self.inner + "/good"))
        self.assertFalse(net.is_local(self.outer + "/good"))

    def test_dripping_server_cut_off(self):
        real, net.DEADLINE = net.DEADLINE, 1.5
        try:
            start = time.monotonic()
            with self.assertRaisesRegex(net.Error, "Too slow"):
                net.get(self.outer + "/drip")
            self.assertLess(time.monotonic() - start, 5)
        finally:
            net.DEADLINE = real

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_dripping_tls_server_cut_off(self):
        # Over https the connection is TLS's by then, not the socket that was made
        key, cert = HOME + "/key.pem", HOME + "/cert.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost",
                        "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", key, "-out", cert],
                       check=True, capture_output=True)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)

        def drip():
            try:
                with ctx.wrap_socket(server.accept()[0], server_side=True) as s:
                    s.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n")
                    for _ in range(100):
                        s.sendall(b"x")
                        time.sleep(0.1)
            except OSError:
                pass
        t = threading.Thread(target=drip, daemon=True)
        t.start()
        real, net.DEADLINE = net.DEADLINE, 1.5
        os.environ["SSL_CERT_FILE"] = cert
        try:
            start = time.monotonic()
            with self.assertRaisesRegex(net.Error, "Too slow"):
                net.get("https://127.0.0.1:%d/" % server.getsockname()[1])
            self.assertLess(time.monotonic() - start, 5)
        finally:
            net.DEADLINE = real
            del os.environ["SSL_CERT_FILE"]
        t.join(10)

    def test_no_redirect_after_the_deadline(self):
        # A redirect whose headers end after the deadline isn't followed to a server that drips on
        real, net.DEADLINE = net.DEADLINE, 1.5
        try:
            start = time.monotonic()
            with self.assertRaisesRegex(net.Error, "Too slow"):
                net.get(self.outer + "/slowredir")
            self.assertLess(time.monotonic() - start, 5)
        finally:
            net.DEADLINE = real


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
