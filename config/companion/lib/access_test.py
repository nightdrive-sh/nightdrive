"""Who gets into Companion's server (access.py): only tailscaled on its port (or the old socket), only the owner's login
through it.

    python3 config/companion/lib/access_test.py
"""
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import access  # noqa: E402
import server  # noqa: E402

OWNER = "me@example.com"


class Headers(dict):
    """A request's headers as BaseHTTPRequestHandler gives them: get() by name."""


def owner(login):
    o = access.Owner()
    o.login, o.at = login, 1e18     # known, and not asked again
    return o


class TailnetTest(unittest.TestCase):
    def test_owner_gets_in(self):
        self.assertTrue(access.allowed_tailnet(Headers({"Tailscale-User-Login": OWNER}), owner(OWNER)))

    def test_no_login_is_refused_not_taken_as_local(self):
        # a tagged device or Funnel: tailscale serve sets no login
        self.assertFalse(access.allowed_tailnet(Headers(), owner(OWNER)))
        self.assertFalse(access.allowed_tailnet(Headers({"Tailscale-User-Login": ""}), owner(OWNER)))

    def test_another_user_is_refused(self):
        self.assertFalse(access.allowed_tailnet(Headers({"Tailscale-User-Login": "friend@example.com"}), owner(OWNER)))

    def test_unknown_owner_lets_no_one_in(self):
        self.assertFalse(access.allowed_tailnet(Headers({"Tailscale-User-Login": OWNER}), owner(None)))

    def test_owner_asked_again_after_a_failure(self):
        o = access.Owner()
        with mock.patch.object(access, "tailscale_owner", side_effect=[None, OWNER]) as ask, \
                mock.patch.object(access, "time", mock.Mock(**{"time.side_effect": [1000, 1000, 1001, 1030, 1030]})):
            self.assertIsNone(o.get())
            self.assertIsNone(o.get())          # not asked again at once
            self.assertEqual(o.get(), OWNER)
        self.assertEqual(ask.call_count, 2)

    def test_requests_in_parallel_wait_for_the_first_ask(self):
        # Right after a restart the page reconnects with its state and its stream at once: the one that doesn't ask
        # must not take the login not yet known for a refusal (#3081)
        o, asked = access.Owner(), threading.Event()

        def slow_owner():
            asked.set()
            threading.Event().wait(0.2)     # tailscale status takes a moment
            return OWNER

        got = []
        with mock.patch.object(access, "tailscale_owner", side_effect=slow_owner) as ask:
            first = threading.Thread(target=lambda: got.append(o.get()))
            first.start()
            asked.wait(2)
            got.append(o.get())
            first.join()
        self.assertEqual(got, [OWNER, OWNER])
        self.assertEqual(ask.call_count, 1)


class DemoTest(unittest.TestCase):
    def test_own_host_only(self):
        self.assertTrue(access.allowed_demo(Headers({"Host": "127.0.0.1:8746"}), 8746))
        self.assertTrue(access.allowed_demo(Headers({"Host": "localhost:8746"}), 8746))
        # a rebound name (a web page's) or none at all
        self.assertFalse(access.allowed_demo(Headers({"Host": "evil.example:8746"}), 8746))
        self.assertFalse(access.allowed_demo(Headers(), 8746))


class TcpPeerTest(unittest.TestCase):
    """tcp_peer_uid: whose the other end of a loopback connection is, from the kernel's table."""

    def pair(self):
        lsn = socket.socket()
        lsn.bind(("127.0.0.1", 0))
        lsn.listen()
        cli = socket.create_connection(lsn.getsockname(), timeout=5)
        srv, _ = lsn.accept()
        lsn.close()
        self.addCleanup(srv.close)
        return cli, srv

    def test_own_connection_is_ours(self):
        cli, srv = self.pair()
        with cli:
            self.assertEqual(access.tcp_peer_uid(srv), os.getuid())

    @unittest.skipIf(os.getuid() == 0, "running as root: the peer is tailscaled's uid anyway")
    def test_closed_peer_never_passes_for_root(self):
        # A client can send its request and close before the server accepts it: its socket then lingers as a
        # time-wait entry of uid 0, which must not be taken for tailscaled's
        cli, srv = self.pair()
        cli.close()
        time.sleep(0.2)
        self.assertNotEqual(access.tcp_peer_uid(srv), 0)

    def table(self, rows):
        f = tempfile.NamedTemporaryFile("w", suffix="tcp", delete=False)
        self.addCleanup(os.unlink, f.name)
        f.write("  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n")
        for i, (local, rem, st, uid, inode) in enumerate(rows):
            f.write(f"   {i}: {local} {rem} {st} 00000000:00000000 00:00000000 00000000 {uid:>5} 0 {inode} 1 0\n")
        f.close()
        return f.name

    def conn(self):
        return mock.Mock(**{"getpeername.return_value": ("127.0.0.1", 50000),
                            "getsockname.return_value": ("127.0.0.1", access.PORT)})

    def test_table_rows(self):
        peer, me = access._tcp_key(("127.0.0.1", 50000)), access._tcp_key(("127.0.0.1", access.PORT))
        self.assertTrue(peer.endswith(":C350"), peer)
        cases = [
            ([(me, peer, "01", 1000, 5), (peer, me, "01", 0, 7)], 0),          # tailscaled's end of it
            ([(peer, me, "01", 1001, 7)], 1001),                                # another user's
            ([(peer, me, "06", 0, 0)], None),                                   # time-wait: closed, uid 0
            ([(peer, me, "05", 0, 0)], None),                                   # an orphan in FIN_WAIT2
            ([(me, peer, "01", 0, 5)], None),                                   # only our own end: no peer row
            ([], None)]
        for rows, want in cases:
            with self.subTest(rows=rows):
                self.assertEqual(access.tcp_peer_uid(self.conn(), self.table(rows)), want)
        self.assertIsNone(access.tcp_peer_uid(self.conn(), "/nonexistent/tcp"))


