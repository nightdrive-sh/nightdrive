#!/usr/bin/env python3
"""Two of the window's list bugs (#4767): `.github/ci/check.py --test plugins/tasks/lib/marked_done_test.py`.
- Ctrl+D on a task and its open inner one, both marked (app/Status.js's doneMarked, TaskEdits.toggleDoneAll): only
  the outer one is done, with --with-inner, else cli.py refused it and nothing was done. (cli.py's --with-inner and
  its one undo for both: inner_done_test.)
- An open task inside a done one is a row of its project's page, as the sidebar counts it, not dropped."""

import sys
import unittest
from pathlib import Path

# -I leaves the test's own folder off the path: archive_test runs Status.js under Node
sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_test import NODE, status  # noqa: E402

P = {"id": "p", "number": 1, "done": False}
C = {"id": "c", "number": 2, "parent": "p", "done": False}
D = {"id": "d", "number": 3, "parent": "c", "done": False}


@unittest.skipUnless(NODE, "needs node to run app/Status.js")
class MarkedDone(unittest.TestCase):
    def plan(self, marked, tasks):
        return status([["doneMarked", marked, tasks]])[0]

    def test_inner_marked_too(self):
        r = self.plan([P, C], [P, C])
        self.assertEqual([t["id"] for t in r["tops"]], ["p"])
        self.assertEqual(r["extra"], [], "nothing to ask: the inner one is marked")
        self.assertTrue(r["withInner"], "cli.py refuses a done with open tasks inside without it")

    def test_inner_not_marked(self):
        r = self.plan([P], [P, C, D])
        self.assertEqual([t["id"] for t in r["extra"]], ["c", "d"])
        self.assertTrue(r["withInner"])

    def test_none_inside(self):
        r = self.plan([P, D], [P, D])
        self.assertEqual([t["id"] for t in r["tops"]], ["p", "d"])
        self.assertFalse(r["withInner"])


@unittest.skipUnless(NODE, "needs node to run app/Status.js")
class InsideDone(unittest.TestCase):
    def test_project_page(self):
        tasks = [{"id": "1", "number": 1, "list_id": "l", "done": True},
                 {"id": "2", "number": 2, "list_id": "l", "parent": "1", "done": False},
                 {"id": "3", "number": 3, "list_id": "l", "done": False}]
        rows = status([["shown", {"kind": "list", "id": "l"}, tasks, {}, "2026-12-09", None, "", []]])[0]
        self.assertEqual(sorted(r["number"] for r in rows), [2, 3])
        # And nest() names the done task it is in
        nested = status([["nest", rows, {"kind": "list", "id": "l"}, tasks, {}]])[0]
        two = next(r for r in nested if r["number"] == 2)
        self.assertEqual(two["inside"]["number"], 1)


if __name__ == "__main__":
    unittest.main()
