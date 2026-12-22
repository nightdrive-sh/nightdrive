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


if __name__ == "__main__":
    unittest.main()
