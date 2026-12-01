#!/usr/bin/env python3
"""A message to a done task's session (#4015): run with `.github/ci/check.py --test plugins/tasks/lib/reopen_test.py`.
It opens the task again and is the session's next turn itself, in its worktree made again (#4013's turn started in the
folder tidy had just removed, and was lost without a word). A turn whose Claude can't start ends as failed, so its
message shows red with Retry; what waited in the queue with no turn to take it goes with the next one, in place of
Continue's "go on". Claude is work_test.py's fake."""

import json
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import work_test  # noqa: E402
import worktree_test  # noqa: E402


@unittest.skipUnless(shutil.which("git"), "needs git")
class DoneWorktree(unittest.TestCase):
    # worktree_test's repo and helpers, without running its tests again here
    setUp, tearDown, tasks, fake_claude, calls, until, git, write, commit, started = (
        getattr(worktree_test.Worktree, n) for n in ("setUp", "tearDown", "tasks", "fake_claude", "calls", "until",
                                                       "git", "write", "commit", "started"))
    setUp_ = work_test.Work.setUp

    def test_a_message_opens_it_again_and_is_its_turn(self):
        out, _ = self.started()
        log = Path(self.env["NIGHTDRIVE_CLAUDE"]).with_name("calls.jsonl")
        self.write(self.wt / "a.txt", "two\n")
        self.commit(self.wt, "Second (#1)")
        self.tasks("land", "1")
        self.until(lambda: not self.tasks("runs", "--json")[out["session"]]["running"])
        self.tasks("done", "1")
        self.assertFalse(self.wt.exists())
        said = self.tasks("say", "--json", "1", "One more thing: the logo bigger")
        self.assertTrue(said["reopened"])
        self.assertFalse(self.tasks("show", "--json", "1")["done"])
        second = self.calls(log, 2)[1]
        self.assertEqual((second["argv"][-1], second["cwd"]), ("One more thing: the logo bigger", str(self.wt)))
        self.assertEqual(len(self.calls(log, 2)), 2, "a 'go on' turn too")
        self.assertTrue(self.wt.exists())


class Lost(unittest.TestCase):
    setUp_, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    fakes, ended, events = (getattr(handoff_test.Handoff, n) for n in ("fakes", "ended", "events"))

    def setUp(self):
        self.setUp_()

    def started(self):
        self.project()
        log = self.fakes()
        sid = self.tasks("start", "--json", "1")["session"]
        self.ended(sid, 1)
        return log, sid

    def queue(self, sid, *texts):
        q = Path(self.env["XDG_STATE_HOME"]) / f"nightdrive/tasks/runs/{sid}.queue"
        q.write_text("".join(json.dumps(t) + "\n" for t in texts))
        return q

    def test_a_turn_that_cant_start_shows_failed(self):
        _, sid = self.started()
        self.env["NIGHTDRIVE_CLAUDE"] = str(self.home / "no-claude")
        self.tasks("say", "--json", "1", "Is it there?")
        self.ended(sid, 2)
        end = [e for e in self.events(sid) if e.get("type") == "nightdrive_end"][-1]
        self.assertEqual(end["status"], "error")
        self.assertIn("couldn't start", end["message"])
        self.assertIn("> [failed] Is it there?", self.tasks("thread", "1"))

    def test_continue_sends_what_waited(self):
        log, sid = self.started()
        q = self.queue(sid, "First this", "then that")
        self.assertIn("[queued] then that", self.tasks("thread", "1"))
        self.tasks("start", "--json", "1")       # Continue
        self.assertEqual(self.calls(log, 2)[1]["argv"][-1], "First this\n\nthen that")
        self.ended(sid, 2)
        self.assertFalse(q.exists() and q.read_text().strip())

    def test_a_message_takes_what_waited_before_it(self):
        log, sid = self.started()
        self.queue(sid, "Waited")
        self.tasks("say", "--json", "1", "New")
        self.assertEqual(self.calls(log, 2)[1]["argv"][-1], "Waited\n\nNew")
        self.ended(sid, 2)
        self.assertEqual(len(self.calls(log, 2)), 2)


if __name__ == "__main__":
    unittest.main()
