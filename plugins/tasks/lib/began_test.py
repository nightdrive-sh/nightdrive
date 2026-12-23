#!/usr/bin/env python3
"""A turn that begins opens its task again (#4235): `.github/ci/check.py --test plugins/tasks/lib/began_test.py`.
A message written while a turn runs is the next turn, which turn.py begins itself after the session's done: the task
goes from Ready back to open as that turn begins, and from the user's done too (a turn on it may commit, and a done
task has no Land), so its commits never wait unseen (#4222, #4067). The session's done at the end of the turn makes it
Ready again. An Ask turn, which only reads, leaves it be. Claude is work_test.py's fake."""

import sys
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import work_test  # noqa: E402


class Began(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))

    def done(self, by_claude):
        if by_claude:
            self.env["NIGHTDRIVE_MCP"] = "1"
        try:
            return self.tasks("done", "--json", "1")
        finally:
            self.env.pop("NIGHTDRIVE_MCP", None)

    def queued_turn_after(self, by_claude):
        """A turn runs, a message waits for it, the task is done meanwhile; returns the second turn's state"""
        self.project()
        log = self.fake_claude()
        work_test.turns_end(self.home, 0)
        self.env["NIGHTDRIVE_TASKS_QUEUE_ONLY"] = "1"   # the queue itself (#4308: what a running turn can't take)
        sid = self.tasks("start", "--json", "1")["session"]
        self.calls(log, 1)
        self.assertTrue(self.tasks("say", "--json", "1", "One more thing")["queued"])
        r = self.done(by_claude)
        self.assertEqual((r["done"], r["ready"]), (not by_claude, by_claude), "done while the first turn runs")
        work_test.turns_end(self.home, 9)
        self.assertEqual(self.calls(log, 2)[1]["argv"][-1], "One more thing")
        self.until(lambda: not self.tasks("runs", "--json")[sid]["running"])
        return self.tasks("show", "--json", "1")

    def test_ready_goes_as_the_queued_turn_begins(self):
        t = self.queued_turn_after(by_claude=True)
        self.assertEqual((t["done"], t["ready"]), (False, False))
        # The session's done at the end of its turn: Ready again
        self.assertTrue(self.done(by_claude=True)["ready"])

    def test_the_users_done_is_opened_again(self):
        t = self.queued_turn_after(by_claude=False)
        self.assertEqual((t["done"], t["ready"]), (False, False))

    def test_not_a_task_or_an_ask_turn(self):
        import turn_task
        calls = []
        with mock.patch.object(turn_task.subprocess, "run", lambda argv, **kw: calls.append(argv)):
            turn_task.began({"number": 0, "mode": "do"}, {})          # a project manager's
            turn_task.began({"number": 3, "mode": "ask"}, {})
            self.assertEqual(calls, [])
            turn_task.began({"number": 3, "mode": "plan"}, {})
        self.assertEqual(calls[0][-2:], [str(HERE / "began.py"), "3"])


if __name__ == "__main__":
    unittest.main()
