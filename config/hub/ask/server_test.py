"""nightdrive-hub-ask (server.py, turn.py) with a fake Claude Code: who gets in, a turn's events in the desktop's
form, the day's limit, cancel, a turn left without its end, and the flags against the desktop's ask-claude.

    .github/ci/check.py --test config/hub/ask/server_test.py
"""
import http.client
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import server  # noqa: E402
import turn  # noqa: E402

OWNER = "owner@example.com"

# Claude Code's stream-json, as much as the reader needs: what it was given goes in the first line, for the test.
# "sleep" in the prompt waits (for cancel), "fail" ends with an error result
FAKE_CLAUDE = r"""#!/usr/bin/env python3
import json, os, sys, time
if sys.argv[1:] == ["--help"]:      # system_prompt.knows_flag: no turn. An "old" file beside: from before the flag
    old = os.path.exists(os.path.join(os.path.dirname(sys.argv[0]), "old"))
    sys.exit(print("" if old else "  --system-prompt-snapshot <on|off>  Record"))
prompt = sys.argv[-1]
print(json.dumps({"type": "system", "argv": sys.argv[1:], "token": os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"),
                  "host": os.environ.get("NIGHTDRIVE_HOST"), "home": os.environ.get("HOME")}), flush=True)
if "sleep" in prompt:
    time.sleep(30)
fail = "fail" in prompt
print(json.dumps({"type": "result", "is_error": fail, "result": "Broke" if fail else "Answer to " + prompt}))
"""


class UnixHTTP(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=10)
        self.path_ = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(self.path_)


class HubAskTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.home = root / "home"
        self.home.mkdir()
        claude = root / "claude"
        claude.write_text(FAKE_CLAUDE)
        claude.chmod(0o755)
        creds = root / "creds"
        creds.mkdir()
        (creds / turn.CREDENTIAL).write_text("sk-ant-oat01-test\n")
        os.environ["CREDENTIALS_DIRECTORY"] = str(creds)
        self.state = self.home / ".local/state/nightdrive/ask"
        self.state.mkdir(parents=True)
        self.runner = turn.Runner(self.home, claude, self.state)
        self.runner.sync = lambda cid=None: None       # no Hub here: the sync's own tests are config/hub/lib's
        self.sock = str(root / "run/ask.sock")
        self.srv = server.Server(self.sock, server.HubAsk(self.runner, server.Counter(root / "count.json", 3)),
                                 OWNER, peer=os.getuid())
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.runner.cancel()
        self.srv.shutdown()
        self.srv.server_close()
        os.environ.pop("CREDENTIALS_DIRECTORY", None)
        self.tmp.cleanup()

    def call(self, method, path, body=None, login=OWNER, companion=True):
        c = UnixHTTP(self.sock)
        headers = {"Content-Type": "application/json"}
        if login:
            headers["Tailscale-User-Login"] = login
        if companion:
            headers["X-Companion"] = "1"
        c.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=headers)
        r = c.getresponse()
        out = json.loads(r.read() or b"{}")
        c.close()
        return r.status, out

    def wait_end(self):
        for _ in range(100):
            if not self.runner.running():
                return
            time.sleep(0.05)
        self.fail("the turn didn't end")

    def events(self, cid):
        return [json.loads(ln) for ln in (self.state / cid / "events.jsonl").read_text().splitlines()]

    def test_podcast_suggestions(self):
        """For you in Podcasts with the computer off (#5742): the service's Claude, its token, one of the day's requests"""
        claude = Path(self.tmp.name) / "claude"
        claude.write_text("#!/usr/bin/env python3\nimport json, os, sys\njson.dump([os.environ.get('CLAUDE_CODE_OAUTH_TOKEN'), "
                          "os.environ['HOME'], sys.stdin.read()], open(%r, 'w'))\nprint(json.dumps({'result': '{\"podcasts\": []}'}))\n"
                          % str(self.home / "asked"))
        self.assertEqual(self.call("POST", "/api/ask/podcasts", {"say": "games"}, login="friend@example.com")[0], 403)
        synced = []
        self.runner.sync = lambda cid=None: synced.append(cid)
        self.assertEqual(self.call("POST", "/api/ask/podcasts", {"say": "games", "country": "FI"})[0], 200)
        for _ in range(200):
            code, got = self.call("GET", "/api/ask/podcasts")
            if got["state"] != "asking":
                break
            time.sleep(0.05)
        self.assertEqual((code, got["state"], got["say"], got["found"]), (200, "done", "games", []), got)
        tok, home, said = json.loads((self.home / "asked").read_text())
        self.assertEqual((tok, home, json.loads(said)["country"]), ("sk-ant-oat01-test", str(self.home), "FI"))
        self.assertEqual(synced, [None], "what they follow now, before Claude is asked")
        self.assertEqual(self.call("GET", "/api/ask/state")[1]["limit"]["used"], 1)
        for n in range(2):
            self.call("POST", "/api/ask/podcasts", {"say": "more %d" % n})
        self.assertEqual(self.call("POST", "/api/ask/podcasts", {"say": "past the limit"})[0], 429)

    def test_only_the_owner(self):
        self.assertEqual(self.call("GET", "/api/ask/state", login=None)[0], 403)
        self.assertEqual(self.call("GET", "/api/ask/state", login="friend@example.com")[0], 403)
        self.assertEqual(self.call("POST", "/api/ask", {"text": "hi"}, companion=False)[0], 403)
        code, st = self.call("GET", "/api/ask/state")
        self.assertEqual((code, st["ask"], st["hub"], st["limit"]), (200, {}, True, {"used": 0, "max": 3}))

    def test_a_refusal_reaches_a_client_still_sending(self):
        """The answer goes out before the body is read: closed right then, the body's write failed with a broken pipe
        and the client (tailscale serve too) could lose the 403 (#5806)."""
        body = json.dumps({"text": "hi"}).encode()
        size = "Content-Length: %d" % len(body)
        for name, code, headers in (
                ("no login", 403, ["X-Companion: 1"]),
                ("another login", 403, ["Tailscale-User-Login: friend@example.com", "X-Companion: 1"]),
                ("no X-Companion", 403, ["Tailscale-User-Login: " + OWNER])):
            with self.subTest(name), socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(5)
                s.connect(self.sock)
                s.sendall("\r\n".join(["POST /api/ask HTTP/1.1", "Host: hub", size] + headers).encode() + b"\r\n\r\n")
                out = b""
                while chunk := s.recv(65536):    # to the end of the answer: the server is done with the request
                    out += chunk
                time.sleep(0.1)                  # the old server has closed the socket by now, every time
                s.sendall(body)
                self.assertIn(b" %d " % code, out.split(b"\r\n")[0])

    def test_a_refused_client_is_not_waited_for_long(self):
        """One that never sends its body, or never stops sending, is let go."""
        head = b"POST /api/ask HTTP/1.1\r\nHost: hub\r\nContent-Length: 9\r\n\r\n"
        for name, linger, pause, more in (("silent", 0.3, 1, b"x"),      # its one write comes after the time is up
                                          ("trickling", 0.3, 0.02, b"x"),
                                          ("endless", 30, 0, b"x" * 65536)):   # stopped by the size, not the time
            with self.subTest(name), mock.patch.object(server, "LINGER", linger), \
                    socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(5)
                s.connect(self.sock)
                s.sendall(head)
                end = time.monotonic() + 5
                with self.assertRaises((BrokenPipeError, ConnectionResetError)):
                    while time.monotonic() < end:
                        time.sleep(pause)
                        s.sendall(more)

    def raw(self, head, body):
        """Everything the server answers to these bytes on one connection, up to its closing it."""
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(5)                      # a connection left open fails here
            s.connect(self.sock)
            s.sendall("\r\n".join(head).encode() + b"\r\n\r\n" + body)
            out = b""
            try:
                while chunk := s.recv(65536):
                    out += chunk
            except ConnectionResetError:         # closed with a part of the body unread
                pass
        return out

    def test_a_request_hidden_in_a_body(self):
        """A body left unread isn't the next request: its headers would be the sender's own (#4673)."""
        started = []
        self.runner.start = lambda *a: started.append(a) or True
        mine, companion = "Tailscale-User-Login: " + OWNER, "X-Companion: 1"
        ask = json.dumps({"text": "smuggled"}).encode()
        inner = "\r\n".join(["POST /api/ask HTTP/1.1", "Host: hub", mine, companion,
                             "Content-Length: %d" % len(ask)]).encode() + b"\r\n\r\n" + ask
        size = "Content-Length: %d" % len(inner)
        for name, code, line, headers in (
                ("another login", 403, "POST /api/ask", ["Tailscale-User-Login: friend@example.com", companion, size]),
                ("a web page, no X-Companion", 403, "POST /api/ask", [mine, "Content-Type: text/plain", size]),
                ("another path", 404, "POST /api/other", [mine, companion, size]),
                ("too long", 413, "POST /api/ask", [mine, companion, "Content-Length: %d" % (server.BODY_MAX + 1)]),
                ("a GET with a body", 200, "GET /api/ask/state", [mine, size]),
                ("another method", 501, "PUT /api/ask", [mine, companion, size]),
                ("chunked", 400, "POST /api/ask", [mine, companion, "Transfer-Encoding: chunked"]),
                ("chunked and a length", 400, "POST /api/ask", [mine, companion, "Transfer-Encoding: chunked", size]),
                ("two lengths", 400, "POST /api/ask", [mine, companion, "Content-Length: 0", size]),
                ("a length with a sign", 400, "POST /api/ask", [mine, companion, "Content-Length: +0"]),
                ("a negative length", 400, "POST /api/ask", [mine, companion, "Content-Length: -1"])):
            for keep in ([], ["Connection: keep-alive"]):
                with self.subTest(name, keep=bool(keep)):
                    out = self.raw([line + " HTTP/1.1", "Host: hub"] + headers + keep, inner)
                    self.assertEqual(re.findall(rb"HTTP/1\.[01] (\d+)", out), [str(code).encode()])
                    self.assertIn(b"\r\nConnection: close\r\n", out)
                    self.assertEqual(started, [])
        # The same request on its own does start: the ones above were stopped by the server, not by their form
        self.assertIn(b" 200 ", self.raw([inner.split(b"\r\n\r\n")[0].decode()], ask))
        self.assertEqual(len(started), 1)

    def test_only_tailscaled_on_the_socket(self):
        self.srv.peer = os.getuid() + 1          # anyone but the process allowed: the connection is dropped unread
        with self.assertRaises((http.client.HTTPException, OSError)):
            self.call("GET", "/api/ask/state")

    def test_a_turn(self):
        code, got = self.call("POST", "/api/ask", {"text": "What is due today?"})
        self.assertEqual(code, 200)
        cid = got["id"]
        self.wait_end()
        ev = self.events(cid)
        self.assertEqual((ev[0]["type"], ev[0]["prompt"], ev[0]["hub"]), ("nightdrive_turn", "What is due today?", True))
        self.assertEqual((ev[-1]["type"], ev[-1]["status"]), ("nightdrive_end", "done"))
        sysline = ev[1]
        self.assertEqual(sysline["token"], "sk-ant-oat01-test")
        self.assertEqual((sysline["host"], sysline["home"]), ("hub", str(self.home)))
        self.assertIn("--session-id", sysline["argv"])
        self.assertFalse((self.state / cid / "mcp.json").exists(), "the run's MCP config stays only for the turn")
        code, st = self.call("GET", "/api/ask/state")
        self.assertEqual((st["ask"]["id"], st["ask"]["running"], st["ask"]["status"]), (cid, False, "done"))
        code, read = self.call("GET", "/api/ask?id=%s&from=0" % cid)
        self.assertEqual(read["lines"][-1]["status"], "done")
        # The next request goes on with it, as the desktop's does
        code, again = self.call("POST", "/api/ask", {"text": "And tomorrow?"})
        self.assertEqual(again["id"], cid)
        self.wait_end()
        self.assertIn("--resume", self.events(cid)[-3]["argv"])

    def test_a_resumed_turn_has_its_own_rules(self):
        """Claude Code sends a conversation's first system prompt on every resume unless the flag is off (#5081): a sync
        that fails reaches Claude on a later turn, and one that went no longer says the old one failed."""
        argvs = []
        for why, old in ((None, False), ("out of reach", False), (None, True)):
            self.runner.sync = lambda cid=None, why=why: why
            if old:
                (Path(self.runner.claude).parent / "old").touch()
            _, got = self.call("POST", "/api/ask", {"text": "And now?"})
            self.wait_end()
            argvs.append([e for e in self.events(got["id"]) if e["type"] == "system"][-1]["argv"])
        rules = [a[a.index("--append-system-prompt") + 1:] for a in argvs]
        self.assertEqual(["--resume" in a for a in argvs], [False, True, True])
        self.assertEqual(["Syncing with the Hub failed" in r[0] for r in rules], [False, True, False])
        own = ["--system-prompt-snapshot", "off"]
        # The last doesn't know the flag and would end on it: the turn goes without
        self.assertEqual([r[1:] for r in rules], [own + ["--", "And now?"]] * 2 + [["--", "And now?"]])

    def test_an_error_and_the_limit(self):
        _, got = self.call("POST", "/api/ask", {"text": "fail now"})
        self.wait_end()
        end = self.events(got["id"])[-1]
        self.assertEqual((end["status"], end["message"]), ("error", "Broke"))
        for _ in range(2):
            self.assertEqual(self.call("POST", "/api/ask", {"text": "more", "fresh": True})[0], 200)
            self.wait_end()
        code, out = self.call("POST", "/api/ask", {"text": "one too many"})
        self.assertEqual(code, 429, out)

    def test_cancel_and_busy(self):
        _, got = self.call("POST", "/api/ask", {"text": "sleep a while"})
        for _ in range(100):
            if self.runner.proc:
                break
            time.sleep(0.05)
        self.assertEqual(self.call("POST", "/api/ask", {"text": "meanwhile"})[0], 409)
        self.assertEqual(self.call("POST", "/api/ask/cancel", {})[0], 200)
        self.wait_end()
        self.assertEqual(self.events(got["id"])[-1]["status"], "cancelled")

    def test_a_turn_left_without_its_end(self):
        cid = "0f8f0000-0000-4000-8000-000000000000"
        (self.state / cid).mkdir()
        (self.state / cid / "events.jsonl").write_text(json.dumps({"type": "nightdrive_turn", "prompt": "x", "at": 1}) + "\n")
        (self.state / "current").write_text(cid + "\n")
        _, st = self.call("GET", "/api/ask/state")
        self.assertEqual((st["ask"]["running"], st["ask"]["status"]), (False, "error"))


