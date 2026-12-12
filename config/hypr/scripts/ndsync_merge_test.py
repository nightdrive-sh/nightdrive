#!/usr/bin/env python3
"""ndsync_merge.py's three-way merge of one settings file (#3359): key by key, a set list, the whole file when it
must, and conflicts left open or picked. Pure: no git repository, no home.

    .github/ci/check.py --test config/hypr/scripts/ndsync_merge_test.py
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ndsync_merge as m  # noqa: E402


def j(v):
    return m.dumps(v)


def merged(file, base, here, there, pick=lambda c: None):
    data, conflicts = m.merge_file(file, None if base is None else j(base), j(here), j(there), pick)
    return json.loads(data), [c.name() for c in conflicts]


class MergeTest(unittest.TestCase):
    def test_keys_next_to_each_other_merge(self):
        v, c = merged("bar.json", {"a": 1, "b": 2}, {"a": 5, "b": 2}, {"a": 1, "b": 7})
        self.assertEqual((v, c), ({"a": 5, "b": 7}, []))

    def test_objects_merge_inside(self):
        v, c = merged("theme.json", {"look": {"font": "Inter", "radius": 8}},
                      {"look": {"font": "DM Sans", "radius": 8}}, {"look": {"font": "Inter", "radius": 12}})
        self.assertEqual((v, c), ({"look": {"font": "DM Sans", "radius": 12}}, []))

    def test_a_key_removed_on_one_side(self):
        v, c = merged("theme.json", {"a": 1, "b": 2}, {"a": 1}, {"a": 3, "b": 2})
        self.assertEqual((v, c), ({"a": 3}, []))

    def test_the_same_key_to_two_values_is_a_conflict(self):
        v, c = merged("theme.json", {"color": "violet"}, {"color": "red"}, {"color": "green"})
        self.assertEqual(c, ["theme.json › color"])
        self.assertEqual(v["color"], "red")     # here stands in while it is open

    def test_a_pick_settles_it(self):
        v, c = merged("theme.json", {"color": "violet"}, {"color": "red"}, {"color": "green"}, lambda c: "there")
        self.assertEqual((v, c), ({"color": "green"}, []))

    def test_an_ordered_list_is_one_value(self):
        _, c = merged("bar.json", {"order": [1, 2]}, {"order": [2, 1]}, {"order": [1, 2, 3]})
        self.assertEqual(c, ["bar.json › order"])

    def test_hidden_merges_as_a_set(self):
        v, c = merged("bar.json", {"hidden": ["a", "b"]}, {"hidden": ["a", "b", "c"]}, {"hidden": ["b", "d"]})
        self.assertEqual((v, c), ({"hidden": ["b", "c", "d"]}, []))

    def test_without_a_base_only_differing_keys_conflict(self):
        v, c = merged("theme.json", None, {"color": "red", "name": "x"}, {"color": "red", "look": {}})
        self.assertEqual((v, c), ({"color": "red", "look": {}, "name": "x"}, []))
        _, c = merged("theme.json", None, {"color": "red"}, {"color": "blue"})
        self.assertEqual(c, ["theme.json › color"])

    def test_deleted_on_one_side_and_changed_on_the_other(self):
        data, c = m.merge_file("bar.json", j({"a": 1}), None, j({"a": 2}))
        self.assertEqual([x.name() for x in c], ["bar.json"])
        self.assertIsNone(data)
        data, c = m.merge_file("bar.json", j({"a": 1}), None, j({"a": 1}))
        self.assertEqual((data, c), (None, []))     # deleted here, unchanged there: deleted

    def test_text_merges_by_line(self):
        base = b"one\ntwo\nthree\nfour\nfive\n"
        data, c = m.merge_file("x.conf", base, base.replace(b"one", b"ONE"), base.replace(b"five", b"FIVE"))
        self.assertEqual((data, c), (b"ONE\ntwo\nthree\nfour\nFIVE\n", []))
        data, c = m.merge_file("x.conf", base, base.replace(b"one", b"1"), base.replace(b"one", b"uno"))
        self.assertEqual(len(c), 1)

    def test_broken_json_is_the_whole_file(self):
        data, c = m.merge_file("bar.json", j({"a": 1}), b"{", j({"a": 2}))
        self.assertEqual([x.name() for x in c], ["bar.json"])

    def test_changes_reads_key_by_key(self):
        self.assertEqual(m.changes("theme.json", j({"color": "violet", "look": {"r": 8}}),
                                   j({"color": "red", "look": {"r": 8, "f": "x"}})),
                         ['theme.json › color: "violet" → "red"', 'theme.json › look › f: (not set) → "x"'])
        self.assertEqual(m.changes("theme.json", None, j({"a": 1})), ["theme.json › a: (not set) → 1"])

    def test_put_back_one_key(self):
        old, new = j({"a": 1, "look": {"r": 8}}), j({"a": 2, "b": 3, "look": {"f": "x", "r": 4}})
        for key, want in ((("a",), {"a": 1, "b": 3, "look": {"f": "x", "r": 4}}),
                          (("b",), {"a": 2, "look": {"f": "x", "r": 4}}),
                          (("look", "r"), {"a": 2, "b": 3, "look": {"f": "x", "r": 8}})):
            self.assertEqual(json.loads(m.put_back(old, new, key)), want)
        self.assertEqual(m.put_back(b"old", b"new", ()), b"old")
        self.assertEqual(json.loads(m.put_back(old, None, ("a",))), {"a": 1})       # deleted here
        self.assertEqual(json.loads(m.put_back(None, j({"a": 2}), ("a",))), {})     # new here


if __name__ == "__main__":
    unittest.main()
