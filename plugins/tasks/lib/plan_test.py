#!/usr/bin/env python3
"""A plan ready, then an effort (#4121, plan.py): `.github/ci/check.py --test plugins/tasks/lib/plan_test.py`. Claude's
done on a task with open tasks inside makes it Plan ready; Accept plan leaves it open as an effort, out of Needs you,
until the last task inside puts it in Review; Done and undone clear the plan, its next turn doesn't (#6233)."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLAUDE = {"NIGHTDRIVE_MCP": "1"}


class Plan(unittest.TestCase):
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
                              env={**self.env, **env}, timeout=30, stdin=subprocess.DEVNULL)

    def ok(self, *argv, **env):
        p = self.run_cli(argv[0], "--json", *argv[1:], **env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def show(self, t):
        return self.ok("show", str(t["number"]))

    def effort(self, inside=2):
        top = self.ok("add", "The effort")
        kids = [self.ok("add", "--parent", str(top["number"]), f"Piece {i}") for i in range(inside)]
        return top, kids

    def test_claudes_done_with_tasks_inside_is_plan_ready(self):
        top, kids = self.effort()
        r = self.ok("done", str(top["number"]), **CLAUDE)
        self.assertEqual((r["done"], r["ready"], r["plan_ready"], r["accepted"]), (False, False, True, False))
        self.assertTrue(r["plan_at"])
        self.assertIn("[p]", self.run_cli("list").stdout)
        got = self.show(top)
        self.assertEqual((got["plan_ready"], got["accepted"]), (True, False))
        # Without tasks inside it is Ready as ever
        lone = self.ok("add", "Lone")
        self.assertEqual(self.ok("done", str(lone["number"]), **CLAUDE)["plan_ready"], False)

    def test_accept_leaves_it_an_effort(self):
        top, kids = self.effort()
        self.ok("done", str(top["number"]), **CLAUDE)
        r = self.ok("accept", str(top["number"]))
        self.assertEqual((r["done"], r["ready"], r["plan_ready"], r["accepted"]), (False, False, False, True))
        # Its undo puts the plan back
        self.ok("restore", r["undo"])
        self.assertEqual((self.show(top)["plan_ready"], self.show(top)["accepted"]), (True, False))
        self.ok("accept", str(top["number"]))
        # Claude's done again doesn't ask for it again
        self.assertFalse(self.ok("done", str(top["number"]), **CLAUDE)["plan_ready"])
        # The last task inside puts it in Review
        self.ok("done", str(kids[0]["number"]))
        self.assertEqual(self.ok("done", str(kids[1]["number"]))["review"], top["number"])
        got = self.show(top)
        self.assertEqual((got["ready"], got["plan_ready"], got["accepted"]), (True, False, True))

    def test_the_last_piece_ends_the_plan(self):
        top, kids = self.effort(1)
        self.ok("done", str(top["number"]), **CLAUDE)
        # Done by its run's piece, so the plan is still waiting when the last piece is done
        self.ok("done", str(kids[0]["number"]))
        self.assertEqual((self.show(top)["ready"], self.show(top)["plan_ready"]), (True, False),
                         "the last piece ends the plan's wait: Review")

    def turn(self, t):
        """A turn of its session begins (turn.py's began.py)"""
        subprocess.run([sys.executable, str(HERE / "began.py"), str(t["number"])], env=self.env, timeout=30, check=True)

    def test_a_question_about_the_plan_keeps_it(self):
        # #6162: the plan ready, a question and its answer with no done after, and Accept plan was gone
        top, kids = self.effort()
        self.ok("done", str(top["number"]), **CLAUDE)
        self.turn(top)
        self.assertEqual(self.state(top), (False, False, True, False))
        # The session asks something back: that first, and the plan again once it is answered
        self.ok("edit", "--waiting", "Which one?", str(top["number"]))
        self.assertEqual((self.show(top)["plan_ready"], self.show(top)["plan_at"]), (False, ""))
        self.ok("edit", "--waiting", "", str(top["number"]))
        self.assertTrue(self.show(top)["plan_ready"])
        self.assertTrue(self.ok("accept", str(top["number"]))["accepted"])

    def test_an_accepted_plan_stays_accepted(self):
        top, kids = self.effort()
        self.ok("done", str(top["number"]), **CLAUDE)
        self.ok("accept", str(top["number"]))
        self.turn(top)
        self.assertEqual(self.state(top), (False, False, False, True))
        self.ok("done", str(top["number"]), **CLAUDE)
        self.assertEqual(self.state(top), (False, False, False, True))

    def test_accept_needs_a_plan(self):
        top, kids = self.effort()
        p = self.run_cli("accept", str(top["number"]))
        self.assertEqual(p.returncode, 1)
        self.assertIn("no plan", p.stderr)

    def test_undone_and_done_clear_the_plan(self):
        top, kids = self.effort()
        self.ok("done", str(top["number"]), **CLAUDE)
        self.assertFalse(self.ok("undone", str(top["number"]))["plan_ready"])
        self.ok("done", str(top["number"]), **CLAUDE)
        r = self.ok("done", "--with-inner", str(top["number"]))
        self.assertEqual((r["done"], r["plan_ready"]), (True, False))

    def state(self, t):
        got = self.show(t)
        return got["done"], got["ready"], got["plan_ready"], got["accepted"]

    def test_moving_the_last_one_out_ends_the_plan(self):
        # #4756's sequence (#4872): done with one inside, that one moved out, done again; then the user's Done
        top, kids = self.effort(1)
        self.ok("done", str(top["number"]), **CLAUDE)
        self.ok("edit", "--parent", "", str(kids[0]["number"]))
        self.assertEqual(self.state(top), (False, False, False, False), "nothing inside: no plan left")
        r = self.ok("done", str(top["number"]), **CLAUDE)
        self.assertEqual((r["ready"], r["plan_ready"], r["accepted"], r["open_inside"]), (True, False, False, 0))
        self.assertEqual(self.ok("done", str(top["number"]))["done"], True, "the user's Done marks it done")

    def test_an_accepted_plan_emptied_is_no_effort(self):
        # Its last one trashed or moved out: neither plan nor effort, which #4756 was left (accepted:true)
        top, kids = self.effort(1)
        self.ok("done", str(top["number"]), **CLAUDE)
        self.ok("accept", str(top["number"]))
        self.ok("trash", str(kids[0]["number"]))
        self.assertEqual(self.state(top), (False, False, False, False))
        top, kids = self.effort(1)
        self.ok("done", str(top["number"]), **CLAUDE)
        self.ok("accept", str(top["number"]))
        self.ok("edit", "--parent", "", str(kids[0]["number"]))
        self.assertEqual(self.state(top), (False, False, False, False))

    def test_moving_the_last_open_one_out_of_an_effort_is_review(self):
        top, kids = self.effort(2)
        self.ok("done", str(top["number"]), **CLAUDE)
        self.ok("accept", str(top["number"]))
        self.ok("done", str(kids[0]["number"]))
        r = self.ok("edit", "--parent", "", str(kids[1]["number"]))
        self.assertEqual(self.state(top), (False, True, False, True), "its done ones left: Review, as an effort")
        # Its undo puts it back as it was
        self.ok("restore", r["undo"])
        self.assertEqual(self.state(top), (False, False, False, True))

    def test_a_plan_with_open_ones_left_stays(self):
        top, kids = self.effort(2)
        self.ok("done", str(top["number"]), **CLAUDE)
        self.ok("edit", "--parent", "", str(kids[0]["number"]))
        self.assertEqual(self.state(top), (False, False, True, False))


if __name__ == "__main__":
    unittest.main()
