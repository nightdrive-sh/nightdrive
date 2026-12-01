#!/usr/bin/env python3
"""Claude's done leaves a task ready for the user's Done (#4054): `.github/ci/check.py --test
plugins/tasks/lib/ready_test.py`. Only the user marks a task done: Claude's `tasks done` (its tool, NIGHTDRIVE_MCP, or a
Claude session's shell, CLAUDECODE) keeps it open with ready in --json and [r] in the text; the user's Done (the
window says user, a shell without Claude's variables) ticks it off and clears ready, as `tasks undone` and the task's
next turn (work.start, work.say) do."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent


class Ready(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("XDG_", "NIGHTDRIVE_")) and k != "CLAUDECODE"}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv, **env):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env={**self.env, **env}, timeout=30)

    def ok(self, *argv, **env):
        p = self.run_cli(argv[0], "--json", *argv[1:], **env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_claudes_done_is_ready(self):
        for env in ({"NIGHTDRIVE_MCP": "1"}, {"CLAUDECODE": "1"}):
            t = self.ok("add", "--waiting", "the commit", "Ship it")
            r = self.ok("done", str(t["number"]), **env)
            self.assertEqual((r["done"], r["ready"], r["waiting"]), (False, True, ""), env)
            self.assertTrue(r["ready_at"])
            listed = {x["id"]: x for x in self.ok("list")["tasks"]}
            self.assertTrue(listed[t["id"]]["ready"], "open, among the open ones")
            self.assertIn("[r] Ship it", self.run_cli("show", str(t["number"])).stdout
                          + self.run_cli("list").stdout)
            # Said again, it stays ready
            self.assertTrue(self.ok("done", str(t["number"]), **env)["ready"])

    def test_the_users_done_ticks_it_off(self):
        t = self.ok("add", "Ship it")
        self.ok("done", str(t["number"]), NIGHTDRIVE_MCP="1")
        r = self.ok("done", str(t["number"]))
        self.assertEqual((r["done"], r["ready"], r["ready_at"]), (True, False, ""))
        # The window says user, even when started from a Claude session's shell
        u = self.ok("add", "Other")
        self.ok("done", str(u["number"]), CLAUDECODE="1")
        self.assertTrue(self.ok("done", str(u["number"]), CLAUDECODE="1", NIGHTDRIVE_TASKS_BY="user")["done"])
        # Opened again, it isn't ready either
        self.assertEqual(self.ok("undone", str(u["number"]))["ready"], False)

    def test_undone_takes_ready_back(self):
        t = self.ok("add", "Ship it")
        self.ok("done", str(t["number"]), NIGHTDRIVE_MCP="1")
        r = self.ok("undone", str(t["number"]), NIGHTDRIVE_MCP="1")
        self.assertEqual((r["done"], r["ready"]), (False, False))
        self.assertEqual(self.run_cli("undone", str(t["number"])).returncode, 1, "neither done nor ready")

    def test_a_new_turn_clears_it(self):
        t = self.ok("add", "Ship it")
        self.ok("done", str(t["number"]), NIGHTDRIVE_MCP="1")
        with mock.patch.dict(os.environ, {k: v for k, v in self.env.items() if k.startswith(("NIGHTDRIVE_", "XDG_"))}):
            sys.path.insert(0, str(HERE))
            import store
            import track
            _, _, task = store.find(str(t["number"]))
            self.assertTrue(track.ready(task))
            track.unready(str(t["number"]))       # what work.start and work.say do first
            _, _, task = store.find(str(t["number"]))
            self.assertEqual(track.ready(task), "")
        self.assertFalse(self.ok("show", str(t["number"]))["ready"])


if __name__ == "__main__":
    unittest.main()
