"""Whether a device shows an answer before it is notified of it (front.py, #6092): the question on its page's event
stream and the page's answer, and nothing taken for shown without one.

    .github/ci/check.py --test config/companion/lib/front_test.py
"""
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
import front  # noqa: E402
import server  # noqa: E402

KEY = "ask:20261227-1"


class Asked(unittest.TestCase):
    def setUp(self):
        self.cond, self.streams = threading.Condition(), {"iphone": 1}
        self.front = front.Front(self.cond, lambda n: self.streams.get(n, 0), wait=0.4)

    def ask(self, answers, nodes=("iphone",), keys=(KEY,)):
        """shown()'s answer, the pages answering [(node, keys)] once it asks; and how long it took"""
        def pages():
            with self.cond:
                self.cond.wait_for(lambda: self.front.asks, timeout=2)
                n = next(iter(self.front.asks), 0)
            for node, has in answers:
                self.front.answer(node, {"id": n, "front": has})
        t = threading.Thread(target=pages)
        if answers:
            t.start()
        at = time.monotonic()
        got = self.front.shown(set(nodes), list(keys))
        took = time.monotonic() - at
        if answers:
            t.join()
        self.assertEqual(self.front.asks, {})
        return got, took

    def test_shown_there(self):
        got, took = self.ask([("iphone", ["session:1", KEY])])
        self.assertEqual(got, {"iphone"})
        self.assertLess(took, 0.3)          # at its answer, not at the end of the wait

    def test_not_shown(self):
        self.assertEqual(self.ask([("iphone", [])])[0], set())
        self.assertEqual(self.ask([("iphone", ["ask:another"])])[0], set())

    def test_a_page_that_says_nothing(self):
        got, took = self.ask([])
        self.assertEqual(got, set())
        self.assertGreaterEqual(took, 0.35)

    def test_no_page_open_isn_t_waited_for(self):
        self.streams = {}
        got, took = self.ask([])
        self.assertEqual(got, set())
        self.assertLess(took, 0.2)

    def test_only_that_device(self):
        self.streams["ipad"] = 1
        self.assertEqual(self.ask([("ipad", []), ("iphone", [KEY])], ("iphone", "ipad"))[0], {"iphone"})
        # and another device's answer isn't its own
        self.assertEqual(self.ask([("ipad", [KEY])])[0], set())

    def test_two_pages_of_one_device(self):
        self.streams["iphone"] = 2          # Safari's tab in the background says no, the app yes
        self.assertEqual(self.ask([("iphone", []), ("iphone", [KEY])])[0], {"iphone"})

    def test_a_card_is_waited_for_on_the_page(self):
        # its question names it, as the page has yet to draw it (#6112); any other question is only its number
        for keys, more in (([KEY], {}), (["card:c1"], {"soon": "card:c1"})):
            t = threading.Thread(target=self.front.shown, args=({"iphone"}, keys))
            t.start()
            with self.cond:
                self.assertTrue(self.cond.wait_for(lambda: self.front.asks, timeout=2))
                asked = self.front.pending("iphone", 0)
            t.join()
            self.assertEqual([{k: v for k, v in q.items() if k != "id"} for q in asked], [more])

    def test_a_late_or_odd_answer(self):
        self.front.answer("iphone", {"id": 99, "front": [KEY]})
        for body in (None, [], {"id": "1", "front": []}, {"id": 1, "front": KEY}):
            with self.assertRaises(ValueError):
                self.front.answer("iphone", body)


class OnTheStream(unittest.TestCase):
    """Through the server: the device by its address, the question as an event, the answer as a POST"""

    def test_asked_and_answered(self):
        st = server.State(True)
        with tempfile.TemporaryDirectory() as tmp:
            st.devices = devices.Devices(send=lambda *a: None, whois=lambda a: {"device": a, "name": a, "kind": "iphone"},
                                         active_file=os.path.join(tmp, "a"), known_file=os.path.join(tmp, "k"), grace=600)
            st.front = front.Front(st.cond, st.devices.open, wait=5)
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
            httpd.daemon_threads = True
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            port = httpd.server_address[1]
            head = f"Host: 127.0.0.1:{port}\r\nX-Forwarded-For: 100.64.0.7\r\n"
            with mock.patch.object(server.Handler, "state", st), mock.patch.object(server.Handler, "port", port), \
                    mock.patch.object(server, "FRESH_WAIT", 0.1), mock.patch.object(server, "KEEPALIVE", 0.3):
                threading.Thread(target=httpd.serve_forever, daemon=True).start()
                page = socket.create_connection(("127.0.0.1", port), timeout=10)
                self.addCleanup(page.close)
                page.sendall(f"GET /api/events HTTP/1.0\r\n{head}\r\n".encode())
                lines, got = page.makefile("r"), []
                next(x for x in lines if x.startswith("event:"))        # it is open
                t = threading.Thread(target=lambda: got.append(st.front.shown({"100.64.0.7", "100.64.0.8"}, [KEY])))
                t.start()
                next(x for x in lines if x.startswith("event: front"))
                n = json.loads(next(lines).removeprefix("data: "))["id"]
                body = json.dumps({"id": n, "front": [KEY]})
                with socket.create_connection(("127.0.0.1", port), timeout=10) as s:
                    s.sendall(f"POST /api/front HTTP/1.0\r\n{head}X-Companion: 1\r\nContent-Length: {len(body)}\r\n\r\n{body}"
                              .encode())
                    self.assertIn(" 200 ", s.makefile("r").readline())
                t.join(10)
                self.assertEqual(got, [{"100.64.0.7"}])


if __name__ == "__main__":
    unittest.main()
