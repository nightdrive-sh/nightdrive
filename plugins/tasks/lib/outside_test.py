#!/usr/bin/env python3
"""The session outside Tasks kept on a task (#3994): `check.py --test plugins/tasks/lib/outside_test.py`. A terminal's
session is kept; the task's own, another task's, a project manager's and the user's own changes are not; and the caller
is found up the process tree by Claude Code's sessions/PID.json. A line added to another task's note (a release line)
doesn't keep it, one naming the task's own number does (#4002)."""

import json
import subprocess
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import outside  # noqa: E402
import signal_emit  # noqa: E402
from ics import Task  # noqa: E402

HERE = Path(__file__).resolve().parent

TERMINAL = {"id": "5e5510aa-0000-4000-8000-000000000001", "name": "Brave SIGTRAP"}


def claude_env(**more):
    """A Claude tool's environment (NIGHTDRIVE_MCP) without a task or project manager of its own"""
    env = {k: v for k, v in os.environ.items() if k not in ("NIGHTDRIVE_TASK", "NIGHTDRIVE_PM", "CLAUDECODE")}
    return mock.patch.dict(os.environ, {**env, "NIGHTDRIVE_MCP": "1", **more}, clear=True)


class Note(unittest.TestCase):
    def setUp(self):
        self.said = mock.patch.object(signal_emit, "SAID", "")
        self.said.start()
        self.addCleanup(self.said.stop)

    def test_a_terminal_session_is_kept(self):
        t = Task.new("x")
        with claude_env():
            self.assertTrue(outside.note(t, 3990, TERMINAL))
        self.assertEqual(outside.of(t), TERMINAL)
        # Written and read again
        self.assertEqual(outside.of(Task(str(t))), TERMINAL)

    def test_none_at_first(self):
        self.assertIsNone(outside.of(Task.new("x")))

    def test_the_tasks_own_session_isnt(self):
        t = Task.new("x")
        with claude_env():
            self.assertFalse(outside.note(t, 3990, TERMINAL, own=TERMINAL["id"]))
        self.assertIsNone(outside.of(t))

    def test_another_tasks_session_isnt(self):
        t = Task.new("x")
        with claude_env(NIGHTDRIVE_TASK="3994"):
            self.assertFalse(outside.note(t, 3706, TERMINAL))
        with claude_env(NIGHTDRIVE_TASK="3990"):     # a terminal-or-claude --task session of its own
            self.assertTrue(outside.note(t, 3990, TERMINAL))

    def test_a_project_managers_isnt(self):
        t = Task.new("x")
        with claude_env(NIGHTDRIVE_PM="abc"):
            self.assertFalse(outside.note(t, 1, TERMINAL))
        with claude_env():
            self.assertFalse(outside.note(t, 1, {"id": "pm", "name": "Nightdrive PM"}))
            self.assertFalse(outside.note(t, 1, {"id": "pm", "name": "Cold Start Project Manager"}))
            # A topic that only mentions one is a session as any other (claude-sessions' rule, #3079)
            self.assertTrue(outside.note(t, 1, {"id": "s", "name": "#3078 Companion PM order"}))

    def test_the_users_own_change_isnt(self):
        t = Task.new("x")
        env = {k: v for k, v in os.environ.items() if k not in ("NIGHTDRIVE_MCP", "CLAUDECODE")}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertFalse(outside.note(t, 1, TERMINAL))
        with claude_env(), mock.patch.object(signal_emit, "SAID", "user"):     # the window, started from a session
            self.assertFalse(outside.note(t, 1, TERMINAL))
        self.assertIsNone(outside.of(t))

    def test_a_later_session_takes_its_place(self):
        t = Task.new("x")
        with claude_env():
            outside.note(t, 1, TERMINAL)
            outside.note(t, 1, {"id": "other", "name": ""})
        self.assertEqual(outside.of(t), {"id": "other", "name": ""})


