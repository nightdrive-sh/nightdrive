#!/usr/bin/env python3
"""The user's own order of Maps' favourites (favorder.py, #6065): by name until one is moved, kept with a removal and its undo and
when a favourite becomes a Place, and two computers' orders put together. The places are made up."""
import json
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import favorder  # noqa: E402
import favourites_test  # noqa: E402

NOW = "2026-12-%02dT12:00:00.000+00:00"


class Order(favourites_test.Home):
    def names(self, d=None):
        return "".join(p["name"] for p in (d["all"] if d else self.ask("list", "--json")))

    def fill(self, names):
        """In a shuffled order, so that saving isn't what sorts them. → {name: key}"""
        out = {}
        for n in random.sample(names, len(names)):
            out[n] = self.ask("save", given={"name": n, "lat": 60, "lng": 20 + ord(n) / 100})["saved"]["key"]
        return out

    def test_moved(self):
        k = self.fill("abcde")
        self.assertEqual(self.names(), "abcde")
        self.assertNotIn("order", self.ask("list", "--json")[0], "by name yet")
        self.assertEqual(self.names(self.ask("move", k["d"], k["a"])), "adbce")
        self.assertEqual(self.names(self.ask("move", k["e"])), "eadbc")
        self.assertEqual(self.names(self.ask("move", k["e"], k["c"])), "adbce")
        self.assertEqual([p["order"] for p in self.ask("list", "--json")], [0, 1, 2, 3, 4])
        self.assertEqual((self.folder / "order.json").stat().st_mode & 0o777, 0o600)
        for args in ((k["a"], k["a"]), ("0" * 16,), (k["a"], "0" * 16)):
            self.assertIn("can't be moved", self.refused("move", *args))

    def test_a_new_one_is_last_and_a_removed_one_comes_back_to_its_place(self):
        k = self.fill("bcd")
        self.ask("move", k["d"], k["b"])
        self.fill("a")
        self.assertEqual(self.names(), "bdca")
        gone = self.ask("remove", k["d"])
        self.assertEqual(self.names(gone), "bca")
        self.ask("move", k["c"])
        self.assertEqual(self.names(self.ask("save", given=gone["removed"])).replace("d", ""), "cba")

    def test_home_and_work_stay_first(self):
        self.places({"name": "work", "wifi": [], "centre": {"lat": 61, "lon": 24, "radius": 150}},
                    {"name": "home", "wifi": [], "centre": {"lat": 62, "lon": 24, "radius": 150}})
        k = self.fill("ab")
        self.assertEqual([p["name"] for p in self.ask("move", k["b"])["all"]], ["Home", "Work", "b", "a"])
        self.assertIn("can't be moved", self.refused("move", k["a"], "place:home"))
        self.assertIn("can't be moved", self.refused("move", "place:home"))

    def test_a_place_among_them(self):
        k = self.fill("ac")
        self.places({"name": "b", "wifi": [], "centre": {"lat": 60, "lon": 20 + ord("b") / 100, "radius": 150}})
        self.assertEqual(self.names(self.ask("move", "place:b")), "bac")
        self.assertNotIn("place:", (self.folder / "order.json").read_text(), "the Hub isn't told a Place's name")
        saved = self.ask("save", given={"name": "b", "lat": 60, "lng": 20 + ord("b") / 100})
        self.assertEqual(self.names(saved), "bac", "saved as a favourite too")
        self.ask("move", k["c"])
        self.ask("move", k["a"], saved["saved"]["key"])
        self.assertEqual(self.names(self.ask("remove", saved["saved"]["key"])), "cba", "a Place alone again")

    def test_a_favourite_and_a_place_that_become_one(self):
        k = self.fill("abcde")
        self.places({"name": "z", "wifi": [], "centre": {"lat": 60, "lon": 20 + ord("a") / 100, "radius": 150}})
        self.assertEqual(self.names(self.ask("move", k["b"], k["c"])), "acbdez")
        self.assertEqual(self.names(self.ask("save", given={"key": k["a"], "name": "z"})), "zcbde")
        self.assertEqual(self.names(self.ask("move", k["e"], k["a"])), "zecbd")
        self.assertEqual(self.names(self.ask("move", k["b"], k["a"])), "zbecd")

    def test_a_broken_file_is_no_order(self):
        k = self.fill("ab")
        for text in ("{", "[]", '{"keys": ["x"], "updated": "%s"}' % (NOW % 1), '{"keys": [], "updated": 1}'):
            (self.folder / "order.json").write_text(text)
            self.assertEqual(self.names(), "ab", text)
        self.assertEqual(self.names(self.ask("move", k["b"])), "ba")


class Merge(unittest.TestCase):
    def test_the_later_order_with_what_only_the_other_has(self):
        def order(day, words):
            return {"keys": [c * 16 for c in words], "updated": NOW % day}
        for older, newer, both in (("abc", "cba", "cba"), ("abdc", "cba", "cbda"), ("dabc", "cba", "dcba"), ("abc", "", "abc"), ("", "ab", "ab")):
            for args in ((order(1, older), order(2, newer)), (order(2, newer), order(1, older))):
                self.assertEqual(favorder.merge(*args), order(2, both), (older, newer))
        d = order(1, "ab")
        self.assertEqual(favorder.parse(favorder.dump(d).encode()), d)
        self.assertEqual(json.loads(favorder.dump(d)), d)


if __name__ == "__main__":
    unittest.main()