class FlagsTest(unittest.TestCase):
    def test_the_desktops_flags_without_the_web(self):
        """setup.sh's flags for a turn without the web are all here, so a tool let in there is weighed here too."""
        text = (HERE.parents[1] / "hypr/scripts/ask-claude.d/setup.sh").read_text()
        block = text[text.index("flags=(${model"):]
        block = block[:block.index("\n}")]
        words = set(re.findall(r"--[a-zA-Z-]+", block)) | {"--tools"}
        self.assertEqual(words - set(turn.FIXED) - {"--model", "--mcp-config", "--append-system-prompt"}, set())
        for w in ("Bash", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch"):
            self.assertIn(w, turn.FIXED)
        f = turn.flags("id", False, "Name", "/m.json")
        self.assertEqual(f[f.index("--tools") + 1], "")

    def test_the_hub_server(self):
        cfg = turn.mcp_config("abc")["mcpServers"]["nightdrive"]
        self.assertTrue(cfg["args"][-1].endswith("config/mcp/hub.py"))
        self.assertIn("NIGHTDRIVE_ASK_ID=abc", cfg["args"])

    def test_child_env(self):
        os.environ["XDG_RUNTIME_DIR"] = "/run/user/1"
        os.environ["CREDENTIALS_DIRECTORY"] = "/run/creds"
        try:
            env = turn.child_env("/h", "id")
        finally:
            os.environ.pop("CREDENTIALS_DIRECTORY")
        self.assertNotIn("XDG_RUNTIME_DIR", env)
        self.assertNotIn("CREDENTIALS_DIRECTORY", env)
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", env)
        self.assertEqual((env["HOME"], env["NIGHTDRIVE_HOST"]), ("/h", "hub"))


if __name__ == "__main__":
    unittest.main()