class ServerTest(unittest.TestCase):
    """The real server on its port: a peer that isn't TAILSCALED_UID gets nothing, not even an answer."""

    def make(self, handler):
        httpd = server.TailnetServer(("127.0.0.1", 0), handler)
        return httpd, httpd.server_address

    def dial(self, addr):
        return socket.create_connection(addr, timeout=5)

    def serve(self):
        state = mock.Mock(demo=False, json="{}")
        handler = type("H", (server.Handler,), {"state": state, "owner": owner(OWNER)})
        httpd, addr = self.make(handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return addr

    def get(self, addr, login=None):
        with self.dial(addr) as s:
            extra = f"Tailscale-User-Login: {login}\r\n" if login else ""
            out = b""
            try:
                s.sendall(f"GET /api/state HTTP/1.0\r\nHost: x\r\n{extra}\r\n".encode())
                while chunk := s.recv(4096):
                    out += chunk
            # Refused: the server closes a peer it won't serve as soon as it accepts it, so depending on who gets there
            # first the request can't be sent (BrokenPipe) or the close comes as a reset (ConnectionReset). Either way
            # nothing came back, which is what the caller checks; a served request's answer is read before its close.
            except (BrokenPipeError, ConnectionResetError):
                pass
            return out.decode()

    @unittest.skipIf(os.getuid() == 0, "running as root: the peer is tailscaled's uid")
    def test_other_peer_refused(self):
        addr = self.serve()
        self.assertEqual(self.get(addr, OWNER), "")

    def test_tailscaled_with_owner(self):
        addr = self.serve()
        with mock.patch.object(access, "TAILSCALED_UID", os.getuid()):     # this test plays tailscaled
            self.assertIn(" 200 ", self.get(addr, OWNER).splitlines()[0])
            self.assertIn(" 403 ", self.get(addr, "friend@example.com").splitlines()[0])
            self.assertIn(" 403 ", self.get(addr).splitlines()[0])

    def test_page_load_burst_fits_the_backlog(self):
        """A page load asks for all its files at once, and tailscaled dials without waiting (EAGAIN → 502). With
        socketserver's backlog of 5 a module now and then got a 502, and one failed import stops the whole page: only
        index.html's static Dictate showed (#3080). Nothing is accepted here, so every dial must fit the backlog."""
        httpd, addr = self.make(server.Handler)
        self.addCleanup(httpd.server_close)
        burst = 2 * len(os.listdir(server.WEB))     # every file of the page, twice over: room to grow
        clients = []
        try:
            for _ in range(burst):
                c = self.dial(addr)     # a full backlog leaves the dial unanswered: timeout
                clients.append(c)
        finally:
            for c in clients:
                c.close()

    def test_security_headers(self):
        addr = self.serve()
        with mock.patch.object(access, "TAILSCALED_UID", os.getuid()):
            out = self.get(addr, OWNER)
        self.assertIn("frame-ancestors 'none'", out)
        self.assertIn("X-Content-Type-Options: nosniff", out)


class OldSocketTest(ServerTest):
    """The Unix socket, answered while tailscale serve still points to it (Tailscale wanted root to move it)."""

    def make(self, handler):
        path = os.path.join(tempfile.mkdtemp(), "s.sock")
        return server.OldSocketServer(path, handler), path

    def dial(self, path):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(5)
        s.connect(path)
        return s


if __name__ == "__main__":
    unittest.main()
