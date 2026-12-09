"""The Hub's requests (client.py) against the in-memory Hub (testhub.py): 409 with the Hub's state, tombstones,
paging, names in URLs, another Hub at the address, a Hub out of reach or stopped behind its proxy, and a file sent
over a slow uplink.

    python3 config/hub/lib/client_test.py
"""
import http.server
import os
import socket
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hc  # noqa: E402
import manifest as mf  # noqa: E402
import testhub  # noqa: E402


def h(b):
    return mf.data_hash(b)


class ClientTest(unittest.TestCase):
    def setUp(self):
        self.hub = testhub.TestHub()
        self.c = hc.Client(self.hub.url)

    def tearDown(self):
        self.c.close()
        self.hub.stop()

    def test_info(self):
        self.assertEqual(self.c.info()["server"], self.hub.mem.server_id)

    def test_write_conflict_and_read(self):
        r = self.c.put("tasks", "l/a.ics", b"one", 0, h(b"one"))
        self.assertEqual((r["version"], r["changed"]), (1, True))
        self.c.put("tasks", "l/a.ics", b"two", 1, h(b"two"))
        with self.assertRaises(hc.Conflict) as e:
            self.c.put("tasks", "l/a.ics", b"three", 1, h(b"three"))
        st = e.exception.state
        self.assertEqual((st.version, st.hash, st.deleted, st.body), (2, h(b"two"), False, b"two"))
        got = self.c.get("tasks", "l/a.ics")
        self.assertEqual((got.version, got.body), (2, b"two"))

    def test_tombstone(self):
        self.c.put("tasks", "l/a.ics", b"one", 0, h(b"one"))
        self.assertEqual(self.c.delete("tasks", "l/a.ics", 1)["version"], 2)
        st = self.c.get("tasks", "l/a.ics")
        self.assertEqual((st.version, st.deleted), (2, True))
        self.assertIsNone(self.c.delete("tasks", "l/none.ics", 0))
        self.assertEqual(self.c.get("tasks", "l/none.ics").version, 0)

    def test_changes_in_pages(self):
        self.hub.mem.page = 2
        for i in range(5):
            self.c.put("tasks", "l/%d.ics" % i, b"x%d" % i, 0, h(b"x%d" % i))
        pages = list(self.c.changes("tasks", 0))
        self.assertEqual([len(p) for p, _ in pages], [2, 2, 1])
        self.assertEqual(pages[-1][1], 5)
        self.assertEqual(list(self.c.changes("tasks", 5)), [([], 5)])

    def test_names_escaped(self):
        name = "Koti ja #1/ä %20?.ics"
        self.c.put("tasks", name, b"x", 0, h(b"x"))
        self.assertIn(name, self.hub.live())
        self.assertEqual(self.c.get("tasks", name).body, b"x")

    def test_another_hub_at_the_address(self):
        self.c.server = "not-this-one"
        with self.assertRaises(hc.ServerChanged):
            self.c.info()

    def test_out_of_reach(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()       # a port nobody listens on: refused
        with self.assertRaises(hc.Offline):
            hc.Client("http://127.0.0.1:%d" % port).info()

    def test_hub_stopped_behind_its_proxy(self):
        # tailscale serve answers 502 while the Hub behind it is stopped: out of reach, not an error to report
        class Proxy(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(502)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass

        proxy = http.server.HTTPServer(("127.0.0.1", 0), Proxy)
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        try:
            with self.assertRaises(hc.Offline):
                hc.Client("http://127.0.0.1:%d" % proxy.server_address[1]).info()
        finally:
            proxy.shutdown()
            proxy.server_close()

    def test_hubs_own_error_stays_an_error(self):
        # An error that carries Hub-Server is the Hub's own answer, never taken for "down"
        with self.assertRaises(hc.HubError):
            self.c._json("GET", "/v1/nothing-here")

    def test_bad_address(self):
        with self.assertRaises(ValueError):
            hc.Client("hub.example")


class SlowUplinkTest(unittest.TestCase):
    """A file under transfer.BIG goes in one put: on a slow uplink it takes longer than the timeout in all, and must
    still go while it moves, and time out once it stops (#4677)."""
    TIMEOUT = 0.5
    SIZE = 2 * 1024 * 1024          # at READ / PAUSE ≈ 1.25 MiB/s: ~1.6 s, three times the timeout
    READ, PAUSE = 64 * 1024, 0.05
    BUF = 64 * 1024                 # small socket buffers, so the kernel can't take the whole body at once

    def setUp(self):
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, self.BUF)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.stalled = threading.Event()
        self.got = None
        # The client's own cap on its send buffer, scaled to this test's timeout: what's left in the buffer after the
        # last write has to cross within one timeout too
        self.addCleanup(setattr, hc, "SEND_BUFFER", hc.SEND_BUFFER)
        hc.SEND_BUFFER = self.BUF
        self.c = hc.Client("http://127.0.0.1:%d" % self.srv.getsockname()[1], timeout=self.TIMEOUT)

    def tearDown(self):
        self.stalled.set()
        self.c.close()
        self.srv.close()

    def serve(self, stall):
        conn, _ = self.srv.accept()
        with conn:
            head = b""
            while b"\r\n\r\n" not in head:
                head += conn.recv(4096)
            head, body = head.split(b"\r\n\r\n", 1)
            if stall:
                self.stalled.wait(10)       # reads nothing more: the upload stops moving
                return
            size = int(next(ln.split(b":")[1] for ln in head.split(b"\r\n") if ln.lower().startswith(b"content-length")))
            while len(body) < size:
                time.sleep(self.PAUSE)
                more = conn.recv(self.READ)
                if not more:
                    return          # the client gave up
                body += more
            self.got = body
            out = b'{"version": 1, "hash": "x", "changed": true}'
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n%s" % (len(out), out))

    def put(self, stall):
        t = threading.Thread(target=self.serve, args=(stall,), daemon=True)
        t.start()
        body = os.urandom(self.SIZE)
        start = time.monotonic()
        try:
            return body, self.c.put("files", "a.mov", body, 0, h(body)), time.monotonic() - start
        finally:
            self.stalled.set()
            t.join(10)

    def test_slow_but_moving_goes_through(self):
        body, r, took = self.put(stall=False)
        self.assertEqual(r["version"], 1)
        self.assertEqual(self.got, body)
        self.assertGreater(took, 2 * self.TIMEOUT)      # really longer than the timeout in all

    def test_stalled_times_out(self):
        start = time.monotonic()
        with self.assertRaises(hc.Offline):
            self.put(stall=True)
        self.assertLess(time.monotonic() - start, 5)


if __name__ == "__main__":
    unittest.main()
