#!/usr/bin/env python3
"""The search's rows (#6185): `.github/ci/check.py --test plugins/tasks/lib/search_test.py`.
app/Search.js's found() and app/Nest.js's nest() as the window runs them: a task looked up by its number is the first row, also when
the task it is in mentions the number, is found too and is closed; no other task found is hidden under a closed one."""

import sys
import unittest
from pathlib import Path

# -I leaves the test's own folder off the path: windowjs runs Status.js under Node
sys.path.insert(0, str(Path(__file__).resolve().parent))
from windowjs import NODE, status  # noqa: E402


def task(number, title, lst="Nightdrive", **more):
    return dict({"id": f"t{number}", "number": number, "title": title, "note": "", "list": lst, "due": "", "done": False,
                 "parent": ""}, **more)


# The case as it was: 6157's note mentions 6159, which is inside it; so do a task of an earlier project and a done one
TASKS = [task(6157, "Kernel", note="Parts: #6158, #6159"),
         task(6158, "Sound", parent="t6157"),
         task(6159, "Trackpad gestures", parent="t6157"),
         task(6160, "Pinch", parent="t6159", note="gestures too"),
         task(70, "Notes on #6159", "Deck"),
         task(71, "Old one", done=True, completed="2026-12-01", note="see #6159")]


def search(query, opened=None, tasks=TASKS):
    view = {"kind": "search", "query": query}
    rows = status([["shown", view, tasks, {}, "2026-12-28", "2026-12-28T12:00", []]])[0]
    return status([["Nest.nest", rows, view, tasks, opened or {}]])[0]


def places(rows):
    return [(r["number"], r["depth"]) for r in rows]


@unittest.skipUnless(NODE, "needs node to run app/Status.js")
class Search(unittest.TestCase):
    def test_number_first(self):
        for query in ("6159", "#6159"):
            rows = search(query)
            self.assertEqual(places(rows), [(6159, 0), (6157, 0), (70, 0), (71, 0)])
            self.assertEqual(rows[0]["inside"], {"number": 6157, "title": "Kernel"})
            # One heading for each project
            self.assertEqual([r["section"] for r in rows], ["Nightdrive", "Nightdrive", "Deck", "Done"])

    def test_number_first_with_its_task_open(self):
        # Once, at the top, not again under its open task
        self.assertEqual(places(search("6159", {"t6157": True})), [(6159, 0), (6157, 0), (6158, 1), (70, 0), (71, 0)])

    def test_done_number_first(self):
        rows = search("71", tasks=TASKS + [task(72, "After #71")])
        self.assertEqual(places(rows), [(71, 0), (72, 0)])

    def test_words_inside_a_closed_task(self):
        tasks = [dict(t, note="gestures") if t["number"] == 6157 else t for t in TASKS]
        self.assertEqual(places(search("gestures", tasks=tasks)), [(6157, 0), (6159, 0), (6160, 0)])
        # Open, each goes under its own; 6160 stays in sight while 6159 is closed
        self.assertEqual(places(search("gestures", {"t6157": True}, tasks)), [(6157, 0), (6158, 1), (6159, 1), (6160, 0)])
        self.assertEqual(places(search("gestures", {"t6157": True, "t6159": True}, tasks)),
                         [(6157, 0), (6158, 1), (6159, 1), (6160, 2)])

    def test_a_closed_one_between(self):
        # 6159 isn't found itself: closed, it doesn't hide 6160 from under the open 6157
        tasks = [dict(t, note="pinch") if t["number"] == 6157 else t for t in TASKS]
        self.assertEqual(places(search("pinch", {"t6157": True}, tasks)), [(6157, 0), (6158, 1), (6159, 1), (6160, 0)])


if __name__ == "__main__":
    unittest.main()
