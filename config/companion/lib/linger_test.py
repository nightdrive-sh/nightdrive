"""A refusal reaches a client that is still sending its body (linger.py, #5807): the server answers with the body unread,
and closed right then, the kernel resets the connection and throws the answer away with it.

    .github/ci/check.py --test config/companion/lib/linger_test.py
"""
import os
import socket
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import access  # noqa: E402
import linger  # noqa: E402
import server  # noqa: E402

OWNER = "me@example.com"
MINE = "Tailscale-User-Login: " + OWNER
PAGE = "X-Companion: 1"
MB = 1024 * 1024


class LingerTest(unittest.TestCase):
    def setUp(self):
        owner = access.Owner()
        owner.login, owner.at = OWNER, 1e18         # known, and not asked again
        handler = type("H", (server.Handler,), {"state": mock.Mock(demo=False, json="{}"), "owner": owner})
        me = mock.patch.object(access, "TAILSCALED_UID", os.getuid())      # this test plays tailscaled
        me.start()
        self.addCleanup(me.stop)
        httpd = server.TailnetServer(("127.0.0.1", 0), handler)
        self.addr = httpd.server_address
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)

    def ask(self, path, size, *headers, method="POST"):
        """A connection with the request's headers sent, its body not yet."""
        s = socket.create_connection(self.addr, timeout=20)
        self.addCleanup(s.close)
        s.sendall("\r\n".join([f"{method} {path} HTTP/1.1", "Host: x", f"Content-Length: {size}", *headers, "", ""])
                  .encode())
        return s

    def answer(self, s):
        out = b""
        while chunk := s.recv(65536):
            out += chunk
        return out.split(b"\r\n")[0].decode()

    def test_a_body_sent_whole_before_reading(self):
        """Each refusal, to a client that reads the answer only once its body is sent, as many do."""
        for name, code, path, size, headers in (
                ("no login", 403, "/api/send", 1000, [PAGE]),
                ("another login", 403, "/api/pictures", 11 * MB, ["Tailscale-User-Login: friend@example.com", PAGE]),
                ("no X-Companion", 403, "/api/send", 60000, [MINE]),
                ("too long", 413, "/api/send", 200000, [MINE, PAGE]),
                ("too large a picture", 413, "/api/pictures", 20 * MB, [MINE, PAGE]),
                ("a refused recording", 403, "/api/recorder/upload?device=x&name=y", 40 * MB, [MINE])):
            with self.subTest(name):
                s = self.ask(path, size, *headers)
                time.sleep(0.2)                     # the old server has closed the socket by now, every time
                body = memoryview(bytes(size))
                s.sendall(body[:size // 2])
                time.sleep(0.05)                    # and its reset has come
                s.sendall(body[size // 2:])
                self.assertIn(f" {code} ", self.answer(s))

    def test_a_delete_too(self):
        s = self.ask("/api/other", 1000, MINE, PAGE, method="DELETE")
        time.sleep(0.2)
        s.sendall(b"x" * 500)
        time.sleep(0.05)
        s.sendall(b"x" * 500)
        self.assertIn(" 404 ", self.answer(s))

    def test_the_answer_does_not_wait_for_the_body(self):
        with mock.patch.object(linger, "SECONDS", 15):
            s = self.ask("/api/send", 1000, MINE)
            start = time.monotonic()
            self.assertIn(" 403 ", self.answer(s))  # to its end: the client isn't held for the wait
            self.assertLess(time.monotonic() - start, 10)

    def test_a_refused_client_is_not_waited_for_long(self):
        """One that never sends its body, or never stops sending, is let go."""
        for name, seconds, most, pause, more in (
                ("silent", 0.3, MB, 1, b"x"),           # its first write comes after the time is up
                ("trickling", 0.3, MB, 0.02, b"x"),
                ("endless", 30, MB, 0, b"x" * 65536)):  # stopped by the size, not the time
            with self.subTest(name), mock.patch.object(linger, "SECONDS", seconds), \
                    mock.patch.object(linger, "MOST", most):
                s = self.ask("/api/send", 9, MINE)
                end = time.monotonic() + 10
                with self.assertRaises((BrokenPipeError, ConnectionResetError)):
                    while time.monotonic() < end:
                        time.sleep(pause)
                        s.sendall(more)


if __name__ == "__main__":
    unittest.main()
