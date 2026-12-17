#!/usr/bin/env python3
"""An agent's shell leaves the user's Tasks window alone (#4445): run with `.github/ci/check.py --test
plugins/tasks/lib/window_guard_test.py`. With CLAUDECODE=1, `tasks search WORDS` prints what it finds (as `tasks list
--view all --query`) and the other commands that open the window refuse with a line saying what to use; neither calls
the window over IPC. --window opens it anyway, and without CLAUDECODE `tasks search` is the window's search as before.
`qs` and `hyprctl` are fakes that log their arguments, so nothing reaches a real window."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASKS = HERE.parent / "bin/tasks"

# Tasks runs and answers: `qs list` gives a Process ID, `ipc show` the target, `reveal` "shown"
FAKE_QS = """#!/bin/sh
echo "qs $*" >> "$FAKE_LOG"
case "$*" in
  list*) echo "  Process ID: 4242" ;;
  *"ipc"*"show"*) echo "target tasks" ;;
  *"call tasks reveal"*) echo shown ;;
esac
"""
FAKE_HYPRCTL = """#!/bin/sh
echo "hyprctl $*" >> "$FAKE_LOG"
case "$*" in *clients*) echo "[]" ;; esac
"""


class WindowGuard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name)
        fake = home / "bin"
        fake.mkdir()
        for name, body in (("qs", FAKE_QS), ("hyprctl", FAKE_HYPRCTL)):
            (fake / name).write_text(body)
            (fake / name).chmod(0o755)
        self.log = home / "calls.log"
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "XDG_RUNTIME_DIR")
               and not k.startswith("NIGHTDRIVE_TASKS")}
        env.update(HOME=str(home), PATH=f"{fake}:{env.get('PATH', '/usr/bin:/bin')}", FAKE_LOG=str(self.log),
                   XDG_DATA_HOME=str(home / "data"), XDG_STATE_HOME=str(home / "state"),
                   XDG_CONFIG_HOME=str(home / "config"), NIGHTDRIVE_TASKS_NO_SIGNALS="1")
        self.env = env
        # The tasks are added with the CLI alone: bin/tasks' add would ask the (fake) window to refresh
        for title in ("Fix remind_events parsing", "Buy milk"):
            subprocess.run([sys.executable, str(HERE / "cli.py"), "add", "--list", "Home", "--", title],
                           env=env, check=True, capture_output=True, timeout=30)

    def tearDown(self):
        self.tmp.cleanup()

    def tasks(self, *argv, agent=False):
        env = dict(self.env, CLAUDECODE="1") if agent else self.env
        return subprocess.run([str(TASKS), *argv], env=env, capture_output=True, text=True, timeout=30)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_agent_search_prints_and_calls_nothing(self):
        p = self.tasks("search", "remind_events", agent=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Fix remind_events parsing", p.stdout)
        self.assertNotIn("Buy milk", p.stdout)
        self.assertEqual(self.calls(), [])

    def test_agent_search_json(self):
        p = self.tasks("search", "--json", "milk", agent=True)
        self.assertEqual([t["title"] for t in json.loads(p.stdout)["tasks"]], ["Buy milk"])
        self.assertEqual(self.calls(), [])

    def test_agent_search_by_number(self):
        p = self.tasks("search", "#2", "--json", agent=True)
        self.assertEqual(json.loads(p.stdout)["title"], "Buy milk", p.stderr)

    def test_agent_window_commands_refuse(self):
        for argv in (["task", "1"], ["window", "1"], ["new"], ["project", "Home"], ["settings"], ["open"], [],
                     ["do", "1"], ["done-here", "1"]):
            p = self.tasks(*argv, agent=True)
            self.assertEqual(p.returncode, 1, argv)
            self.assertIn("opens the user's Tasks window", p.stderr)
            self.assertEqual(len(p.stderr.strip().splitlines()), 1, p.stderr)
        self.assertEqual(self.calls(), [])

    def test_agent_window_flag_opens_it(self):
        p = self.tasks("search", "--window", "milk", agent=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("qs ipc -p", "\n".join(self.calls()))
        self.assertTrue(any(c.endswith("call tasks search milk") for c in self.calls()), self.calls())

    def test_without_agent_search_is_the_windows(self):
        p = self.tasks("search", "remind_events")
        self.assertEqual((p.returncode, p.stdout), (0, ""), p.stderr)
        self.assertTrue(any(c.endswith("call tasks search remind_events") for c in self.calls()), self.calls())

    def test_agent_reads_still_work(self):
        p = self.tasks("list", "--query", "milk", agent=True)
        self.assertIn("Buy milk", p.stdout)


if __name__ == "__main__":
    unittest.main()
