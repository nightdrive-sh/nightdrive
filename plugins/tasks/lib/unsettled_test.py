#!/usr/bin/env python3
"""A done task with an open one deeper inside counts as open on its parent's page (#4403): `.github/ci/check.py --test
plugins/tasks/lib/unsettled_test.py`. app/Status.js's children() and innerCounts() under Node: #3185's page said 3/3
while #4364, done, had #4396 open inside it, and Done named #4396."""

import sys
import unittest
from pathlib import Path

# -I leaves the test's own folder off the path: archive_test runs Status.js under Node
sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_test import NODE, status  # noqa: E402

# top has a, b (done) and mid (done), mid has x (done) and y (open)
TASKS = [{"id": "top", "number": 1},
         {"id": "a", "parent": "top", "done": True, "order": "1"},
         {"id": "b", "parent": "top", "done": True, "order": "2"},
         {"id": "mid", "parent": "top", "done": True, "order": "3", "number": 4},
         {"id": "x", "parent": "mid", "done": True},
         {"id": "y", "parent": "mid", "done": False, "number": 6}]


@unittest.skipUnless(NODE, "needs node to run app/Status.js")
class Unsettled(unittest.TestCase):
    def test_page_counts_it_open(self):
        got = status([["children", TASKS[0], TASKS]])[0]
        self.assertEqual((got["done"], got["total"]), (2, 3))
        rows = got["tasks"]
        self.assertEqual([r["id"] for r in rows], ["mid", "a", "b"], "first among the done")
        self.assertTrue(rows[0]["unsettled"])
        self.assertEqual((rows[0]["inner"]["done"], rows[0]["inner"]["total"]), (1, 2))
        self.assertNotIn("unsettled", rows[1])

    def test_counts(self):
        counts = status([["innerCounts", TASKS]])[0]
        self.assertEqual(counts["top"], {"done": 2, "total": 3})
        self.assertEqual(counts["mid"], {"done": 1, "total": 2})

    def test_all_done_is_settled(self):
        tasks = [dict(t, done=True) if t["id"] == "y" else t for t in TASKS]
        got = status([["children", tasks[0], tasks]])[0]
        self.assertEqual((got["done"], got["total"]), (3, 3))
        self.assertFalse(any("unsettled" in r for r in got["tasks"]))

    def test_a_loop_doesnt_hang(self):
        tasks = [{"id": "p", "parent": "q", "done": True}, {"id": "q", "parent": "p", "done": False}]
        self.assertEqual(status([["innerCounts", tasks]])[0]["q"], {"done": 0, "total": 1})


if __name__ == "__main__":
    unittest.main()