class ItsWork(unittest.TestCase):
    def test_a_line_naming_the_task(self):
        self.assertTrue(outside.its_work("f1930844 Tasks: a fix (#3994)", 3994))
        self.assertFalse(outside.its_work("- [ ] A release line (#3994, f1930844)", 3706))
        self.assertFalse(outside.its_work("about #39940", 3994))     # another number that starts the same
        self.assertFalse(outside.its_work("", 3994))
        self.assertFalse(outside.its_work(None, 3994))
        self.assertFalse(outside.its_work("#0", 0))


class Caller(unittest.TestCase):
    def test_found_up_the_process_tree(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "sessions").mkdir()
            (Path(d) / "sessions" / f"{os.getpid()}.json").write_text(
                json.dumps({"sessionId": TERMINAL["id"], "name": TERMINAL["name"]}), encoding="utf-8")
            # This test is the session, two processes up from the caller (a shell between): the processes above the
            # test may be none but PID 1, in a container
            code = "import json, sys; sys.path.insert(0, sys.argv[1]); import outside; print(json.dumps(outside.caller()))"
            r = subprocess.run(["sh", "-c", '"$@"; exit $?', "sh", sys.executable, "-c", code,
                                str(Path(outside.__file__).parent)],
                               env=dict(os.environ, CLAUDE_CONFIG_DIR=d), capture_output=True, text=True)
            self.assertEqual(json.loads(r.stdout or "null"), TERMINAL, r.stderr)

    def test_none_without_a_record(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(outside, "config_dirs", return_value=[d]):
            self.assertEqual(outside.caller(), {})


class Cli(unittest.TestCase):
    """cli.py run by a Claude session in a terminal: its record is this test's process, cli.py's parent"""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        conf = home / "claude"
        (conf / "sessions").mkdir(parents=True)
        (conf / "sessions" / f"{os.getpid()}.json").write_text(
            json.dumps({"sessionId": TERMINAL["id"], "name": TERMINAL["name"]}), encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE"))}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(home / "tasks"), XDG_STATE_HOME=str(home / "state"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1", CLAUDE_CONFIG_DIR=str(conf))

    def tearDown(self):
        self.tmp.cleanup()

    def ok(self, *argv, **env):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), argv[0], "--json", *argv[1:]], capture_output=True,
                           text=True, env={**self.env, **env}, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_waiting_set_from_a_terminal(self):
        t = self.ok("add", "--list", "Nightdrive", "Brave SIGTRAP")
        self.assertIsNone(t["outside"])             # a command typed in a terminal is the user's
        r = self.ok("edit", "--waiting", "the commit waits for your yes", str(t["number"]), NIGHTDRIVE_MCP="1")
        self.assertEqual(r["outside"], TERMINAL)
        # A change of its title alone isn't work on it: a later session's rename keeps the first
        self.env["CLAUDE_CONFIG_DIR"] = str(Path(self.tmp.name) / "none")
        r = self.ok("edit", "--title", "Brave crashes", str(t["number"]), NIGHTDRIVE_MCP="1")
        self.assertEqual(r["outside"], TERMINAL)

    def test_a_line_added_to_another_tasks_note_isnt(self):
        """A release line or a side note on another task doesn't make it the session's (#4002)"""
        t = self.ok("add", "--list", "Nightdrive", "Nightdrive 0.7.0: julkaisu")
        n = str(t["number"])
        r = self.ok("edit", "--note-append", "- [ ] Tasks names a terminal's session (#3994, f1930844)", n,
                    NIGHTDRIVE_MCP="1")
        self.assertIsNone(r["outside"])
        # Its own commit, "(#N)", is its work; and so are its waiting and its done
        r = self.ok("edit", "--note-append", f"abc1234 Fix the release script (#{n})", n, NIGHTDRIVE_MCP="1")
        self.assertEqual(r["outside"], TERMINAL)
        u = self.ok("add", "--list", "Nightdrive", "y")
        r = self.ok("done", str(u["number"]), NIGHTDRIVE_MCP="1")
        self.assertEqual(r["outside"], TERMINAL)

    def test_the_windows_own_done_isnt(self):
        t = self.ok("add", "--list", "Nightdrive", "x")
        r = self.ok("done", str(t["number"]), CLAUDECODE="1", NIGHTDRIVE_TASKS_BY="user")
        self.assertIsNone(r["outside"])


if __name__ == "__main__":
    unittest.main()
