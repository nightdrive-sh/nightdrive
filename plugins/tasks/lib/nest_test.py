#!/usr/bin/env python3
"""Inner tasks under their own in the list views (#4120, #4175): `.github/ci/check.py --test plugins/tasks/lib/nest_test.py`.
app/Nest.js's nest() folds a task whose parent is in the view under it, shows a task's open inner tasks (the view's
or not, done ones only counted) while it is open, gives them the parent's heading, names the parent of one whose
parent isn't there, and leaves Needs you, Running and Done alone."""

import sys
import unittest
from pathlib import Path

# -I leaves the test's own folder off the path: windowjs runs Status.js under Node
sys.path.insert(0, str(Path(__file__).resolve().parent))
from windowjs import NODE, status  # noqa: E402

# p has a and b inside; b has c inside; o is inside x, which isn't in the view
ROWS = [{"id": "p", "section": "Overdue"},
        {"id": "o", "parent": "x", "section": "Overdue"},
        {"id": "a", "parent": "p", "section": "Today"},
        {"id": "b", "parent": "p", "section": "Later"},
        {"id": "c", "parent": "b", "section": "Later"}]
TASKS = ROWS + [{"id": "x", "number": 4061, "title": "Companion"}]


def nest(view, opened):
    return status([["Nest.nest", ROWS, {"kind": view}, TASKS, opened]])[0]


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

    def test_project_counts(self):
        # Every project's count in the sidebar is the rows its page's heading counts, inner tasks open under theirs or not
        # (#5850): not inner tasks at any depth nor done ones, but one inside a done task
        tasks = [{"id": "p", "list_id": "A", "due": "2026-12-01"}, {"id": "a", "list_id": "A", "parent": "p"},
                 {"id": "b", "list_id": "A", "parent": "a", "due": "2026-12-01"}, {"id": "q", "list_id": "A", "ready": True},
                 {"id": "d", "list_id": "A", "done": True}, {"id": "e", "list_id": "A", "parent": "d"},
                 {"id": "s", "list_id": "B", "repeat": "weekly"}, {"id": "t", "list_id": "B", "due": "2027-02-01"},
                 {"id": "g", "list_id": "C", "done": True}]
        tasks = [dict({"title": t["id"], "done": False, "due": "", "parent": ""}, **t) for t in tasks]
        # open as cli.py's lists_json counts it, the inner ones too
        lists = [{"id": i, "name": i, "open": sum(t["list_id"] == i and not t["done"] for t in tasks)} for i in "ABC"]
        day, now = "2026-12-01", "2026-12-01T09:30"
        side = {r["id"]: r["count"] for r in status([["sources", tasks, lists, {}, day, now, None]])[0]
                if r["kind"] == "list"}
        for opened in ({}, {"p": True, "a": True}):
            page = {}
            for i in "ABC":
                view = {"kind": "list", "id": i}
                rows = status([["shown", view, tasks, {}, day, now, lists]])[0]
                rows = status([["Nest.nest", rows, view, tasks, opened]])[0]
                page[i] = sum(not r["depth"] for r in rows)
            self.assertEqual(side, page)
        self.assertEqual(side, {"A": 3, "B": 2, "C": 0})

    def test_not_in_view(self):
        # A project's view (#4175): its top rows only, and the open inner tasks of p from every task, done ones counted
        # out; d is p's but not in the view
        tasks = TASKS + [{"id": "d", "parent": "p", "order": 0}, {"id": "e", "parent": "p", "done": True}]
        rows = status([["Nest.nest", [ROWS[0]], {"kind": "list"}, tasks, {}]])[0]
        self.assertEqual([(r["id"], r["nested"]) for r in rows], [("p", 3)])
        rows = status([["Nest.nest", [ROWS[0]], {"kind": "list"}, tasks, {"p": True}]])[0]
        self.assertEqual([(r["id"], r["depth"]) for r in rows], [("p", 0), ("d", 1), ("a", 1), ("b", 1)])
        # One without a heading of its own says its whole due under p's
        self.assertEqual(rows[1]["section"], "Overdue")
        self.assertEqual(rows[1]["ownSection"], "")

    def test_grandparent(self):
        # c's parent b isn't in the view but p, b's parent, is: c goes under p's b, not in a row of its own
        rows = status([["Nest.nest", [ROWS[0], ROWS[4]], {"kind": "search"}, TASKS, {"p": True, "b": True}]])[0]
        self.assertEqual([(r["id"], r["depth"]) for r in rows], [("p", 0), ("a", 1), ("b", 1), ("c", 2)])

    def test_other_views(self):
        self.assertEqual(nest("needs", {"p": True}), ROWS)
        self.assertEqual(nest("done", {}), ROWS)


if __name__ == "__main__":
    unittest.main()
