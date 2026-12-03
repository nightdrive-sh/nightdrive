#!/usr/bin/env python3
"""A project on another computer (#4203, remote.py): `.github/ci/check.py --test plugins/tasks/lib/remote_test.py`.
HOST:PATH is told from a folder here; the bundle a host gets runs alone (permit.py answers MCP from it); a run goes
to the host and is mirrored back (its events, its transcript as the thread, its end), a message written while it
runs reaches it and leaves the queue here, and the host's queue copy is written only once all taken is seen.

"ssh" here is a stand-in that runs the command on this computer, in the test's home (the real thing was tried over
ssh by hand: README › On another computer), and Claude Code is work_test.py's fake."""
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
import zlib
import base64
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import work_test  # noqa: E402

FAKE_SSH = f"""#!{sys.executable}
import os, sys
a = sys.argv[1:]
while a and a[0] == "-o":
    a = a[2:]
host, cmd = a[0], a[1]
if host == "nowhere":
    sys.stderr.write("ssh: Could not resolve hostname nowhere\\n")
    sys.exit(255)
os.execvp("sh", ["sh", "-c", cmd])
"""


class Parse(unittest.TestCase):
    def test_host_path(self):
        import remote
        self.assertEqual(remote.parse("server:~/Projects/x"), ("server", "~/Projects/x"))
        self.assertEqual(remote.parse("jari@mac.local:/Users/jari/app"), ("jari@mac.local", "/Users/jari/app"))
        for here in ("/home/x/dotfiles", "~/dotfiles", "./x:y", "", "host:", "a/b:c"):
            self.assertIsNone(remote.parse(here), here)

    def test_remote_spec_leaves_this_computers_paths(self):
        import remote
        spec = {"sid": "s", "number": 3, "name": "#3 x", "mode": "do", "prompt": "hi", "dir": "h:/srv/app",
                "mcp": {"nightdrive": {}}, "claude": "/home/me/.local/bin/claude",
                "env": {"CLAUDE_CONFIG_DIR": "/home/me/.claude-work", "NIGHTDRIVE_TASKS_DIR": "/home/me/t",
                        "NIGHTDRIVE_TASKS_PERMISSION_MODE": "default", "ENABLE_CLAUDEAI_MCP_SERVERS": "false"}}
        out = remote.remote_spec(spec)
        self.assertEqual((out["dir"], out["mcp"], out["claude"]), ("/srv/app", None, ""))
        self.assertEqual(out["env"], {"NIGHTDRIVE_TASKS_PERMISSION_MODE": "default",
                                      "ENABLE_CLAUDEAI_MCP_SERVERS": "false"})


class Bundle(unittest.TestCase):
    def test_runs_alone(self):
        """What a host is given is all permit.py needs: unpacked by itself, it answers MCP's first calls"""
        import remote
        with tempfile.TemporaryDirectory() as d:
            _, line = remote.bundle()
            tarfile.open(fileobj=io.BytesIO(zlib.decompress(base64.b64decode(line)))).extractall(d)
            calls = "".join(json.dumps(c) + "\n" for c in (
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}))
            p = subprocess.run([sys.executable, f"{d}/plugins/tasks/lib/permit.py", "x"], input=calls, text=True,
                               capture_output=True, timeout=30, cwd=d,
                               env={"HOME": d, "PATH": os.environ.get("PATH", ""), "NIGHTDRIVE_RUNS": d})
            answers = [json.loads(l) for l in p.stdout.splitlines()]
            self.assertEqual(answers[1]["result"]["tools"][0]["name"], "ask", p.stderr)


class Queue(unittest.TestCase):
    def test_copy_waits_for_what_was_taken(self):
        """The mirror's queue isn't written over a take it hasn't seen: the taken message would come back"""
        import remote_agent
        with tempfile.TemporaryDirectory() as d:
            remote_agent.RUNS = Path(d)
            (Path(d) / "s.taken").write_text('"first"\n')
            self.assertFalse(remote_agent.sync_queue("s", ["first", "second"], 0))
            self.assertFalse((Path(d) / "s.queue").exists())
            (Path(d) / "s.json").write_text("{}")
            self.assertTrue(remote_agent.sync_queue("s", ["second"], 1))
            self.assertEqual(remote_agent.queued("s"), ["second"])
            self.assertTrue(remote_agent.sync_queue("s", [], 1))
            self.assertFalse((Path(d) / "s.queue").exists())


