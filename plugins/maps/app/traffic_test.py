#!/usr/bin/env python3
"""The traffic's disturbances in Maps' window (#6064): the layer and its key, one opened and closed, those on a route in the sidebar and to its keys,
one while a route's end is picked, and what is said when a service doesn't answer or none covers the place. Offscreen and without QtWebEngine,
against the stand-in (lib/traffic_service.py): two sources, the second a made-up country's."""
import json
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import route_service  # noqa: E402
import traffic_service  # noqa: E402

HELSINKI, PARIS = {"lat": 60.178, "lng": 24.935, "zoom": 13}, {"lat": 48.86, "lng": 2.35, "zoom": 12}
TURKU = {"lat": 60.45, "lng": 22.27, "zoom": 13}


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Traffic(unittest.TestCase):
    def open(self, at=HELSINKI, route=False, refuse=(), more=(), held=False, **kept):
        ways, self.routes = route_service.start(self)
        env, self.asked = traffic_service.start(self)
        self.asked.refuse.update(refuse)
        if held:
            self.asked.go.clear()
            self.addCleanup(self.asked.go.set)
        self.asked.feeds["roadworks"] += more

        def fill(home, _):
            state = home / ".local/state/maps"
            state.mkdir(parents=True, exist_ok=True)
            folder = home / ".config/nightdrive/settings"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "maps.json").write_text('{"homeAsked": true}')
            was = {"view": at, "shade": "", **kept}
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": was, "place": was, "at": 1}))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TESTS": "1", "MAPS_VALHALLA": ways, "MAPS_NOMINATIM": ways, "MAPS_PHOTON": "http://127.0.0.1:9", **env},
                          stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        app.until(lambda s: self.where(app).get("zoom"))
        if route:
            app.call("maps", "way", *route_service.FROM, *route_service.TO, "car")
            app.until(lambda s: (self.traffic(app)["route"] or {}).get("read"))
        return app

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def traffic(self, app):
        return self.where(app)["traffic"]

    def until(self, app, is_so):
        app.until(lambda s: is_so(self.traffic(app)))
        told = self.traffic(app)
        self.assertTrue(is_so(told), told)
        return told

    def kinds(self, told):
        return [i["kind"] for i in told["route"]["items"]]

    def texts(self, app, start):
        app.until(lambda s: any(t.startswith(start) for t in s["texts"]))
        self.assertTrue(any(t.startswith(start) for t in app.state()["texts"]), (start, app.state()["texts"]))

    def test_the_layer(self):
        app = self.open()
        told = self.until(app, lambda t: t["count"] > 0)
        self.assertTrue(told["on"], "from the start")
        self.assertIn("testland:2", told["marks"])
        self.assertEqual(told["covers"], "Finland and Testland")
        self.assertEqual(len(told["credits"]), 2, "both are in view")
        self.assertIsNone(told["route"])
        app.call("maps", "trafficMark", "testland:1")
        self.until(app, lambda t: t["open"])
        self.texts(app, "New bridge")
        self.texts(app, "Major disruption")
        self.texts(app, "Source:")
        app.press("Escape")
        self.until(app, lambda t: not t["open"])
        # Hidden, and kept so
        asked = len(self.asked)
        app.press("shift+t")
        told = self.until(app, lambda t: not t["on"])
        self.assertEqual((told["marks"], told["credits"]), ([], []))
        app.press("shift+t")
        self.until(app, lambda t: t["on"] and t["count"] > 0)
        self.assertEqual(len(self.asked), asked, "the copies are fresh")

    def test_moved_to_another_country_while_asking(self):
        app = self.open(at=TURKU, held=True)
        app.until(lambda s: self.asked)
        app.call("maps", "go", str(HELSINKI["lat"]), str(HELSINKI["lng"]), "13")
        app.until(lambda s: abs(self.where(app)["lng"] - HELSINKI["lng"]) < 1e-3)
        time.sleep(1)           # the map has rested, and nothing was asked for that
        self.assertNotIn("jams", [a[0] for a in self.asked])
        self.assertEqual(self.traffic(app)["count"], -1, "still asking")
        self.asked.go.set()
        self.until(app, lambda t: "testland:2" in t["marks"])

    def test_on_a_route(self):
        app = self.open(route=True, traffic=False)
        told = self.traffic(app)
        self.assertFalse(told["on"])
        self.assertEqual(self.kinds(told), ["accident", "roadwork", "roadwork"], "accidents first, then as one drives; not the one crossed")
        self.assertEqual(sorted(told["marks"]), sorted(i["id"] for i in told["route"]["items"]), "marked with the layer hidden too")
        self.assertEqual(told["route"]["words"], "")
        self.texts(app, "Accident and 2 more")
        # The keys: the start, the end, two ways, then their row, and these once it is opened
        app.press("Tab", "g", "g", *"jjjj", "Return", "j")
        told = self.until(app, lambda t: t["open"])
        self.assertEqual(told["open"]["kind"], "accident")
        app.press("j")
        self.until(app, lambda t: t["open"] and t["open"]["kind"] == "roadwork")
        app.press("S", "j")
        told = self.until(app, lambda t: not t["open"])
        self.assertEqual(self.where(app)["route"]["step"], 0, "and on to the steps")
        # By bike they don't matter
        app.press("m")
        self.until(app, lambda t: t["route"] is None and not t["marks"])

    def test_many(self):
        more = [traffic_service.message("roadwork", traffic_service.lines(traffic_service.WAY[20:35]), end=9e5, situationId=f"MORE-{n}") for n in range(5)]
        app = self.open(route=True, traffic=False, more=more)
        self.assertEqual((len(self.traffic(app)["route"]["items"]), self.traffic(app)["route"]["more"]), (8, 4))
        app.press("Tab", "g", "g", *"jjjj", "Return")
        self.texts(app, "4 more on the route")
        app.press(*["j"] * 5)
        self.until(app, lambda t: not t["open"])
        self.assertEqual(self.where(app)["route"]["step"], -1, "on the row that tells of the rest")
        app.press("Return")
        told = self.until(app, lambda t: t["route"]["more"] == 0 and t["open"])
        self.assertEqual(told["open"]["id"], told["route"]["items"][4]["id"], "the first of them")

    def test_given_as_a_routes_end(self):
        app = self.open()
        self.until(app, lambda t: t["count"] > 0)
        app.press("shift+r")
        app.call("maps", "trafficMark", "testland:2")
        app.until(lambda s: self.where(app)["route"] and self.where(app)["route"]["to"])
        self.assertTrue(self.where(app)["route"]["to"])
        self.assertIsNone(self.traffic(app)["open"])

    def test_a_click_on_its_road_is_that_point(self):
        """Not the middle of a road work kilometres long"""
        app = self.open()
        self.until(app, lambda t: t["count"] > 0)
        app.press("shift+r")
        app.call("maps", "trafficRoad", "testland:1", "60.18001", "24.93002")
        app.until(lambda s: self.where(app)["route"] and self.where(app)["route"]["to"])
        app.call("maps", "trafficMark", "testland:2")
        app.until(lambda s: self.routes)
        self.assertIn("60.18001", str(self.routes[0]))
        self.assertIn("24.93002", str(self.routes[0]))

    def test_one_that_does_not_answer(self):
        app = self.open(route=True, refuse={"jams": 503})
        told = self.until(app, lambda t: t["trouble"])
        self.assertEqual(self.kinds(told), ["accident", "roadwork"], "the other one's are there")
        self.assertTrue(told["route"]["words"])
        self.texts(app, told["route"]["words"])

    def test_where_none_covers(self):
        app = self.open(at=PARIS)
        told = self.until(app, lambda t: t["count"] == 0)
        self.assertEqual((self.asked, told["credits"], told["trouble"]), ([], [], ""))
        said = "Traffic information is shown only in Finland and Testland"
        self.assertNotIn(said, app.state()["texts"], "nothing until it is asked for")
        app.press("shift+t", "shift+t")
        self.texts(app, said)


if __name__ == "__main__":
    unittest.main()
