#!/usr/bin/env python3
"""Two computers' snippets made one by trigger (snippets_merge.py, #4575): what either side added, changed or removed
since they last agreed; a trigger given two texts keeps both; a side that isn't a list of snippets."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snippets_merge  # noqa: E402


def f(**snips):
    return json.dumps([{"trigger": k, "text": v} for k, v in snips.items()]).encode()


def got(data):
    return {s["trigger"]: s["text"] for s in json.loads(data)}


def merge(base, mine, theirs):
    return got(snippets_merge.merge(base, mine, theirs, "laptop"))


class Merge(unittest.TestCase):
    def test_first_sync_is_a_union(self):
        self.assertEqual(merge(None, f(a="1", b="2"), f(b="2", c="3")), {"a": "1", "b": "2", "c": "3"})

    def test_first_sync_two_texts_keep_both(self):
        self.assertEqual(merge(None, f(a="mine"), f(a="hub")), {"a": "hub", "a (laptop)": "mine"})

    def test_one_side_changes(self):
        base = f(a="1", b="2", c="3")
        self.assertEqual(merge(base, f(a="1x", b="2", c="3"), f(a="1", b="2", d="4")),
                         {"a": "1x", "b": "2", "d": "4"})

    def test_removed_on_one_side_unchanged_on_other_goes(self):
        self.assertEqual(merge(f(a="1", b="2"), f(a="1"), f(a="1", b="2")), {"a": "1"})
        self.assertEqual(merge(f(a="1", b="2"), f(a="1", b="2"), f(b="2")), {"b": "2"})

    def test_an_edit_beats_a_removal(self):
        self.assertEqual(merge(f(a="1"), f(a="1x"), f()), {"a": "1x"})
        self.assertEqual(merge(f(a="1"), f(), f(a="1y")), {"a": "1y"})

    def test_both_change_one_trigger(self):
        self.assertEqual(merge(f(a="1"), f(a="mine"), f(a="hub")), {"a": "hub", "a (laptop)": "mine"})

    def test_both_change_it_alike(self):
        self.assertEqual(merge(f(a="1"), f(a="same"), f(a="same")), {"a": "same"})

    def test_a_copy_is_not_made_twice(self):
        theirs = f(**{"a": "hub", "a (laptop)": "mine"})
        self.assertEqual(merge(f(a="1"), f(a="mine"), theirs), {"a": "hub", "a (laptop)": "mine"})

    def test_a_taken_copy_name_gets_a_number(self):
        theirs = f(**{"a": "hub", "a (laptop)": "older"})
        self.assertEqual(merge(f(a="1"), f(a="mine"), theirs),
                         {"a": "hub", "a (laptop)": "older", "a (laptop 2)": "mine"})

    def test_extra_fields_and_format_are_kept(self):
        mine = json.dumps([{"trigger": "b", "text": "2", "note": "x"}]).encode()
        out = snippets_merge.merge(None, mine, f(a="1"), "laptop")
        self.assertEqual(json.loads(out), [{"trigger": "a", "text": "1"}, {"trigger": "b", "text": "2", "note": "x"}])
        self.assertTrue(out.endswith(b"]\n"))

    def test_a_broken_side(self):
        self.assertIsNone(snippets_merge.merge(None, b"[", f(a="1"), "laptop"))
        self.assertIsNone(snippets_merge.merge(None, b'{"a": 1}', f(a="1"), "laptop"))
        self.assertEqual(merge(None, f(a="1"), b"not json"), {"a": "1"})
        self.assertEqual(merge(b"[", f(a="1"), f(b="2")), {"a": "1", "b": "2"})

    def test_one_trigger_twice_isnt_merged(self):
        twice = json.dumps([{"trigger": "a", "text": "1"}, {"trigger": "a", "text": "2"}]).encode()
        self.assertIsNone(snippets_merge.merge(None, twice, f(b="2"), "laptop"))
        self.assertIn("'a'", snippets_merge.problem(twice))
        self.assertIsNone(snippets_merge.problem(f(a="1", b="2")))
        self.assertIsNone(snippets_merge.problem(None))


if __name__ == "__main__":
    unittest.main()
