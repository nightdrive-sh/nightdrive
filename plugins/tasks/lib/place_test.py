#!/usr/bin/env python3
"""The order of the projects not pinned, under the sidebar's More (#4817):
`.github/ci/check.py --test plugins/tasks/lib/place_test.py`. The place is a file in the list's folder, as a pin's
(pin_test.py); those never moved stay by name after those that were; a pin, an archive and an undo take it along. The
window's order and drop are app/Status.js's, under Node (the drag itself: placedrag_test.py)."""

import shutil
import sys
import unittest
from pathlib import Path

# -I leaves the test's own folder off the path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive_test  # noqa: E402
import pin_test  # noqa: E402


class Place(unittest.TestCase):
    setUp, tearDown = pin_test.Pin.setUp, pin_test.Pin.tearDown
    run_cli, ok = pin_test.Pin.run_cli, pin_test.Pin.ok

    def rest(self, *argv):
        return " ".join(self.ok("list-pin", "--off", *argv)["rest"])

    def files(self):
        return {p.parent.name: p.read_text().strip() for p in self.data.glob("*/place")}

    def test_moves_among_the_rest(self):
        self.assertEqual(self.rest("--to", "up", "Gamma"), "alpha gamma beta")
        self.assertEqual({l["name"]: (l["pinned"], l["place"]) for l in self.ok("lists")},
                         {"Alpha": (0, 1), "Gamma": (0, 2), "Beta": (0, 0)})
        self.assertEqual(self.rest("--to", "top", "Beta"), "beta alpha gamma")
        self.assertEqual(self.rest("--to", "down", "Beta"), "alpha beta gamma")
        self.assertEqual(self.rest("--before", "Alpha", "Gamma"), "gamma alpha beta")
        self.assertEqual(self.rest("--after", "Beta", "Gamma"), "alpha beta gamma")
        self.assertEqual(self.rest("--to", "bottom", "Alpha"), "beta gamma alpha")

    def test_those_not_moved_stay_by_name_after(self):
        self.rest("--to", "top", "Gamma")
        self.assertEqual(self.files(), {"gamma": "1"})
        self.ok("list-new", "Aaa")
        self.assertEqual([self.rest("Gamma"), self.files()], ["gamma aaa alpha beta", {"gamma": "1"}])

    def test_where_it_was_writes_nothing(self):
        r = self.ok("list-pin", "--off", "--to", "down", "Gamma")
        self.assertEqual((r["undo"], self.files()), ("", {}))
        self.rest("--to", "up", "Gamma")
        self.assertEqual(self.ok("list-pin", "--off", "--before", "Beta", "Gamma")["undo"], "")

    def test_pinned_and_unpinned_to_a_place(self):
        self.ok("list-pin", "Beta")
        r = self.ok("list-pin", "--off", "--after", "Alpha", "Beta")
        self.assertEqual((r["order"], r["rest"], r["pinned"]), ([], ["alpha", "beta", "gamma"], 0))
        self.ok("restore", r["undo"])
        self.assertEqual((self.ok("list-pin", "Beta")["pinned"], self.files()), (1, {}))
        # A pin gives its place up: unpinned again it is one never moved
        self.rest("--to", "top", "Gamma")
        self.assertEqual(self.ok("list-pin", "--before", "Beta", "Gamma")["order"], ["gamma", "beta"])
        self.assertEqual(self.files(), {})
        self.assertEqual(self.rest("Gamma"), "alpha gamma")

    def test_beside_one_of_the_other_group_is_refused(self):
        self.ok("list-pin", "Beta")
        for argv in (("--off", "--before", "Beta", "Alpha"), ("--before", "Gamma", "Beta"),
                     ("--off", "--after", "Alpha", "Alpha")):
            self.assertEqual(self.run_cli("list-pin", *argv).returncode, 1, argv)
        self.assertEqual(self.files(), {})

    def test_archived(self):
        self.rest("--to", "top", "Gamma")
        r = self.ok("list-archive", "Gamma")
        self.assertEqual(self.files(), {})
        self.assertEqual(self.run_cli("list-pin", "--off", "--to", "top", "Gamma").returncode, 1)
        self.assertEqual(self.run_cli("list-pin", "--off", "--before", "Gamma", "Beta").returncode, 1)
        self.ok("restore", r["undo"])
        self.assertEqual(self.files(), {"gamma": "1"})

    def test_undo(self):
        r = self.ok("list-pin", "--off", "--to", "up", "Gamma")
        self.ok("restore", r["undo"])
        self.assertEqual(self.files(), {})


@unittest.skipUnless(shutil.which("node"), "needs node to run app/Status.js")
class Window(unittest.TestCase):
    # As `tasks lists` gives them, by name
    LISTS = [dict(id=i, name=i.upper(), pinned=p, place=n, archived=False, open=0)
             for i, p, n in (("a", 0, 0), ("b", 2, 0), ("c", 0, 2), ("d", 1, 0), ("e", 0, 0), ("f", 0, 1), ("g", 0, 1))]

    def rows(self, lists=None, is_open=True):
        return archive_test.status([["projectRows", lists or self.LISTS, {"open": is_open, "keep": ""}]])[0]

    def test_order(self):
        self.assertEqual([r.get("id", "more") for r in self.rows()], ["d", "b", "more", "f", "g", "c", "a", "e"])
        # None pinned: no More, the same order
        loose = [dict(l, pinned=0) for l in self.LISTS]
        self.assertEqual([r["id"] for r in self.rows(loose)], ["f", "g", "c", "a", "b", "d", "e"])

    def drops(self, rows, *drops):
        got = archive_test.status([["dropPlace", rows, *d] for d in drops])
        return [d and f"{'off ' * d['off']}{'after' if d['after'] else 'before'} {d['other']}".strip() for d in got]

    def test_drop(self):
        rows = self.rows()      # 0 d, 1 b, 2 More, 3 f, 4 g, 5 c, 6 a, 7 e
        self.assertEqual(self.drops(rows, (0, 2, False), (3, 2, False), (3, 0, False), (0, 3, False), (0, 5, False),
                                    (3, 7, True), (6, 3, False)),
                         ["after b", "after b", "before d", "off before f", "off before c", "off after e", "off before f"])
        # Where it was
        self.assertEqual(self.drops(rows, (1, 2, False), (3, 3, False), (3, 4, False), (7, 7, True)), [None] * 4)
        # More closed: unpinned, among those out of sight
        self.assertEqual(self.drops(self.rows(is_open=False), (0, 2, True)), ["off before"])

    def test_drop_with_no_heading(self):
        rows = self.rows([l for l in self.LISTS if l["id"] in "bdac"])     # d b c a
        # Between the groups each stays in its own; past it, it goes to the other
        self.assertEqual(self.drops(rows, (0, 2, False), (3, 2, False), (0, 3, False), (3, 1, False)),
                         ["after b", "off before c", "off before a", "before b"])


if __name__ == "__main__":
    unittest.main()
