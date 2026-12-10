#!/usr/bin/env python3
"""A run that ended with open tasks inside its task (#4932): `.github/ci/check.py --test
plugins/tasks/lib/ended_inside_test.py`. Review runs left their findings as tasks inside and ended without tasks_done:
they sat in Needs you as Finished or Your turn with nothing for the user to do. Such a task waits for its tasks inside,
as an accepted effort does, and the last one's done puts it in Review; a question still shows, and a plan made with
tasks_done (the PM's) is still Plan ready. The rows are cli.py's list --json, the rules app/Status.js's under Node."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATUS = HERE.parent / "app/Status.js"
NODE = shutil.which("node")
NOW = "2026-11-30T09:30"
CLAUDE = {"NIGHTDRIVE_MCP": "1"}
ENDED = {"s1": {"running": False, "status": "done", "at": 1000}}      # its run's last turn ended: Your turn


def status(calls):
    """Each [function, args…] of Status.js, run under Node: their results in order"""
    src = STATUS.read_text(encoding="utf-8").replace(".pragma library", "")
    prog = src + "\nconst calls = " + json.dumps(calls) + ";\n" \
        + "process.stdout.write(JSON.stringify(calls.map(c => eval(c[0])(...c.slice(1)))))\n"
    p = subprocess.run([NODE, "-"], input=prog, capture_output=True, text=True, timeout=30)
    if p.returncode:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout)


@unittest.skipUnless(NODE, "needs node to run app/Status.js")
class EndedInside(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("XDG_", "NIGHTDRIVE_")) and k != "CLAUDECODE"}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(home / "tasks"), XDG_STATE_HOME=str(home / "state"),
                        XDG_CONFIG_HOME=str(home / "config"), NIGHTDRIVE_TASKS_NO_SIGNALS="1")

    def tearDown(self):
        self.tmp.cleanup()

    def ok(self, *argv, **env):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), argv[0], "--json", *argv[1:]], capture_output=True,
                           text=True, env={**self.env, **env}, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def rows(self):
        rows = self.ok("list", "--view", "all")
        return rows if isinstance(rows, list) else rows["tasks"]

    def where(self, top, runs=ENDED):
        """The top task's state and whether Needs you has it, its run's session s1 as runs says"""
        rows = self.rows()
        row = dict(next(r for r in rows if r["number"] == top["number"]), session="s1", last="Found 2 things.")
        st = status([["state", row, [], runs, status([["innerCounts", rows]])[0], NOW]])[0]
        return st["kind"], status([["needsYou", row, st, NOW], ["kindLabel", row, st]])

    def run_with_findings(self, n=2):
        top = self.ok("add", "Review the diff")
        return top, [self.ok("add", "--parent", str(top["number"]), f"Finding {i}") for i in range(n)]

    def test_ended_run_waits_for_its_tasks_inside(self):
        top, kids = self.run_with_findings()
        kind, (needs, label) = self.where(top)
        self.assertEqual((kind, needs, label), ("effort", False, "0/2"), "out of Needs you, its progress shown")
        # Its ✅ (Finished) too
        rows = self.rows()
        row = dict(next(r for r in rows if r["number"] == top["number"]), session="s1", last="✅ Valmis: #1")
        st = status([["state", row, [], ENDED, status([["innerCounts", rows]])[0], NOW]])[0]
        self.assertEqual(st["kind"], "effort")
        self.ok("done", str(kids[0]["number"]))
        self.assertEqual(self.where(top)[0], "effort")
        # The last one done puts it in Review, for the user's Done
        self.assertEqual(self.ok("done", str(kids[1]["number"]))["review"], top["number"])
        kind, (needs, label) = self.where(top)
        self.assertEqual((kind, needs, label), ("ready", True, "All 2 done"))

    def test_a_question_still_shows(self):
        top, _ = self.run_with_findings()
        for ask, kind in (({"tool": "AskUserQuestion"}, "asking"), ({"tool": "Bash"}, "permission")):
            got = self.where(top, {"s1": {"running": True, "ask": ask}})
            self.assertEqual((got[0], got[1][0]), (kind, True))
        # A turn that broke off too
        got = self.where(top, {"s1": {"running": False, "status": "error", "at": 1000}})
        self.assertEqual((got[0], got[1][0]), ("failed", True))

    def test_nothing_open_inside_is_as_ever(self):
        top, kids = self.run_with_findings(1)
        self.ok("done", str(kids[0]["number"]))
        # Its review moved it to Review already; without that, a reply unread shows as ever
        self.ok("edit", "--parent", "", str(kids[0]["number"]))
        self.assertEqual(self.where(top)[1][0], True)
        lone = self.ok("add", "Lone")
        self.assertEqual(self.where(lone)[:1] + (self.where(lone)[1][0],), ("replied", True))

    def test_a_plan_from_done_is_still_plan_ready(self):
        top, _ = self.run_with_findings()
        self.ok("done", str(top["number"]), **CLAUDE)
        kind, (needs, label) = self.where(top)
        self.assertEqual((kind, needs, label), ("plan", True, "Plan ready"))


if __name__ == "__main__":
    unittest.main()
