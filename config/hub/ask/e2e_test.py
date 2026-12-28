"""nightdrive-hub-ask end to end, without the network or a real Claude: server.py as the unit runs it (under python3.9
too when it is in PATH, the Hub's EL9 has 3.9) in a throwaway home, joined to the Hub in memory (config/hub/lib's
testhub). A fake Claude Code reads the --mcp-config it is given, starts that server (config/mcp/hub.py) and adds a task
through it, as a turn would. Seen: the copy fetched from the Hub before the turn, the task added in the copy and sent
to the Hub after it, the copy named "hub". The same for an episode put in Podcasts' Up Next (#5742).

    .github/ci/check.py --test config/hub/ask/e2e_test.py
"""
import hashlib
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
import client as hubclient  # noqa: E402
import testhub  # noqa: E402

OWNER = "owner@example.com"
PYTHON = shutil.which("python3.9") or sys.executable

# A turn: the MCP server from the config Claude was given, its tasks_add, then a result as Claude prints it
FAKE_CLAUDE = r"""#!%s
import json, os, subprocess, sys
args = sys.argv[1:]
cfg = json.load(open(args[args.index("--mcp-config") + 1]))["mcpServers"]["nightdrive"]
p = subprocess.Popen([cfg["command"]] + cfg["args"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
def call(i, method, params):
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n")
    p.stdin.flush()
    return json.loads(p.stdout.readline())
call(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "fake"}})
tools = [t["name"] for t in call(2, "tools/list", {})["result"]["tools"]]
got = call(3, "tools/call", {"name": "tasks_add", "arguments": {"title": "Added on the Hub"}})
new = json.loads(call(4, "tools/call", {"name": "podcasts_episodes", "arguments": {}})["result"]["content"][0]["text"])["items"]
queued = call(5, "tools/call", {"name": "podcasts_queue", "arguments": {"episode": new[0]["id"], "where": "end"}}) if new else None
p.stdin.close(); p.wait()
seed = os.path.isfile(os.path.join(os.environ["HOME"], "Notes", "Seed.md"))
print(json.dumps({"type": "system", "tools": tools, "added": got.get("result", got), "seed": seed, "queued": queued}), flush=True)
print(json.dumps({"type": "result", "is_error": False, "result": "Added it."}))
"""


class UnixHTTP(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=10)
        self.path_ = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(self.path_)


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.home = root / "home"
        self.home.mkdir()
        # The folder of its versions, as the unit gives it: the newest is run, and an update takes the old one's place
        self.versions = root / "versions"
        self.versions.mkdir()
        (self.versions / "2.1.99").write_text("#!/bin/sh\nexit 9\n")
        (self.versions / "2.1.99").chmod(0o755)
        self.claude = self.versions / "2.1.100"
        self.claude.write_text(FAKE_CLAUDE % PYTHON)
        self.claude.chmod(0o755)
        self.hub = testhub.TestHub()
        c = hubclient.Client(self.hub.url)
        body = b"# Seed\n\nFrom the phone.\n"
        c.put("notes", "Seed.md", body, 0, hashlib.sha256(body).hexdigest())
        for path, doc in self.podcast().items():
            body = json.dumps(doc).encode()
            c.put("podcasts", path, body, 0, hashlib.sha256(body).hexdigest())
        c.close()
        self.sock = str(root / "run/ask.sock")
        # The unit's environment: its HOME only, nothing of the desktop's (the peer check is the test's own uid,
        # as nothing here runs tailscaled)
        env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
        code = ("import sys, os; sys.argv[0] = %r; sys.path.insert(0, %r); import server; "
                "server.TAILSCALED_UID = os.getuid(); server.main(sys.argv[1:])" % (
                    str(HERE / "server.py"), str(HERE)))
        self.proc = subprocess.Popen([PYTHON, "-I", "-c", code, "--socket", self.sock, "--hub", self.hub.url,
                                      "--owner", OWNER, "--claude", str(self.versions)], env=env,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    @staticmethod
    def podcast():
        """A subscription with an episode, as the Hub's own service leaves them"""
        sys.path.append(str(HERE.parents[2] / "plugins/podcasts/lib"))
        import podfeed
        import testfeeds
        feed = "https://feeds.example.com/bread.xml"
        doc = podfeed.parse(testfeeds.rss("Bread", testfeeds.item("b1", 1)), feed)
        return {"subs/%s.json" % doc["id"]: {"v": 1, "id": doc["id"], "feed": feed, "title": "Bread", "author": "", "image": "", "added": 1},
                "feeds/%s.json" % doc["id"]: doc}

    def tearDown(self):
        self.proc.terminate()
        self.proc.wait(timeout=10)
        self.proc.stdout.close()
        self.hub.stop()
        self.tmp.cleanup()

    def call(self, method, path, body=None):
        c = UnixHTTP(self.sock)
        c.request(method, path, body=json.dumps(body).encode() if body is not None else None,
                  headers={"Tailscale-User-Login": OWNER, "X-Companion": "1"})
        r = c.getresponse()
        out = json.loads(r.read() or b"{}")
        c.close()
        return r.status, out

    def until(self, check, what, wait=60):
        end = time.monotonic() + wait
        while time.monotonic() < end:
            if self.proc.poll() is not None:
                self.fail("the service stopped: " + self.proc.stdout.read())
            got = check()
            if got:
                return got
            time.sleep(0.1)
        self.fail(what)

    def test_a_turn_on_the_copy(self):
        self.until(lambda: os.path.exists(self.sock), "the service didn't listen")
        code, got = self.call("POST", "/api/ask", {"text": "Add a task"})
        self.assertEqual(code, 200, got)
        cid = got["id"]
        st = self.until(lambda: (lambda s: s if s["ask"].get("status") else None)(self.call("GET", "/api/ask/state")[1]),
                        "the turn didn't end")
        self.assertEqual(st["ask"]["status"], "done")
        events = [json.loads(ln) for ln in
                  (self.home / ".local/state/nightdrive/ask" / cid / "events.jsonl").read_text().splitlines()]
        turn = next(e for e in events if e.get("type") == "system")
        self.assertTrue(turn["seed"], "the Hub's note was fetched before the turn")
        self.assertIn("tasks_add", turn["tools"])
        self.assertNotIn("tasks_run", turn["tools"])
        self.assertNotIn("isError", turn["added"], turn["added"])
        # Sent to the Hub after the turn
        self.until(lambda: any(b"Added on the Hub" in body for body in self.hub.live("tasks").values()),
                   "the task didn't reach the Hub")
        self.assertNotIn("isError", (turn["queued"] or {}).get("result", {"isError": "no episode"}), turn["queued"])
        self.until(lambda: any(p == "queue.json" and b"Episode b1" in body for p, body in self.hub.live("podcasts").items()),
                   "Up Next didn't reach the Hub")


if __name__ == "__main__":
    unittest.main()
