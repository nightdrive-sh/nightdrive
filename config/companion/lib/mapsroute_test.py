"""A route on the page, the computer's side (#6114): which requests become `maps route`'s arguments, what of its answer the page gets, that
a route from where the phone is leaves nothing on the disk, and the saved ones. The route service and the traffic are stand-ins."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../../../plugins/maps/lib")]
import mapsroute  # noqa: E402
import mapsview  # noqa: E402
import mapsview_demo  # noqa: E402
import route_service  # noqa: E402
import routestore  # noqa: E402
import traffic_service  # noqa: E402

A, B = ({"lat": lat, "lng": lng} for lat, lng in (route_service.FROM, route_service.TO))
MIDDLE = {"lat": 60.18, "lng": 24.93}


def saved(name="To the game", **more):
    place = {"id": "", "glyph": "map-pin", "kind": ""}
    return {"name": name, "mode": "car", "places": [{**place, **A, "name": "Station"}, {**place, **B, "name": "Stadium"}], **more}


class Asked(unittest.TestCase):
    def test_a_route(self):
        self.assertEqual(["route", "--json", "--no-plan", "--mode=car", "--traffic", "--via=60.18000,24.93000", "--", "60.17090,24.94140", "60.18680,24.92710"],
                         mapsroute.asked({"places": [A, MIDDLE, B], "mode": "car"}))
        hold = [[60.17, 24.94, None], [60.18, 24.93, 12]]
        got = mapsroute.asked({"places": [A, B], "mode": "foot", "hold": hold, "now": True})
        self.assertEqual(["--mode=foot", "--unkept", "--hold=" + json.dumps(hold)], got[3:6])

    def test_what_is_none(self):
        for body in ({}, {"places": [A], "mode": "car"}, {"places": [A] * 11, "mode": "car"}, {"places": [A, B], "mode": "--help"}, {"places": [A, {"lat": "1", "lng": 2}], "mode": "car"},
                     {"places": [A, {"lat": 91, "lng": 2}], "mode": "car"}, {"places": [A, None], "mode": "car"}, {"places": [A, B], "mode": "car", "hold": "--x"},
                     {"places": [A, B], "mode": "car", "hold": [[1, 2]] * 3}, {"places": [A, {"lat": float("nan"), "lng": 2}], "mode": "car"}):
            self.assertIsNone(mapsroute.asked(body), body)
        for key in (None, "", "../../etc/passwd", "--help", "ab12" * 5):
            self.assertIsNone(mapsroute.kept("removeroute", {"key": key}), key)
        self.assertEqual({"name": "x"}, mapsroute.kept("saveroute", {"name": "x", "other": 1})[1])


class Computer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        address, self.asked = route_service.start(self)
        traffic, _ = traffic_service.start(self)
        patch = mock.patch.dict(os.environ, {"HOME": tmp.name, "XDG_CACHE_HOME": f"{tmp.name}/cache", "XDG_DATA_HOME": f"{tmp.name}/data", "NIGHTDRIVE_PLACES_WIFI": "",
                                             "MAPS_VALHALLA": address, **traffic})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("XDG_CONFIG_HOME", None)
        settings = self.home / ".config/nightdrive/settings"
        settings.mkdir(parents=True)
        (settings / "maps.json").write_text(json.dumps({"car": {"name": "Test car", "usable": 50, "use": 20}, "carWinter": 30}))
        self.maps = mapsview.Computer()

    def ways(self, *places, mode="car", **more):
        return self.maps.post(["route"], {"places": list(places), "mode": mode, **more})

    def test_the_ways(self):
        code, got = self.ways(A, B)
        self.assertEqual((200, 2), (code, len(got["routes"])))
        first = got["routes"][0]
        self.assertGreater(len(first["line"]), 50)
        self.assertEqual(sum(s["metres"] for s in first["steps"]) // 100, first["metres"] // 100)
        self.assertEqual({"drive", "metres"}, set(first["steps"][0]), "its words stay here")
        self.assertTrue(first["hold"])
        self.assertEqual((80, 30, 0), tuple(got["car"][k] for k in ("start", "extra", "winter")))
        jams = got["traffic"]
        self.assertEqual((2, {"accident", "roadwork"}), (len(jams["ways"]), {i["kind"] for i in jams["ways"][0]["items"]}))
        self.assertEqual({"id", "credit"}, set(jams["sources"][0]))
        code, got = self.ways(A, MIDDLE, B, hold=first["hold"])
        self.assertEqual((200, 1), (code, len(got["routes"])))
        self.assertIn("through", [p.get("type") for p in self.asked[-1][1]["locations"]], "the way picked is kept to by a stop")
        code, got = self.ways(A, B, mode="foot")
        self.assertEqual((200, None, None), (code, got["car"], got["traffic"]))

    def test_where_the_phone_is_isnt_kept(self):
        self.assertEqual(200, self.ways(A, B, now=True)[0])
        texts = [p.read_bytes() for p in self.home.rglob("*") if p.is_file()]
        self.assertFalse([t for t in texts if b'"trip"' in t], "the route service's answer is on the disk")
        self.assertEqual(200, self.ways(A, B)[0])
        self.assertEqual(2, len(self.asked), "nor is it the next one's")
        self.ways(A, B)
        self.assertEqual(2, len(self.asked), "any other is kept")

    def test_a_no_and_no_answer(self):
        self.asked.refuse = (400, {"error_code": 154, "error": "Path distance exceeds the max distance limit: 100000 meters"})
        self.assertEqual((400, {"error": "Too far on foot: the limit is 100 km in a straight line."}), self.ways(A, B, mode="foot"))
        with mock.patch.object(mapsview.subprocess, "run", side_effect=mapsview.subprocess.TimeoutExpired("x", 1)):
            self.assertEqual(502, self.ways(A, B)[0])
        self.assertEqual(400, self.maps.post(["route"], {"places": []})[0])
        self.assertEqual(400, self.maps.post(["route"], ["x"])[0])

    def test_the_saved_ones(self):
        for maps in (self.maps, mapsview_demo.Demo()):
            key, many = "ab12" * 4, len(maps.routes())
            code, got = maps.post(["saveroute"], saved(key=key))
            self.assertEqual((200, key, many + 1), (code, got["saved"]["key"], len(got["routes"])))
            self.assertTrue(routestore.valid(got["saved"]))
            self.assertEqual(many + 1, len(maps.post(["saveroute"], saved(key=key))[1]["routes"]), "sent again it is the same one")
            code, got = maps.post(["saveroute"], {"key": key, "name": "Named anew"})
            self.assertEqual((200, "Named anew", 2), (code, got["saved"]["name"], len(got["saved"]["places"])))
            code, got = maps.post(["removeroute"], {"key": key})
            self.assertEqual((200, "Named anew", many), (code, got["removed"]["name"], len(got["routes"])))
            self.assertEqual(400, maps.post(["saveroute"], {"key": key, "name": "Too late"})[0])
        self.assertEqual(400, self.maps.post(["saveroute"], saved(name=""))[0])

    def test_the_demo_answers_alike(self):
        demo = mapsview_demo.Demo()
        for places in ((A, B), (A, MIDDLE, B)):
            mine, theirs = self.ways(*places)[1], demo.post(["route"], {"places": list(places), "mode": "car"})[1]
            self.assertEqual((set(mine), set(mine["routes"][0]), set(mine["routes"][0]["parts"][0]), set(mine["traffic"]), set(mine["traffic"]["ways"][0]), set(mine["car"])),
                             (set(theirs), set(theirs["routes"][0]), set(theirs["routes"][0]["parts"][0]), set(theirs["traffic"]), set(theirs["traffic"]["ways"][0]), set(theirs["car"])))


if __name__ == "__main__":
    unittest.main()
