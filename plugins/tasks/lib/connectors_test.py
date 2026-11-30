#!/usr/bin/env python3
"""The claude.ai connectors in Tasks' sessions (#3960, connectors.py): run with `.github/ci/check.py --test
plugins/tasks/lib/connectors_test.py`. A task's run and a PM start without them (ENABLE_CLAUDEAI_MCP_SERVERS=false)
unless the project turns them on (`folder --connectors on`), and then the caller's own variable doesn't take them
away. Claude Code is work_test.py's fake, which writes down the variable."""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import work_test  # noqa: E402


class Connectors(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    fakes, ended, events = (getattr(handoff_test.Handoff, n) for n in ("fakes", "ended", "events"))

    def test_off_unless_the_project_turns_them_on(self):
        self.project()
        log = self.fakes()
        self.assertFalse(self.tasks("folder", "--json", "Nightdrive")["connectors"])
        out = self.tasks("start", "--json", "1")
        self.assertEqual(self.calls(log, 1)[0]["connectors"], "false")
        self.assertEqual(self.calls(log, 1)[0]["compact"], "unset")     # a task's run: Claude Code's own window
        self.ended(out["session"], 1)
        pm = self.tasks("pm", "--json", "start", "Nightdrive", "Hi")
        self.assertEqual(self.calls(log, 2)[1]["connectors"], "false")
        self.assertEqual(self.calls(log, 2)[1]["compact"], "200k")      # a PM's is compacted near 200k (#3965)
        self.ended(pm["session"], 1)

        # On: taken away from the caller's environment too, so Claude Code's default (with them) holds
        self.env["ENABLE_CLAUDEAI_MCP_SERVERS"] = "false"
        self.assertTrue(self.tasks("folder", "--json", "--connectors", "on", "Nightdrive")["connectors"])
        self.assertIn("claude.ai connectors", self.tasks("folder", "Nightdrive"))
        self.tasks("add", "--list", "Nightdrive", "--", "Second")
        self.tasks("start", "--json", "2")
        self.assertEqual(self.calls(log, 3)[2]["connectors"], "unset")

        self.assertFalse(self.tasks("folder", "--json", "--connectors", "off", "Nightdrive")["connectors"])


if __name__ == "__main__":
    unittest.main()
