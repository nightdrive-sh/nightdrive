#!/usr/bin/env python3
"""How a request reaches Home Assistant since #4809: `.github/ci/check.py --test plugins/home-assistant/client_test.py`.
- A service call is sent once: Home Assistant answers it only when the service is done and goes on after we hang up,
  so one sent again would turn a garage door back. A POST whose answer doesn't come (a read timeout, the connection
  dropped) says "sent, no answer yet" (exit 6); only one that never connected (refused, no route) goes to the address
  that answers now. A GET is asked again as before.
- A 401 reads HA_TOKEN_CMD's token again once (a new one in the same 1Password item); a command that fails or hangs
  says so in a line of its own and isn't run again at every poll.
Home Assistant is a stand-in on 127.0.0.1 and the network one in memory: nothing is sent anywhere else."""

import http.server
import io
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import client  # noqa: E402
import network  # noqa: E402

NET = network.Network("uuid-home", "02:00:00:00:00:01", "Home")


class Server(http.server.ThreadingHTTPServer):
    """Home Assistant's REST API as far as a call goes: 401 without a token (whether it answers), then `post` and
    `get` decide; every request is written down in `got`"""
    daemon_threads = True

    def __init__(self, post="ok", tokens=("good",)):
        self.got, self.post, self.tokens = [], post, tokens
        super().__init__(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def handle_error(self, request, address):
        pass   # the slow answer's broken pipe: the client hung up, as it should

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_address[1]}"


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, code, body=b"[]"):
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        auth = self.headers.get("Authorization", "")
        self.server.got.append(("GET", self.path, auth))
        if not auth:
            return self.answer(401, b"")
        self.answer(200 if auth.removeprefix("Bearer ") in self.server.tokens else 401, b'{"state": "on"}')

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.server.got.append(("POST", self.path, self.headers.get("Authorization", "")))
        if self.server.post == "slow":
            time.sleep(1.5)   # a slow lock: done after the client gave up
            return self.answer(200)
        if self.server.post == "drop":
            self.close_connection = True
            self.connection.shutdown(socket.SHUT_RDWR)
            return
        self.answer(200 if self.headers.get("Authorization", "").removeprefix("Bearer ") in self.server.tokens
                    else 401)


