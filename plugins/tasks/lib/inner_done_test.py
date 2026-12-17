#!/usr/bin/env python3
"""A task with tasks inside it waits for them (#4084, inner_done.py): `.github/ci/check.py --test
plugins/tasks/lib/inner_done_test.py`. Claude's done on it with open tasks inside leaves it open and out of Review; the last
one's done puts it in Review; the user's Done asks first (--with-inner) and closes those inside too; a task done by
the run of a task it is inside, with no session of its own, is done at once."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLAUDE = {"NIGHTDRIVE_MCP": "1"}


class Inner(unittest.TestCase):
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
        """A task with tasks inside it, as a plan split into pieces"""
        top = self.ok("add", "--waiting", "the plan", "The effort")
        kids = [self.ok("add", "--parent", str(top["number"]), f"Piece {i}") for i in range(inside)]
        return top, kids

    def test_claudes_done_waits_for_the_tasks_inside(self):
        top, kids = self.effort()
        r = self.ok("done", str(top["number"]), **CLAUDE)
        self.assertEqual((r["done"], r["ready"], r["waiting"], r["open_inside"]), (False, False, "", 2))
        self.assertEqual(r["outcome"], "plan ready for the user's Accept plan; then it waits for its 2 open tasks inside")
        self.assertIn("Review", self.run_cli("done", str(top["number"]), **CLAUDE).stdout, "the shell's text says why")
        # A done task inside isn't counted
        self.ok("done", str(kids[0]["number"]))
        self.assertEqual(self.ok("done", str(top["number"]), **CLAUDE)["open_inside"], 1)
        self.assertFalse(self.show(top)["ready"])

    def test_the_last_ones_done_puts_it_in_review(self):
        top, kids = self.effort()
        self.ok("done", str(top["number"]), **CLAUDE)
        first = self.ok("done", str(kids[0]["number"]))
        self.assertEqual(first["review"], 0)
        self.assertFalse(self.show(top)["ready"])
        # Claude's ready on the other isn't done: the task still waits
        self.ok("done", str(kids[1]["number"]), **CLAUDE)
        self.assertFalse(self.show(top)["ready"])
        last = self.ok("done", str(kids[1]["number"]))
        self.assertEqual(last["review"], top["number"])
        got = self.show(top)
        self.assertEqual((got["done"], got["ready"]), (False, True))
        self.assertTrue(got["ready_at"])
        # Its undo takes both back
        self.ok("restore", last["undo"])
        self.assertFalse(self.show(top)["ready"])
        self.assertFalse(self.show(kids[1])["done"])

    def test_the_last_one_reviews_even_without_claudes_done(self):
        top, kids = self.effort(1)
        self.ok("done", str(kids[0]["number"]))
        self.assertTrue(self.show(top)["ready"])

    def test_the_users_done_asks_first(self):
        top, kids = self.effort()
        p = self.run_cli("done", str(top["number"]))
        self.assertEqual(p.returncode, 1)
        self.assertIn("--with-inner", p.stderr)
        self.assertIn("2 open tasks inside", p.stderr)
        self.assertFalse(self.show(top)["done"], "nothing done without the answer")
        # It waits for its plan too (effort()'s waiting), which Done asks about as well (#4303): --anyway
        r = self.ok("done", "--with-inner", "--anyway", str(top["number"]))
        self.assertEqual((r["done"], r["closed_inside"], r["outcome"]), (True, 2, "done, with its 2 open tasks inside"))
        self.assertTrue(all(self.show(k)["done"] for k in kids))
        # One undo puts them all back
        self.ok("restore", r["undo"])
        self.assertFalse(any(self.show(k)["done"] for k in [top] + kids))

    def test_done_inside_ones_ask_nothing(self):
        top, kids = self.effort(1)
        self.ok("done", str(kids[0]["number"]))
        self.assertTrue(self.ok("done", str(top["number"]))["done"])

    def test_deeper_tasks_count_too(self):
        top, kids = self.effort(1)
        deep = self.ok("add", "--parent", str(kids[0]["number"]), "Deeper")
        self.ok("done", str(kids[0]["number"]), **CLAUDE)
        self.assertEqual(self.ok("done", str(top["number"]), **CLAUDE)["open_inside"], 2)
        r = self.ok("done", "--with-inner", str(top["number"]))
        self.assertEqual(r["closed_inside"], 2)
        self.assertTrue(self.show(deep)["done"])

    def test_its_runs_done_closes_a_piece_at_once(self):
        top, kids = self.effort()
        run = dict(CLAUDE, NIGHTDRIVE_TASK=str(top["number"]))
        r = self.ok("done", str(kids[0]["number"]), **run)
        self.assertEqual((r["done"], r["ready"]), (True, False))
        self.assertEqual(r["outcome"], f"done, as a piece of #{top['number']}'s run")
        # The last piece puts the run's task in Review; its own done then is Review too
        self.assertEqual(self.ok("done", str(kids[1]["number"]), **run)["review"], top["number"])
        self.assertTrue(self.ok("done", str(top["number"]), **run)["ready"])

    def test_an_ancestors_run_counts(self):
        top, kids = self.effort(1)
        deep = self.ok("add", "--parent", str(kids[0]["number"]), "Deeper")
        r = self.ok("done", str(deep["number"]), **CLAUDE, NIGHTDRIVE_TASK=str(top["number"]))
        self.assertTrue(r["done"])
        self.assertTrue(self.show(kids[0])["ready"], "its last piece done: in Review")

    def test_a_piece_with_a_run_of_its_own_is_ready(self):
        top, kids = self.effort()
        path = next((self.home / "tasks").rglob(kids[0]["id"] + ".ics"))
        path.write_text(path.read_text().replace("END:VTODO", "X-NIGHTDRIVE-SESSION:abc\r\nEND:VTODO"))
        run = dict(CLAUDE, NIGHTDRIVE_TASK=str(top["number"]))
        r = self.ok("done", str(kids[0]["number"]), **run)
        self.assertEqual((r["done"], r["ready"]), (False, True))
        # Another task's run, or none, is Ready as ever
        other = self.ok("add", "Elsewhere")
        r = self.ok("done", str(kids[1]["number"]), **CLAUDE, NIGHTDRIVE_TASK=str(other["number"]))
        self.assertEqual((r["done"], r["ready"]), (False, True))

    def test_a_new_task_inside_takes_it_out_of_review(self):
        top, kids = self.effort(1)
        self.ok("done", str(kids[0]["number"]))
        self.assertTrue(self.show(top)["ready"])
        new = self.ok("add", "--parent", str(top["number"]), "One more")
        self.assertFalse(self.show(top)["ready"])
        self.ok("restore", new["undo"])
        self.assertTrue(self.show(top)["ready"], "its undo puts it back in Review")
        # Moved in, the same
        loose = self.ok("add", "Loose")
        self.ok("edit", "--parent", str(top["number"]), str(loose["number"]))
        self.assertFalse(self.show(top)["ready"])


    def test_a_repeating_ones_next_time_keeps_it_out_of_review(self):
        # #4694: the next time opens inside it at the same moment, so it still has work left
        top, _ = self.effort(0)
        kid = self.ok("add", "--parent", str(top["number"]), "--due", "2026-12-07", "--repeat", "weekly:mon", "Report")
        r = self.ok("done", str(kid["number"]))
        self.assertEqual(r["review"], 0)
        self.assertFalse(self.show(top)["ready"])
        self.assertEqual(self.ok("show", str(r["next"]))["parent"], top["id"])

    def accepted(self):
        """An accepted plan with one done and one open task inside"""
        top, kids = self.effort()
        self.ok("done", str(top["number"]), **CLAUDE)
        self.ok("accept", str(top["number"]))
        self.ok("done", str(kids[0]["number"]))
        return top, kids

    def test_an_accepted_plans_last_open_one_trashed_is_review(self):
        # #4694: everything left inside done, so it waits for the user's Done in Needs you
        top, kids = self.accepted()
        r = self.ok("trash", str(kids[1]["number"]))
        self.assertTrue(self.show(top)["ready"])
        self.ok("restore", r["undo"])
        self.assertFalse(self.show(top)["ready"], "one undo puts it all back")
        self.assertFalse(self.show(kids[1])["done"])

    def test_an_accepted_plans_last_open_one_moved_to_another_is_review(self):
        top, kids = self.accepted()
        other, _ = self.effort(0)
        r = self.ok("edit", "--parent", str(other["number"]), str(kids[1]["number"]))
        self.assertTrue(self.show(top)["ready"])
        self.assertEqual(self.show(kids[1])["parent"], other["id"])
        self.ok("restore", r["undo"])
        self.assertFalse(self.show(top)["ready"])
        self.assertEqual(self.show(kids[1])["parent"], top["id"])


if __name__ == "__main__":
    unittest.main()
