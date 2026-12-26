#!/usr/bin/env python3
"""Another charger in a charging stop's place (#6060): what chargeswap.py offers and in which order, that nothing is asked of the route
service for it, and the plan made by the one picked (chargeplan.py's wish) and by what is accepted. On chargeplan_test.py's
made-up straight road, some 0.2 % of the battery a kilometre."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chargeplan  # noqa: E402
import chargeswap  # noqa: E402
from chargeplan_test import SOURCES, mine, site, spot, way  # noqa: E402

source = chargeplan.source

ENDS = [spot(0), spot(800)]
SITES = [site("First", 300, 200), site("Near first", 290, 150), site("Slow first", 280, 50), site("Taken", 305, 180), site("Broken", 302, 400), site("Other plug", 303, 400, "chademo"),
         site("Second", 620, 200), site("Near second", 610, 150)]
STATES = {"Taken-0": ["t", 1], "Taken-1": ["t", 1], "Broken-0": ["x", 1], "Broken-1": ["x", 1]}


class Swap(unittest.TestCase):
    def setUp(self):
        self.routed, self.slow = [], {}

        def route(points, *_):
            self.routed.append(points)
            return [way(points, [(s["lat"], self.slow[s["stations"][0]["name"]]) for s in SITES if s["stations"][0]["name"] in self.slow])]
        every = {p[0]: ["f", 1] for s in SITES for p in s["stations"][0]["points"]}
        for p in (mock.patch.object(source, "known", lambda *_: {"sites": SITES, "tariffs": {}, "states": {**every, **STATES}, "trouble": "", "failed": "", "sources": SOURCES}),
                  mock.patch.object(chargeplan.valhalla, "route", route)):
            p.start()
            self.addCleanup(p.stop)

    def plan(self, places=ENDS, wish=None, car=None):
        return chargeplan.plan(way([(p["lat"], p["lng"]) for p in places]), places, car or mine(), wish)

    def others(self, d, n, places=ENDS, **more):
        c = d["stops"][n]
        asked = {"current": {"lat": c["lat"], "lng": c["lng"], "at": c["by"]["at"]}, "stops": [s for s in d["stops"] if not s["old"]], "wish": None, "seconds": d["seconds"], **more}
        before = len(self.routed)
        found = json.loads(json.dumps(chargeswap.others(way([(p["lat"], p["lng"]) for p in places]), places, mine(), asked)))["others"]
        self.assertEqual(len(self.routed), before, "nothing is asked of the route service")
        return found

    def names(self, rows):
        return [s["name"] for s in rows]

    def test_the_quickest_first_and_only_those_that_do(self):
        d = self.plan()
        self.assertEqual(self.names(d["stops"]), ["First", "Second"])
        rows = self.others(d, 0)
        self.assertEqual(self.names(rows), ["Taken", "Near first", "Slow first"], "none broken, of another plug or in the other stop's place")
        self.assertEqual([r["more"] for r in rows], sorted(r["more"] for r in rows))
        self.assertGreater(rows[2]["more"], 1200, "at 50 kW")
        self.assertEqual((rows[0]["state"], rows[0]["free"], rows[0]["total"]), ("taken", 0, 2))
        self.assertTrue(all(r["arrive"] >= 10 and r["leave"] >= r["arrive"] + chargeplan.REAL for r in rows))

    def test_the_one_picked_and_the_others_as_they_were(self):
        d = self.plan()
        row = self.others(d, 0)[2]
        before = len(self.routed)
        q = self.plan(wish=row["wish"])
        self.assertEqual((self.names(q["stops"]), q["dropped"], len(self.routed) - before), (["Slow first", "Second"], False, 1))
        self.assertAlmostEqual(q["seconds"] - d["seconds"], row["more"], delta=180)
        # The next one changed too: the first stays the one picked, and is offered no more in the other's place
        rows = self.others(q, 1, wish=row["wish"])
        self.assertEqual(self.names(rows), ["Near second"])
        self.assertEqual(self.names(self.plan(wish=rows[0]["wish"])["stops"]), ["Slow first", "Near second"])
        self.assertIn("First", self.names(self.others(q, 0, wish=row["wish"])), "back to the one before")

    def test_one_too_far_by_road(self):
        d = self.plan()
        row = next(r for r in self.others(d, 0) if r["name"] == "Near first")
        self.slow = {"Near first": 300}
        q = self.plan(wish=row["wish"])
        self.assertEqual((q["stops"], q["dropped"], q["trouble"]), ([], True, ""))

    def test_an_accepted_one_is_kept(self):
        d = self.plan(wish=self.others(self.plan(), 0)[2]["wish"])
        slow, second = d["stops"]
        places = [ENDS[0], {"lat": slow["lat"], "lng": slow["lng"], "to": slow["leave"]}, ENDS[1]]
        q = self.plan(places)
        self.assertEqual([(s["name"], s["old"]) for s in q["stops"]], [("Slow first", True), ("Second", False)], "not passed by for a quicker one")
        self.assertGreaterEqual(q["stops"][0]["leave"], slow["leave"])
        # Changed on the route: weighed on the way without it
        rows = self.others(q, 0, current={"lat": slow["lat"], "lng": slow["lng"], "leg": 0})
        self.assertEqual(self.names(rows)[:1], ["First"])
        self.assertLess(rows[0]["more"], 0, "quicker than now")

    def test_how_they_are_now(self):
        rows = chargeswap.rows([{"lat": SITES[3]["lat"], "lng": SITES[3]["lng"]}, spot(100)], mine())["rows"]
        self.assertEqual((rows[0]["name"], rows[0]["state"], rows[1]), ("Taken", "taken", None))


if __name__ == "__main__":
    unittest.main()
