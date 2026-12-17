#!/usr/bin/env python3
"""A task's type in CATEGORIES (#3898): `check.py --test plugins/tasks/lib/kind_test.py`. Setting it keeps the
categories another app put there, reads one written in another case, and a type that isn't one is refused."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kind  # noqa: E402
from ics import Line, Task  # noqa: E402


class Kind(unittest.TestCase):
    def test_none_at_first(self):
        self.assertEqual(kind.of(Task.new("x")), "")

    def test_set_and_change(self):
        t = Task.new("x")
        kind.set_kind(t, "Bug")
        self.assertEqual((kind.of(t), t.get("CATEGORIES")), ("bug", "bug"))
        kind.set_kind(t, "idea")
        self.assertEqual(kind.of(t), "idea")
        kind.set_kind(t, "none")
        self.assertIsNone(t.line("CATEGORIES"))

    def test_other_categories_stay(self):
        t = Task.new("x")
        t.put(Line("CATEGORIES", {}, "Work,Feature"))
        t.lines.insert(t.start + 1, Line("CATEGORIES", {}, "home\\,garden"))
        self.assertEqual(kind.of(t), "feature")     # another client's case
        kind.set_kind(t, "bug")
        self.assertEqual(kind.categories(t), ["home\\,garden", "Work", "bug"])
        kind.set_kind(t, "")
        self.assertEqual(kind.categories(t), ["home\\,garden", "Work"])
        # Written back and read again, the escaped comma is still one category
        self.assertEqual(kind.categories(Task(str(t))), ["home\\,garden", "Work"])

    def test_a_wrong_type_changes_nothing(self):
        t = Task.new("x")
        kind.set_kind(t, "feature")
        with self.assertRaises(ValueError):
            kind.set_kind(t, "chore")
        self.assertEqual(kind.of(t), "feature")


if __name__ == "__main__":
    unittest.main()
