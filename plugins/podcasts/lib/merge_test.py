#!/usr/bin/env python3
"""merge.py on its own (the Hub's shared cases are merge_cases_test.py's): what is a file of the collection, and that the
two sides of a conflict come out the same whichever device merges.

    .github/ci/check.py --test plugins/podcasts/lib/merge_test.py
"""
import itertools
import json
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import merge  # noqa: E402

POD, EP = "a" * 16, "1" * 16
PLACE = "places/%s/%s.json" % (POD, EP)


def place(at, secs, played=False):
    return merge.dump({"id": POD + "/" + EP, "at": at, "place": secs, "played": played})


def queue(at, ids):
    return merge.dump({"at": at, "items": [{"id": "%s/%016x" % (POD, i), "title": str(i), "url": "u"} for i in ids]})


def order(data):
    return [int(e["title"]) for e in json.loads(data)["items"]]


class MergeTest(unittest.TestCase):
    def test_paths(self):
        for p in ("subs/%s.json" % POD, "feeds/%s.json" % POD, PLACE, "queue.json", "now.json", "fetcher.json"):
            self.assertTrue(merge.ours(p), p)
        for p in ("subs/x.json", "subs/%s.json.bak" % POD, "places/%s.json" % POD, "other.json", "../queue.json", "", ".lock"):
            self.assertFalse(merge.ours(p), p)

    def test_a_place_is_the_same_whoever_merges(self):
        sides = [place(at, s, p) for at in (1, 2) for s in (0, 30) for p in (False, True)]
        for a, b in itertools.product(sides, sides):
            self.assertEqual(merge.merge(PLACE, None, a, b), merge.merge(PLACE, None, b, a))

    def test_up_next_loses_nothing_added_and_brings_nothing_back(self):
        rnd = random.Random(5739)
        for _ in range(500):
            base = rnd.sample(range(12), 5)
            sides = []
            for extra in (range(20, 24), range(30, 34)):
                s = [i for i in base if rnd.random() < .7] + rnd.sample(extra, rnd.randrange(3))
                rnd.shuffle(s)
                sides.append(s)
            a, b = sides
            out = order(merge.merge("queue.json", queue(1, base), queue(3, a), queue(2, b)))
            kept = {i for i in base if i in a and i in b}
            self.assertEqual(sorted(out), sorted(kept | (set(a) | set(b)) - set(base)))
            self.assertEqual([i for i in out if i in a], [i for i in a if i in out])     # the later side's order
            self.assertEqual(out, order(merge.merge("queue.json", queue(1, base), queue(2, b), queue(3, a))))

    def test_a_change_is_later_than_what_it_saw(self):
        self.assertEqual(merge.stamp(100, 50, None), 100)
        self.assertEqual(merge.stamp(100, 900), 901)       # a clock behind the other device's

    def test_what_isnt_a_file_of_ours(self):
        for path, data in ((PLACE, b"["), (PLACE, b"[" * 100000), (PLACE, b"[]"), (PLACE, place(-1, 0)), (PLACE, place(1, "x")),
                           ("queue.json", b'{"at": 1, "items": [{"id": "../x", "title": "", "url": ""}]}'),
                           ("now.json", b'{"at": true, "episode": null}'), ("subs/%s.json" % POD, b'{"feed": 1}'),
                           ("feeds/%s.json" % POD, b'{"title": "", "episodes": []}'),
                           ("feeds/%s.json" % POD, json.dumps({"id": POD, "title": "", "episodes": [
                               {"id": "../../x", "title": "", "url": "", "published": 1}]}).encode()),
                           ("other.json", b"{}")):
            self.assertIsNone(merge.parse(path, data), (path, data[:40]))


if __name__ == "__main__":
    unittest.main()
