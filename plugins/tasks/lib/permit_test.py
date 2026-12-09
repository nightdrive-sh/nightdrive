#!/usr/bin/env python3
"""A card goes with its call (#4243, permit.py, runs.waited_for): run with `.github/ci/check.py --test
plugins/tasks/lib/permit_test.py`. A Nightdrive PM's Write card kept Allow spinning for hours after Claude Code had
given the call up (its 30 min idle limit). Here the card goes when Claude Code cancels the call, when permit.py is
stopped, when its time is up, and when its server is gone without a word; Claude's memory and plan files don't ask at
all; and a turn's server is given a timeout past permit.WAIT. Claude Code is work_test.py's fake, and permit.py is
run as Claude Code runs it."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import claude_files  # noqa: E402
import permit  # noqa: E402
import turn  # noqa: E402
import work_test  # noqa: E402


class OwnFiles(unittest.TestCase):
    def test_memory_and_plans_only(self):
        with tempfile.TemporaryDirectory() as home:
            for d in (".claude", ".claude-feature", ".claudex", "other"):
                (Path(home) / d).mkdir()
            env = {"CLAUDE_CONFIG_DIR": "/srv/conf"}
            yes = (".claude/projects/-home-x/memory/a.md", ".claude-feature/projects/p/memory/MEMORY.md",
                   ".claude/plans/plan.md", ".claude-feature/plans/x.md")
            no = (".claude/projects/p/a.jsonl", ".claude/settings.json", ".claude/projects/p/memory",
                  ".claude/plans", ".claudex/plans/x.md", "other/plans/x.md",
                  ".claude/projects/p/memory/../../../settings.json", ".claude/plans/../settings.json")
            for rel in yes:
                self.assertTrue(claude_files.own("Write", {"file_path": f"{home}/{rel}"}, home, env), rel)
                self.assertTrue(claude_files.own("Edit", {"file_path": f"{home}/{rel}"}, home, env), rel)
            for rel in no:
                self.assertFalse(claude_files.own("Write", {"file_path": f"{home}/{rel}"}, home, env), rel)
            self.assertTrue(claude_files.own("Write", {"file_path": "/srv/conf/plans/p.md"}, home, env))
            self.assertFalse(claude_files.own("Bash", {"command": f"rm {home}/.claude/plans/p.md"}, home, env))
            self.assertFalse(claude_files.own("Write", {"file_path": ".claude/plans/p.md"}, home, env))


class Timeout(unittest.TestCase):
    def test_server_waits_past_the_card(self):
        with tempfile.TemporaryDirectory() as d:
            was, turn.RUNS = turn.RUNS, Path(d)
            try:
                a = turn.argv({"claude": "claude", "sid": "s", "name": "n", "mode": "do"}, False)
                server = json.loads(Path(a[a.index("--mcp-config") + 1]).read_text())["mcpServers"]["tasks"]
            finally:
                turn.RUNS = was
        self.assertGreater(server["timeout"], permit.WAIT * 1000)
        self.assertGreater(server["timeout"], 1_800_000)       # Claude Code's own idle limit for a stdio server


class CardGoes(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))

    def start(self, wait=None):
        self.project()
        self.fake_claude()
        self.env["FAKE_SLEEP"] = "8"                    # a turn running, as a question only lives in one
        self.sid = self.tasks("start", "--json", "1")["session"]
        self.runs = Path(self.env["XDG_STATE_HOME"]) / "nightdrive/tasks/runs"
        env = {**self.env, "NIGHTDRIVE_RUNS": str(self.runs), **({"NIGHTDRIVE_PERMIT_WAIT": wait} if wait else {})}
        self.mcp = subprocess.Popen([sys.executable, str(HERE / "permit.py"), self.sid], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, text=True, env=env)
        self.addCleanup(self.close)
        self.rpc(1, "initialize", {})
        self.mcp.stdout.readline()

    def close(self):
        if self.mcp.poll() is None:
            self.mcp.kill()
        self.mcp.wait(timeout=10)
        self.mcp.stdin.close()
        self.mcp.stdout.close()
        self.tasks("stop", "1", ok=False)

    def rpc(self, mid, method, params):
        message = {"jsonrpc": "2.0", "method": method, "params": params, **({"id": mid} if mid else {})}
        self.mcp.stdin.write(json.dumps(message) + "\n")
        self.mcp.stdin.flush()

    def ask(self, mid, tool="Write", given=None):
        self.rpc(mid, "tools/call", {"name": "ask", "arguments": {"tool_name": tool,
                                                                   "input": given or {"file_path": "/etc/x"}}})

    def card(self):
        return self.tasks("runs", "--json")[self.sid]["ask"]

    def gone(self):
        end = time.time() + 10
        while self.card() is not None:
            self.assertLess(time.time(), end, "the card stayed")
            time.sleep(0.2)

    def test_cancelled(self):
        self.start()
        self.ask(2)
        self.until(self.card)
        self.rpc(None, "notifications/cancelled", {"requestId": 2})
        self.gone()
        self.assertFalse((self.runs / f"{self.sid}.ask.json").exists())
        # The server goes on: the next question gets its card and its answer
        self.ask(3)
        self.until(self.card)
        self.tasks("permit", "1", "allow")
        reply = json.loads(self.mcp.stdout.readline())
        self.assertEqual(reply["id"], 3)                  # nothing was written for the cancelled one
        self.assertEqual(json.loads(reply["result"]["content"][0]["text"])["behavior"], "allow")

    def test_answer_for_the_ask_before(self):
        """An Allow sent for one ask never allows the next one (#4777): Companion's comes a moment late"""
        self.start()
        self.ask(2)
        shown = self.until(self.card)["id"]
        self.tasks("permit", "--request", shown, "1", "deny")           # answered at the desktop
        self.assertEqual(json.loads(self.mcp.stdout.readline())["id"], 2)
        self.ask(3, given={"file_path": "/etc/y"})
        now = self.until(self.card)["id"]
        self.assertNotEqual(now, shown)
        for old in (shown, ""):
            self.assertIn("something else", self.tasks("permit", f"--request={old}", "1", "allow", ok=False).stderr)
        self.assertFalse((self.runs / f"{self.sid}.answer.json").exists())
        self.assertEqual(self.card()["id"], now)                        # still waits
        self.tasks("permit", f"--request={now}", "1", "allow")
        reply = json.loads(self.mcp.stdout.readline())
        self.assertEqual(reply["id"], 3)
        self.assertEqual(json.loads(reply["result"]["content"][0]["text"])["behavior"], "allow")

    def test_stopped(self):
        self.start()
        self.ask(2)
        self.until(self.card)
        self.mcp.send_signal(signal.SIGTERM)
        self.mcp.wait(timeout=10)
        self.assertFalse((self.runs / f"{self.sid}.ask.json").exists())

    def test_killed(self):
        # SIGKILL leaves the file: the window still doesn't show it, as its server is gone
        self.start()
        self.ask(2)
        self.until(self.card)
        self.mcp.kill()
        self.mcp.wait(timeout=10)
        self.assertTrue((self.runs / f"{self.sid}.ask.json").exists())
        self.assertIsNone(self.card())
        self.assertIn("isn't asking", self.tasks("permit", "1", "allow", ok=False).stderr)

    def test_time_up(self):
        self.start(wait="2")
        self.ask(2)
        self.until(self.card)
        reply = json.loads(self.mcp.stdout.readline())        # after 2 s: no one answered
        self.assertEqual(json.loads(reply["result"]["content"][0]["text"])["behavior"], "deny")
        self.gone()

    def test_memory_writes_without_a_card(self):
        self.start()
        home = Path(self.env["HOME"])
        (home / ".claude-feature").mkdir(exist_ok=True)
        path = home / ".claude-feature/projects/-home-x/memory/note.md"
        self.ask(2, "Write", {"file_path": str(path), "content": "x"})
        reply = json.loads(self.mcp.stdout.readline())
        self.assertEqual(json.loads(reply["result"]["content"][0]["text"])["behavior"], "allow")
        self.assertIsNone(self.card())


if __name__ == "__main__":
    unittest.main()
