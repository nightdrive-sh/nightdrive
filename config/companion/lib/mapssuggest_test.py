"""A stop suggested on a route on the page, the computer's side (#6115): which requests become Maps' commands' argument, that all it takes is in the
request (the car too), that one from where the phone is leaves nothing of it on the disk, and the demo's answers. The services are stand-ins."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../../../plugins/maps/lib")]
import charge_service  # noqa: E402
import mapssuggest  # noqa: E402
import mapsview  # noqa: E402
import mapsview_demo  # noqa: E402
import route_service  # noqa: E402
import tile_service  # noqa: E402

A, B = ({"lat": lat, "lng": lng} for lat, lng in (route_service.FROM, route_service.TO))
# A battery so small that the way across Helsinki takes a good part of it (chargeplan_test.py's), as `route` tells a car
CAR = {"name": "Small", "usable": 2, "use": 20, "plug": "ccs", "dc": 50, "ac": 11, "start": 35, "extra": 25, "winter": 0, "least_stop": 5, "least_end": 10}
ROUTE = {"places": [A, B], "way": 0, "hold": None, "mode": "car", "car": None, "now": False}
CAFES = [("N1", "cafe", "Corner", 600, 0, {"opening_hours": "24/7"}), ("N2", "cafe", "Second", 800, -150, {}), ("N3", "cafe", "Shut", 650, 0, {"opening_hours": "Mo-Su off"})]


class Asked(unittest.TestCase):
    def test_what_goes_to_the_command(self):
        got = mapssuggest.asked("suggest", {**ROUTE, "car": {**CAR, "winter": 30}, "kind": "cafe", "lang": "fi", "after": 900, "now": True, "odd": "x"})
        self.assertEqual(("cafe", "fi", 900, None, True, []), tuple(got[k] for k in ("kind", "lang", "after", "before", "unkept", "charges")))
        self.assertEqual((35, 30, True, 5, 10, 2), (*(got["values"][k] for k in ("carStart", "carWinter", "carWinterOn", "carLeastStop", "carLeastEnd")), got["values"]["car"]["usable"]))
        self.assertNotIn("odd", got)
        self.assertNotIn("values", mapssuggest.asked("suggest", {**ROUTE, "kind": "cafe"}))
        got = mapssuggest.asked("chargeplan", {**ROUTE, "car": CAR, "places": [A, {**A, "lat": 60.18, "to": 70, "name": "Not sent on"}, B], "wish": {"want": [B], "not": [], "most": 1}})
        self.assertEqual({"lat": 60.18, "lng": A["lng"], "to": 70}, got["places"][1])

    def test_what_is_none(self):
        for what, more in (("suggest", {}), ("suggest", {"kind": "--x"}), ("suggest", {"kind": "food", "places": [A]}), ("suggest", {"kind": "food", "way": 3}), ("suggest", {"kind": "food", "way": "0"}),
                           ("suggest", {"kind": "food", "mode": "boat"}), ("suggest", {"kind": "food", "at": "1"}), ("suggest", {"kind": "food", "want": {"lat": 1}}), ("suggest", {"kind": "food", "lang": "../x"}),
                           ("suggest", {"kind": "food", "charges": [{"lat": 1, "lng": 2, "name": "x" * 30000}]}), ("suggest", {"kind": "food", "hold": [[1]]}), ("chargeplan", {}),
                           ("chargeplan", {"car": CAR, "wish": {"want": [1]}}), ("chargeplan", {"car": CAR, "mode": "foot"}), ("chargeswap", {"car": CAR}), ("chargeswap", {"car": CAR, "current": A, "stops": [], "seconds": None})):
            self.assertIsNone(mapssuggest.asked(what, {**ROUTE, **more}), (what, more))


class Computer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        ways, self.routes = route_service.start(self)
        points, _ = charge_service.start(self)
        tiles, self.tiles = tile_service.start(self)
        self.tiles.places = CAFES
        patch = mock.patch.dict(os.environ, {"HOME": tmp.name, "XDG_CACHE_HOME": f"{tmp.name}/cache", "XDG_DATA_HOME": f"{tmp.name}/data", "NIGHTDRIVE_PLACES_WIFI": "",
                                             "MAPS_VALHALLA": ways, "MAPS_AFIR": points, "MAPS_TILES": tiles, "MAPS_NOMINATIM": tiles})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("XDG_CONFIG_HOME", None)
        self.maps = mapsview.Computer()

    def post(self, what, maps=None, **more):
        return (maps or self.maps).post([what], {**ROUTE, **more})

    def test_a_cafe_and_why_there_is_none(self):
        code, got = self.post("suggest", kind="cafe")
        self.assertEqual((200, "Corner", ["Second"]), (code, got["place"]["name"], [o["name"] for o in got["others"]]))
        self.assertEqual((200, None, "No restaurants found near the route."), (lambda c, g: (c, g["place"], g["trouble"]))(*self.post("suggest", kind="food")))
        self.assertEqual((400, {"error": "Charge is for a route by car."}), self.post("suggest", kind="charge", mode="foot"))
        self.assertEqual(400, self.post("suggest", kind="")[0])

    def test_the_plan_is_by_the_car_in_the_request(self):
        """This computer's settings have none"""
        code, plan = self.post("chargeplan", car=CAR)
        self.assertEqual((200, "", 1), (code, plan["trouble"], len(plan["stops"])))
        stop = plan["stops"][0]
        code, got = self.post("chargeswap", car=CAR, current={"lat": stop["lat"], "lng": stop["lng"], "at": stop["by"]["at"]}, stops=[{k: stop[k] for k in ("lat", "lng", "by")}], seconds=plan["seconds"])
        self.assertEqual(200, code)
        for row in got["others"]:
            self.assertEqual(200, self.post("chargeplan", car=CAR, wish=row["wish"])[0])

    def test_one_on_the_route_is_changed(self):
        """Left out of the places, by the part of the way it was on (#6142)"""
        stop = self.post("chargeplan", car=CAR)[1]["stops"][0]
        own = {"lat": stop["lat"], "lng": stop["lng"]}
        code, got = self.post("chargeswap", car=CAR, current={**own, "leg": 0}, stops=[], seconds=900)
        self.assertEqual(200, code)
        self.assertNotIn(own, [{k: o[k] for k in own} for o in got["others"]])
        for row in got["others"]:
            code, plan = self.post("chargeplan", car=CAR, wish=row["wish"])
            self.assertEqual((200, ""), (code, plan["trouble"]))
        for leg in (1, -1, "0", None):
            self.assertEqual(400, self.post("chargeswap", car=CAR, current={**own, "leg": leg}, stops=[], seconds=900)[0], leg)

    def test_where_the_phone_is_isnt_kept(self):
        self.assertEqual(200, self.post("chargeplan", car=CAR, now=True)[0])
        self.assertEqual("Corner", self.post("suggest", kind="cafe", now=True)[1]["place"]["name"])
        left = [p.relative_to(self.home) for p in self.home.rglob("*") if p.is_file() and p.suffix == ".json" and not p.name.startswith("fintraffic")]
        self.assertEqual([], left, "neither its ways nor the parts of the map round it")
        self.post("suggest", kind="cafe")
        self.assertTrue(list((self.home / "cache").rglob("services/*.json")), "any other's are")

    def test_the_demo_answers_alike(self):
        demo = mapsview_demo.Demo()
        for what, more in (("suggest", {"kind": "cafe"}), ("chargeplan", {"car": CAR})):
            mine, theirs = self.post(what, **more)[1], self.post(what, demo, **more)[1]
            self.assertEqual(set(mine), set(theirs))
            row = (lambda d: d["place"] if what == "suggest" else d["stops"][0])
            self.assertFalse({"place", "leg", "arrive", "seconds", "by", "open", "more", "rough"} & set(row(mine)) - set(row(theirs)), what)
        self.assertEqual(3, len(self.post("chargeswap", demo, car=CAR, current={**A, "at": 100}, stops=[], seconds=900)[1]["others"]))
        self.assertIn("later", self.post("suggest", demo, kind="food", at=90000, after=90000)[1]["trouble"])


if __name__ == "__main__":
    unittest.main()
