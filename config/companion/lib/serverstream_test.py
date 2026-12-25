"""An event stream (server.py _events) belongs to the state it opened on, also when the class gets another one: the page
tests start each test with a new State, and the last one's stream may close only after that (#5749).

    .github/ci/check.py --test config/companion/lib/serverstream_test.py
"""
import os
import socket
import sys
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402

WAIT = 20       # seconds at most for the server's threads, on a loaded machine


def until(check):
    end = time.monotonic() + WAIT
    while not check() and time.monotonic() < end:
        time.sleep(0.02)
    return check()


class StreamStateTest(unittest.TestCase):
    def test_a_late_close_leaves_the_next_state_alone(self):
        old, new = server.State(True), server.State(True)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        httpd.daemon_threads = True
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        port = httpd.server_address[1]
        with mock.patch.object(server.Handler, "state", old), mock.patch.object(server.Handler, "port", port):
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            page = socket.create_connection(("127.0.0.1", port), timeout=WAIT)
            self.addCleanup(page.close)
            page.sendall(f"GET /api/events HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode())
            self.assertTrue(until(lambda: old.watchers == 1))
            server.Handler.state = new
            new.watch(1)                # the next test's page
            page.close()

            def noticed():              # the closed socket shows only when something is written to it
                with old.cond:
                    old.version, old.built = old.version + 1, time.time()
                    old.cond.notify_all()
                return old.watchers == 0 or new.watchers != 1
            self.assertTrue(until(noticed))
            self.assertEqual((0, 1), (old.watchers, new.watchers))

    def test_nothing_told_before_the_first_look(self):
        """A look that takes longer than the wait for it (the desktop busy, right after a restart) sent the page an
        empty state, which showed as "No sessions" (#5954)"""
        st = server.State(True)         # no loop: no look yet
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        httpd.daemon_threads = True
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        port = httpd.server_address[1]
        with mock.patch.object(server.Handler, "state", st), mock.patch.object(server.Handler, "port", port), \
                mock.patch.object(server, "FRESH_WAIT", 0.1), mock.patch.object(server, "KEEPALIVE", 0.2):
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            page = socket.create_connection(("127.0.0.1", port), timeout=WAIT)
            self.addCleanup(page.close)
            page.sendall(f"GET /api/events HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode())
            lines = page.makefile("r")
            first = next(x.strip() for x in lines if x.startswith("event:"))
            self.assertEqual(first, "event: ping")
            with st.cond:
                st.json, st.version = '{"sessions": []}', 1
                st.cond.notify_all()
            self.assertEqual(next(x.strip() for x in lines if x.startswith("event: state")), "event: state")
            self.assertEqual(next(lines).strip(), 'data: {"sessions": []}')


if __name__ == "__main__":
    unittest.main()
