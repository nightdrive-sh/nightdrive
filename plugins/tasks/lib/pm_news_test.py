#!/usr/bin/env python3
"""What the user did, told to the PM (#4370, pm_news.py): run with `.github/ci/check.py --test
plugins/tasks/lib/pm_news_test.py`. The user's Done, Undone, Land and Accept plan of a project's tasks are kept
while the project has a PM, start no turn, and come as one line before what starts its next turn (the user's line, a
report), hidden in the thread; Claude's own done isn't kept, nor anything for a project without a PM. Claude Code is
work_test's fake, the project a git repository with a task's worktree (worktree_test's)."""

import json
import shutil
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import worktree_test  # noqa: E402
import work_test  # noqa: E402

NEWS_DIR = "nightdrive/tasks/pm-news"


@unittest.skipUnless(shutil.which("git"), "needs git")
class PmNews(worktree_test.Worktree):
    # Its tests only: the base's aren't run again here
    test_a_run_works_and_lands_from_its_worktree = test_a_conflict_stops_with_its_files = None
    test_the_checkouts_own_changes_stop_it = test_a_done_task_not_landed_keeps_its_worktree = None
    test_switched_off_runs_in_the_checkout = None
    ended, events = (getattr(handoff_test.Handoff, n) for n in ("ended", "events"))

    def kept(self):
        d = Path(self.env["XDG_STATE_HOME"]) / NEWS_DIR
        return [json.loads(l) for f in sorted(d.glob("*.jsonl")) for l in f.read_text().splitlines()] if d.exists() else []

    def pm(self, log, n, *said):
        sid = self.tasks("pm", "--json", "start", "Nightdrive", *said)["session"]
        self.calls(log, n)
        self.ended(sid, 1)
        return sid

    def claudes(self, *argv):
        """A command as Claude's tools run it"""
        self.env["NIGHTDRIVE_MCP"] = "1"
        try:
            return self.tasks(*argv)
        finally:
            del self.env["NIGHTDRIVE_MCP"]

    def test_done_and_land_in_one_line_on_the_next_turn(self):
        log = self.fake_claude()
        self.tasks("start", "--json", "1")                    # #1's run, in its worktree
        self.calls(log, 1)
        self.write(self.wt / "a.txt", "two\n")
        self.commit(self.wt, "Second (#1)")
        self.tasks("add", "--list", "Nightdrive", "--", "Docs")
        pm_sid = self.pm(log, 2, "Plan")
        # The user's Done of #2 and Land of #1: kept, and no turn of their own
        self.tasks("done", "2")
        self.assertTrue(self.tasks("land", "--json", "--ready", "1")["landed"])
        self.assertEqual(self.kept(), ["#2 done", "#1 landed in dev"])
        time.sleep(1)
        self.assertEqual(len(self.calls(log, 2)), 2)
        # The next turn begins with them, one line, and they are told once
        self.tasks("pm", "say", "Nightdrive", "Next")
        a = self.calls(log, 3)[2]["argv"]
        self.assertEqual(a[-1], "[Since your last turn: #2 done; #1 landed in dev.]\n\nNext")
        self.assertEqual(self.kept(), [])
        self.ended(pm_sid, 2)
        # The thread shows what the user wrote, not the line
        said = [l["text"] for l in self.tasks("pm", "--json", "show", "Nightdrive")["thread"] if l["role"] == "user"]
        self.assertNotIn("Since your last turn", "\n".join(said))
        # Undone too; a report's turn begins with it as well
        self.tasks("undone", "2")
        self.env["NIGHTDRIVE_TASK"] = "1"
        self.assertEqual(self.tasks("pm", "--json", "message", "Nightdrive", "Landed")["delivered"], "turn")
        self.assertTrue(self.calls(log, 4)[3]["argv"][-1].startswith(
            "[Since your last turn: #2 open again (Undone).]\n\n[From the session of task #1 "))

    def test_back_in_needs_you_and_claudes_own_not_kept(self):
        log = self.fake_claude()
        self.tasks("add", "--list", "Nightdrive", "--", "Docs")
        self.pm(log, 1)
        # Claude's done is the run's to report: not kept, nor its waits_for
        self.claudes("done", "1", "--waits-for", "2")
        self.assertEqual(self.kept(), [])
        # The user's Done of #2 lets #1 back into Needs you (#4369)
        self.tasks("done", "2")
        self.assertEqual(self.kept(), ["#2 done", "#1 back in Needs you: #2 done"])

    def test_plan_accepted(self):
        log = self.fake_claude()
        self.tasks("add", "--list", "Nightdrive", "--parent", "1", "--", "Piece")
        self.pm(log, 1)
        # Claude's done on #1 with #2 open inside is a plan: not kept, the run reports it
        self.claudes("done", "1")
        self.assertEqual(self.kept(), [])
        # The user's Accept plan is: the PM may start #2 now (#4423)
        self.tasks("accept", "1")
        self.assertEqual(self.kept(), ["#1 plan accepted"])

    def test_nothing_without_a_pm_and_a_new_session_drops_it(self):
        log = self.fake_claude()
        self.tasks("add", "--list", "Nightdrive", "--", "Docs")
        self.tasks("done", "2")
        self.assertEqual(self.kept(), [])
        self.pm(log, 1)
        self.tasks("undone", "2")
        self.assertEqual(self.kept(), ["#2 open again (Undone)"])
        self.tasks("pm", "new", "Nightdrive")       # the new session's brief says where things stand
        self.assertEqual(self.kept(), [])
        self.tasks("pm", "say", "Nightdrive", "Hello")
        self.assertEqual(self.calls(log, 2)[1]["argv"][-1], "Hello")

    def test_written_while_a_turn_runs(self):
        log = self.fake_claude()
        self.env["NIGHTDRIVE_TASKS_QUEUE_ONLY"] = "1"       # the queue waits for the turn's end
        self.tasks("add", "--list", "Nightdrive", "--", "Docs")
        work_test.turns_end(self.home, 0)
        sid = self.tasks("pm", "--json", "start", "Nightdrive", "Plan")["session"]
        self.calls(log, 1)
        self.tasks("done", "2")
        self.assertTrue(self.tasks("pm", "--json", "say", "Nightdrive", "More")["queued"])
        queue = Path(self.env["XDG_STATE_HOME"]) / f"nightdrive/tasks/runs/{sid}.queue"
        self.assertEqual([json.loads(l) for l in queue.read_text().splitlines()],
                         ["[Since your last turn: #2 done.]\n\nMore"])
        # The queued line shows as written, and ↑ changes it with the line kept before it
        pending = [l["text"] for l in self.tasks("pm", "--json", "show", "Nightdrive")["thread"] if l.get("pending")]
        self.assertEqual(pending[-1], "More")
        self.assertNotIn("Since your last turn", "\n".join(pending))
        self.assertTrue(self.tasks("pm", "--json", "say", "--replace", "More", "Nightdrive", "Most")["replaced"])
        self.assertEqual([json.loads(l) for l in queue.read_text().splitlines()],
                         ["[Since your last turn: #2 done.]\n\nMost"])
        # Taken back: the line waits for the next turn, which no lone line of it starts
        self.assertTrue(self.tasks("pm", "--json", "say", "--replace", "Most", "Nightdrive")["replaced"])
        self.assertEqual(self.kept(), ["#2 done"])
        work_test.turns_end(self.home, 9)
        self.ended(sid, 1)
        time.sleep(1)
        self.assertEqual(len(self.calls(log, 1)), 1)


if __name__ == "__main__":
    unittest.main()
