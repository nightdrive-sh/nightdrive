#!/usr/bin/env python3
"""The order of the tasks inside a task (inside.py, #4095): one put inside goes after those already there, and a move
among them goes by those alone, whatever their dues, writing the moved task's file only."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from order_test import Cli  # noqa: E402


class Inside(Cli):
    """A plan with three steps of different dues; Home's one, two and three (with old places) outside it"""

    def setUp(self):
        super().setUp()
        self.plan = self.run_cli("add", "--list", "Home", "--", "plan")["id"]
        self.steps = [self.run_cli("add", "--parent", self.plan, "--due", due, "--", title)["id"]
                      for title, due in (("s1", "2026-12-03"), ("s2", "2026-12-01"), ("s3", "2026-12-02"))]

    def inner(self):
        return [t["title"] for t in self.run_cli("show", self.plan)["tasks"]]

    def files(self):
        return {p: p.read_text() for p in self.home.glob("tasks/*/*.ics")}

    def test_steps_in_the_order_made_whatever_their_dues(self):
        self.assertEqual(self.inner(), ["s1", "s2", "s3"])

    def test_an_old_task_moved_in_goes_last(self):
        one = self.ids[0]                                              # its place, 0, is before every step's
        self.run_cli("edit", "--parent", self.plan, one)
        self.assertEqual(self.inner(), ["s1", "s2", "s3", "one"])
        self.run_cli("edit", "--title", "one!", one)                   # an edit that doesn't move it keeps its place
        self.assertEqual(self.inner(), ["s1", "s2", "s3", "one!"])

    def test_a_new_one_goes_after_one_moved_to_the_end(self):
        self.run_cli("move", "--inside", "--to", "bottom", self.steps[0])
        self.run_cli("add", "--parent", self.plan, "--", "s4")
        self.assertEqual(self.inner(), ["s2", "s3", "s1", "s4"])

    def test_after_a_step_due_another_day(self):
        before, dues = self.files(), {t["title"]: t["due"] for t in self.run_cli("show", self.plan)["tasks"]}
        self.run_cli("move", "--after", self.steps[1], self.steps[0])
        self.assertEqual(self.inner(), ["s2", "s1", "s3"])
        self.assertEqual([p.stem for p in before if p.read_text() != before[p]], [self.steps[0]])
        self.assertEqual({t["title"]: t["due"] for t in self.run_cli("show", self.plan)["tasks"]}, dues)

    def test_inside_up_down_and_the_ends(self):
        s1, s2, s3 = self.steps
        self.run_cli("move", "--inside", "--to", "top", s3)
        self.assertEqual(self.inner(), ["s3", "s1", "s2"])
        self.run_cli("move", "--inside", "--to", "down", s3)
        self.assertEqual(self.inner(), ["s1", "s3", "s2"])

    def test_a_done_step_stays_out_of_the_move(self):
        self.run_cli("done", self.steps[0])
        self.run_cli("move", "--before", self.steps[1], self.steps[2])
        self.assertEqual(self.inner(), ["s3", "s2", "s1"])             # the done after the open ones

    def test_inside_a_task_not_inside_one_is_refused(self):
        p = self.run_cli("move", "--inside", "--to", "top", self.ids[1], ok=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("isn't inside a task", p.stderr)

    def test_next_to_a_task_outside_goes_by_the_list(self):
        # A step before a task of the list that isn't in the plan: the list's rule, among those due when it is
        p = self.run_cli("move", "--before", self.ids[0], self.steps[0], ok=False)
        self.assertIn("never changes the due", p.stderr)


if __name__ == "__main__":
    unittest.main()
