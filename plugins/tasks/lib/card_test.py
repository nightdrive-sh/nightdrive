#!/usr/bin/env python3
"""Claude's confirmation card names a task (#4917): run with `.github/ci/check.py --test plugins/tasks/lib/card_test.py`.
tasks_trash's card showed the raw id (26cbe3aa-…), which said nothing about which task would go; `tasks card ID`
gives its number, title and list as the card's rows (mcp.json's "card", config/mcp/confirm.py), and refuses a task
that isn't there, which stops the call before any card."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Card(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(home / "tasks"), XDG_STATE_HOME=str(home / "state"))

    def tearDown(self):
        self.tmp.cleanup()

    def tasks(self, *argv):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env=self.env, timeout=30)

    def test_number_title_and_list(self):
        p = self.tasks("add", "--json", "--list", "Home", "--", "Fix the gate")
        self.assertEqual(p.returncode, 0, p.stderr)
        made = json.loads(p.stdout)
        p = self.tasks("card", "--json", "--", made["id"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), {"Task": f"#{made['number']} Fix the gate", "List": "Home"})

    def test_missing_task_refused(self):
        p = self.tasks("card", "--json", "--", "26cbe3aa-0000")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("No task", p.stderr)

    def test_trash_asks_with_it(self):
        tools = json.loads((HERE.parent / "mcp.json").read_text())["tools"]
        trash = next(t for t in tools if t["name"] == "tasks_trash")
        self.assertEqual(trash["card"][:2], ["tasks", "card"])


if __name__ == "__main__":
    unittest.main()
