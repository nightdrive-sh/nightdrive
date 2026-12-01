#!/usr/bin/env python3
"""Create plan's mode ends with the plan (#3973, plan_mode.py): run with `.github/ci/check.py --test
plugins/tasks/lib/plan_mode_test.py`. A plan's turns run in plan mode until the user allows ExitPlanMode on the
task's page; then the running turn switches to the do mode (setMode in permit.py's answer) and the session's later
turns run in it. The plan written to the session's own note isn't asked in plan mode either. Claude Code is
work_test.py's fake, and permit.py is run as Claude Code runs it."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import plan_mode  # noqa: E402
import work_test  # noqa: E402


def mode(argv):
    return argv[argv.index("--permission-mode") + 1]


class OwnNote(unittest.TestCase):
    def test_only_the_note_of_its_own_task(self):
        yes = ("tasks edit 5 --note-file /tmp/plan.md", 'tasks edit "#5" --note "a; b && c"',
               "tasks edit 5 --note-append=x", 'tasks edit 5 --note "line\nline"')
        no = ("tasks edit 6 --note x", "tasks edit 5 --title x", "tasks edit 5 --note", "tasks edit 5",
              "tasks edit 5 --note x; rm -rf ~", "tasks edit 5 --note x && ls", 'tasks edit 5 --note "$(rm x)"',
              "tasks edit 5 --note `id`", "tasks edit 5 --note x > f", "tasks edit 5 --note-file\nreboot",
              "tasks done 5", "tasks edit 5 6 --note x")
        for c in yes:
            self.assertTrue(plan_mode.own_note("Bash", {"command": c}, 5), c)
        for c in no:
            self.assertFalse(plan_mode.own_note("Bash", {"command": c}, 5), c)
        edit = plan_mode.EDIT_TOOL
        self.assertTrue(plan_mode.own_note(edit, {"id": "#5", "note": "The plan"}, 5))
        self.assertTrue(plan_mode.own_note(edit, {"id": "5", "note_append": "More"}, 5))
        self.assertFalse(plan_mode.own_note(edit, {"id": "5", "note": "x", "title": "y"}, 5))
        self.assertFalse(plan_mode.own_note(edit, {"id": "6", "note": "x"}, 5))
        self.assertFalse(plan_mode.own_note(edit, {"id": "5", "note": "x"}, 0))     # a project manager's
        self.assertFalse(plan_mode.own_note("Write", {"file_path": "/tmp/x"}, 5))


class Approved(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    fakes, ended, events = (getattr(handoff_test.Handoff, n) for n in ("fakes", "ended", "events"))

    def test_plan_then_do(self):
        self.project()
        log = self.fakes()
        self.env["FAKE_SLEEP"] = "3"                     # a turn running, as a question only lives in one
        sid = self.tasks("start", "--json", "--plan", "1")["session"]
        self.assertEqual(mode(self.calls(log, 1)[0]["argv"]), "plan")
        runs = Path(self.env["XDG_STATE_HOME"]) / "nightdrive/tasks/runs"
        mcp = subprocess.Popen([sys.executable, str(HERE / "permit.py"), sid], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, text=True, env={**self.env, "NIGHTDRIVE_RUNS": str(runs)})

        def call(mid, tool, given):
            mcp.stdin.write(json.dumps({"jsonrpc": "2.0", "id": mid, "method": "tools/call", "params": {
                "name": "ask", "arguments": {"tool_name": tool, "input": given}}}) + "\n")
            mcp.stdin.flush()

        def verdict():
            return json.loads(json.loads(mcp.stdout.readline())["result"]["content"][0]["text"])

        mcp.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n")
        mcp.stdin.flush()
        mcp.stdout.readline()
        # The plan to its own note: through without a card
        call(2, "Bash", {"command": "tasks edit 1 --note-file /tmp/plan.md"})
        self.assertEqual(verdict()["behavior"], "allow")
        self.assertIsNone(self.tasks("runs", "--json")[sid]["ask"])
        # The plan approved on the page: the turn leaves plan mode, the spec says do
        call(3, "ExitPlanMode", {"plan": "Do it"})
        self.assertEqual(self.until(lambda: self.tasks("runs", "--json")[sid]["ask"])["tool"], "ExitPlanMode")
        self.tasks("permit", "1", "allow")
        v = verdict()
        self.assertEqual((v["behavior"], v["updatedPermissions"]),
                         ("allow", [{"type": "setMode", "mode": "auto", "destination": "session"}]))
        self.assertEqual(json.loads((runs / f"{sid}.json").read_text())["mode"], "do")
        mcp.stdin.close()
        mcp.wait(timeout=10)
        # Written while the turn ran: the next turn, in the do mode; and one after the turn ended too
        self.assertTrue(self.tasks("say", "--json", "1", "Go on")["queued"])
        self.assertEqual(mode(self.calls(log, 2)[1]["argv"]), "auto")
        self.ended(sid, 2)
        self.tasks("say", "--json", "1", "And the rest")
        self.assertEqual(mode(self.calls(log, 3)[2]["argv"]), "auto")
        self.tasks("stop", "1")


if __name__ == "__main__":
    unittest.main()