class Remote(unittest.TestCase):
    setUp_, tearDown_, tasks, fake_claude, calls, until = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until"))

    def setUp(self):
        self.setUp_()
        ssh = self.home / "ssh"
        ssh.write_text(FAKE_SSH)
        ssh.chmod(0o755)
        self.env.update(NIGHTDRIVE_TASKS_SSH=str(ssh), NIGHTDRIVE_MIRROR_IDLE="1")
        self.env.pop("XDG_RUNTIME_DIR", None)       # no user manager: setsid on both sides
        self.there = self.home / "srv/app"
        self.there.mkdir(parents=True)

    def tearDown(self):
        self.tearDown_()

    def runs(self):
        return self.tasks("runs", "--json")

    def test_folder(self):
        self.tasks("add", "--list", "Nightdrive", "--", "Remote work")
        self.assertIn("No such folder on host", self.tasks("folder", "Nightdrive", "host:/nope", ok=False).stderr)
        self.assertIn("Couldn't reach nowhere", self.tasks("folder", "Nightdrive", "nowhere:/x", ok=False).stderr)
        self.fake_claude()
        out = self.tasks("folder", "--json", "Nightdrive", f"host:{self.there}")
        self.assertEqual((out["folder"], out["host"], out["worktree"]), (f"host:{self.there}", "host", False))
        self.assertEqual(out["claude"], self.env["NIGHTDRIVE_CLAUDE"])
        # Read again without a connection: as it was set
        self.assertEqual(self.tasks("folder", "--json", "Nightdrive")["folder"], f"host:{self.there}")

    def test_a_run_there(self):
        self.tasks("add", "--list", "Nightdrive", "--", "Remote work")
        log = self.fake_claude()
        self.tasks("folder", "Nightdrive", f"host:{self.there}")
        self.env["FAKE_SLEEP"] = "2"
        started = self.tasks("start", "--json", "1")
        self.assertEqual(started["dir"], f"host:{self.there}")
        sid = started["session"]
        first = self.calls(log, 1)[0]
        self.assertEqual(first["cwd"], str(self.there))
        self.assertIn("Do task #1", first["argv"][-1])
        self.assertNotIn("worktree", first["argv"][-1])
        self.assertTrue(self.until(lambda: self.runs().get(sid, {}).get("running")))
        runs_here = self.home / "state/nightdrive/tasks/runs"
        # Written while it runs: given to Claude there at once and read in the same turn, as here (#4308)
        self.until((runs_here / f"{sid}.live").exists)
        self.assertTrue(self.tasks("say", "--json", "1", "and more")["sent"])
        self.until(self.home.joinpath("absorbed.jsonl").exists)
        self.until(lambda: not self.runs()[sid]["running"] and self.runs()[sid]["status"] == "done")
        self.assertEqual(len(self.calls(log, 1)), 1)
        self.assertEqual((runs_here / f"{sid}.queue").read_text() if (runs_here / f"{sid}.queue").exists() else "", "")
        # The host's events and transcript, the same here; the thread from it
        there = self.home / "state/nightdrive/remote-runs"
        self.until(lambda: (runs_here / f"{sid}.jsonl").read_bytes() == (there / f"{sid}.jsonl").read_bytes())
        thread = self.tasks("thread", "--json", "1")["thread"]
        self.assertEqual([l["text"] for l in thread if l["role"] == "assistant"], ["ok", "Heard: and more"])
        self.assertIsNone(self.tasks("show", "--json", "1").get("worktree"))
        # The mirror ends with the run: nothing says it runs
        self.until(lambda: not (runs_here / f"{sid}.pid").exists())

    def test_a_stop_there_gives_back_what_wasnt_read(self):
        # Given to Claude there, never read in before the Stop: waiting in Tasks' queue again (turn.give_back)
        self.tasks("add", "--list", "Nightdrive", "--", "Remote work")
        log = self.fake_claude()
        self.tasks("folder", "Nightdrive", f"host:{self.there}")
        self.env["FAKE_SLEEP"], self.env["FAKE_STEP"] = "30", "30"
        sid = self.tasks("start", "--json", "1")["session"]
        self.calls(log, 1)
        runs_here = self.home / "state/nightdrive/tasks/runs"
        self.until((runs_here / f"{sid}.live").exists)
        self.assertTrue(self.tasks("say", "--json", "1", "Stop now")["sent"])
        self.until((runs_here / f"{sid}.sent").exists)          # taken there, shown sent here
        self.assertEqual(self.tasks("thread", "--json", "1")["thread"][-1]["pending"], "sent")
        self.tasks("stop", "1")
        self.until(lambda: not self.runs()[sid]["running"])
        self.until(lambda: self.runs()[sid]["queued"] == 1)
        self.assertEqual(self.tasks("thread", "--json", "1")["thread"][-1]["pending"], "queued")


if __name__ == "__main__":
    unittest.main()