def closed_port():
    s = socket.create_server(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return f"http://127.0.0.1:{port}"


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.dir = Path(d)
        self.addCleanup(lambda: __import__("shutil").rmtree(d, True))
        for name, value in (("CONFIG", d + "/config"), ("CACHE", d + "/url"), ("RUNTIME", d),
                            ("TOKEN_CACHE", d + "/token"), ("TOKEN_FAILED", d + "/token-failed"),
                            ("ASKED", d + "/asked"), ("TIMEOUT", 0.5)):
            p = mock.patch.object(client, name, value)
            p.start()
            self.addCleanup(p.stop)
        for p in (mock.patch.object(client.network, "current", return_value=NET),
                  mock.patch.object(client.network, "route", side_effect=lambda u, n: (u, None)),
                  mock.patch.object(client.Client, "ask_home")):
            p.start()
            self.addCleanup(p.stop)

    def config(self, *urls, **keys):
        lines = [f'HA_URLS="{" ".join(urls)}"'] + [f"{k}={v}" for k, v in keys.items()]
        (self.dir / "config").write_text("\n".join(lines) + "\n")

    def remember(self, url):
        (self.dir / "url").write_text(f"{url}\t{NET.key}")

    def dies(self, fn):
        with self.assertRaises(SystemExit) as e, mock.patch("sys.stderr", io.StringIO()) as err:
            fn()
        return e.exception.code, err.getvalue()


def posts(server):
    return [g for g in server.got if g[0] == "POST"]


class Retry(Base):
    def test_a_slow_service_is_sent_once(self):
        ha = Server(post="slow")
        self.config(ha.url, HA_TOKEN="good")
        code, err = self.dies(lambda: client.Client().call("POST", "/api/services/cover/toggle",
                                                           {"entity_id": "cover.garage"}))
        time.sleep(1.2)   # anything sent again would have arrived by now
        self.assertEqual(len(posts(ha)), 1)
        self.assertEqual(code, 6)
        self.assertIn("no answer", err)
        self.assertIn("cover.toggle", err)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_a_dropped_connection_after_sending_isnt_sent_again(self):
        ha = Server(post="drop")
        self.config(ha.url, HA_TOKEN="good")
        code, _ = self.dies(lambda: client.Client().call("POST", "/api/services/button/press"))
        self.assertEqual((len(posts(ha)), code), (1, 6))

    def test_a_refused_connection_goes_to_the_address_that_answers(self):
        dead, ha = closed_port(), Server()
        self.config(dead, ha.url, HA_TOKEN="good")
        self.remember(dead)   # chosen before, then it stopped answering (left home)
        client.Client().call("POST", "/api/services/cover/toggle", {"entity_id": "cover.garage"})
        self.assertEqual(len(posts(ha)), 1)

    def test_a_template_and_a_get_are_asked_again(self):
        ha = Server(post="slow")
        self.config(ha.url, HA_TOKEN="good")
        c = client.Client()
        with mock.patch.object(client, "request", wraps=client.request) as req, self.assertRaises(TimeoutError):
            c.call("POST", "/api/template", {"template": "x"})   # changes nothing: slow both times
        self.assertEqual(len(posts(ha)), 2)
        self.assertGreaterEqual(req.call_count, 2)


class Token(Base):
    def test_a_401_reads_the_command_again_once(self):
        ha = Server(tokens=("new",))
        (self.dir / "token").write_text("old")   # cached before the item got a new token
        os.utime(self.dir / "token", (0, 0))
        self.config(ha.url, HA_TOKEN_CMD='"echo new"')
        self.assertEqual(client.Client().call("GET", "/api/states/light.a"), {"state": "on"})
        self.assertEqual((self.dir / "token").read_text(), "new")

    def test_a_revoked_token_isnt_read_at_every_poll(self):
        ha = Server(tokens=())
        runs = self.dir / "runs"
        self.config(ha.url, HA_TOKEN_CMD=f'"echo x >> {runs}; echo revoked"')
        for _ in range(3):   # the bar's polls
            self.dies(lambda: client.Client().call("GET", "/api/states/light.a"))
        self.assertEqual(runs.read_text().count("x"), 1)

    def test_a_refused_token_still_dies_after_one_more_read(self):
        ha = Server(tokens=())
        (self.dir / "token").write_text("old")
        os.utime(self.dir / "token", (0, 0))
        self.config(ha.url, HA_TOKEN_CMD='"echo new"')
        code, err = self.dies(lambda: client.Client().call("GET", "/api/states/light.a"))
        self.assertIn("refused the token", err)
        self.assertEqual(len([g for g in ha.got if g[2]]), 2)

    def test_a_failed_command_says_so_and_waits(self):
        runs = self.dir / "runs"
        self.config("http://127.0.0.1:9", HA_TOKEN_CMD=f'"echo x >> {runs}; echo locked >&2; exit 1"')
        code, err = self.dies(client.Client)
        self.assertEqual(code, 3)
        self.assertIn("HA_TOKEN_CMD", err)
        self.assertIn("locked", err)
        self.assertNotIn("isn't set up", err)
        code, again = self.dies(client.Client)   # the bar's next poll: not run again
        self.assertEqual((code, again), (3, err))
        self.assertEqual(runs.read_text().count("x"), 1)

    def test_a_hanging_command_times_out(self):
        self.config("http://127.0.0.1:9", HA_TOKEN_CMD='"sleep 5"')
        with mock.patch.object(client, "TOKEN_CMD_TIMEOUT", 0.3):
            code, err = self.dies(client.Client)
        self.assertEqual(code, 3)
        self.assertIn("no answer in", err)


if __name__ == "__main__":
    unittest.main()
