#!/usr/bin/env python3
"""Inner tasks under their own in Today and Upcoming (#4120): `.github/ci/check.py --test plugins/tasks/lib/nest_test.py`.
app/Status.js's nest() folds a task whose parent is in the view under it, shows it only while the parent is open,
gives it the parent's heading, names the parent of one whose parent isn't there, and leaves a project's view alone."""

import sys
import unittest
from pathlib import Path

# -I leaves the test's own folder off the path: archive_test runs Status.js under Node
sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_test import NODE, status  # noqa: E402

# p has a and b inside; b has c inside; o is inside x, which isn't in the view
ROWS = [{"id": "p", "section": "Overdue"},
        {"id": "o", "parent": "x", "section": "Overdue"},
        {"id": "a", "parent": "p", "section": "Today"},
        {"id": "b", "parent": "p", "section": "Later"},
        {"id": "c", "parent": "b", "section": "Later"}]
TASKS = ROWS + [{"id": "x", "number": 4061, "title": "Companion"}]


def nest(view, opened):
    return status([["nest", ROWS, {"kind": view}, TASKS, opened]])[0]


@unittest.skipUnless(NODE, "needs node to run app/Status.js")
class Nest(unittest.TestCase):
    def test_closed(self):
        rows = nest("upcoming", {})
        self.assertEqual([r["id"] for r in rows], ["p", "o"])
        self.assertEqual(rows[0]["nested"], 2)
        self.assertEqual(rows[1]["inside"], {"number": 4061, "title": "Companion"})
        self.assertNotIn("inside", rows[0])

    def test_open(self):
        rows = nest("today", {"p": True})
        self.assertEqual([(r["id"], r["depth"]) for r in rows], [("p", 0), ("a", 1), ("b", 1), ("o", 0)])
        # Under the parent's heading, so the list's sections stay whole
        self.assertEqual({r["section"] for r in rows[:3]}, {"Overdue"})
        self.assertNotIn("inside", rows[1])
        # Its own day kept, for its due under another day's heading
        self.assertEqual(rows[1]["ownSection"], "Today")
        due = {"due_label": "Thu 3.12.", "due": "2026-12-03"}
        self.assertEqual(status([["dueText", dict(rows[1], **due), "upcoming"],
                                 ["dueText", dict(ROWS[2], **due), "upcoming"]]), ["Thu 3.12.", ""])
        rows = nest("today", {"p": True, "b": True})
        self.assertEqual([(r["id"], r["depth"]) for r in rows], [("p", 0), ("a", 1), ("b", 1), ("c", 2), ("o", 0)])

    def test_sidebar_count(self):
        # The sidebar's Today counts the rows of their own, as the heading: p and o, not their inner a, b, c
        tasks = [dict(r, list_id="l", done=False, due="2026-12-01") for r in ROWS]
        rows = status([["sources", tasks, [], {}, "2026-12-01", "2026-12-01T09:30", None]])[0]
        self.assertEqual({r["kind"]: r["count"] for r in rows if r["kind"] in ("today", "upcoming")},
                         {"today": 2, "upcoming": 2})

    def test_other_views(self):
        self.assertEqual(nest("list", {"p": True}), ROWS)
        self.assertEqual(nest("search", {}), ROWS)


if __name__ == "__main__":
    unittest.main()
