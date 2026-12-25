"""The phone's places (placesapi.py, #5790): the real `places` in a throwaway home sets a circle, takes what the phone
watches and its crossings, and gives the list back; bad requests are refused before it runs, a place that isn't watched
is a 404, a failure a 500; the demo answers alike.

    .github/ci/check.py --test config/companion/lib/placesapi_test.py
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import placesapi  # noqa: E402


class RealTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home)
        env = mock.patch.dict(os.environ, {"HOME": self.home, "NIGHTDRIVE_PLACES_WIFI": "Den", "XDG_RUNTIME_DIR": self.home})
        env.start()
        self.addCleanup(env.stop)
        os.makedirs(os.path.join(self.home, ".config/nightdrive"))
        with open(os.path.join(self.home, ".config/nightdrive/places.json"), "w") as f:
            json.dump({"places": [{"name": "home", "wifi": ["Den"]}]}, f)
        self.api = placesapi.Places()

    def test_a_circle_then_away_and_home(self):
        now = int(time.time())
        event = lambda what, made: self.api.post(["event"], {"device": "p1", "place": "home", "event": what, "made": made})
        self.assertEqual(event("arrive", now)[0], 404, "no circle yet")
        code, got = self.api.post(["centre"], {"place": "home", "lat": -60.17, "lon": 24, "radius": 200})
        self.assertEqual((code, got["ok"], got["centre"]), (200, True, {"lat": -60.17, "lon": 24, "radius": 200}))
        self.assertEqual(self.api.get()[1]["places"], [{"place": "home", "centre": got["centre"]}])
        self.assertEqual(self.api.post(["watch"], {"device": "p1", "name": "iPhone", "places": [{"place": "home", "here": True}]}),
                         (200, {"ok": True, "watching": ["home"]}))
        self.assertEqual(event("leave", now - 3600)[0:2], (200, {"ok": True, "place": "home", "event": "leave", "told": False}),
                         "before it began to watch")
        self.assertEqual(self.api.post(["centre"], {"place": "home", "centre": None})[1]["centre"], None)
        self.assertEqual(event("leave", now + 1)[0], 404)

    def test_an_address_stays_here(self):
        circle = {"lat": 60.1, "lon": 24.9, "radius": 150}
        with open(os.path.join(self.home, ".config/nightdrive/places.json"), "w") as f:
            json.dump({"places": [{"name": "home", "wifi": [], "centre": {**circle, "address": "Testikatu 1"}}]}, f)
        self.assertEqual(self.api.get()[1]["places"], [{"place": "home", "centre": circle}])
        self.assertEqual(self.api.post(["centre"], {"place": "home", **circle, "radius": 300})[1]["centre"], {**circle, "radius": 300})
        with open(os.path.join(self.home, ".config/nightdrive/places.json")) as f:
            self.assertEqual(json.load(f)["places"][0]["centre"]["address"], "Testikatu 1", "kept with another radius")

    def test_a_crossing_nobody_heard_is_tried_again(self):
        self.api.post(["centre"], {"place": "home", "lat": 60, "lon": 24})
        event = {"device": "p1", "place": "home", "event": "arrive", "made": int(time.time())}
        self.assertEqual(self.api.post(["event"], event)[0], 500, "no signal bus here")

    def test_refused_by_places(self):
        for parts, body in ((["event"], {}), (["watch"], {"device": "p1"}), (["watch"], None),
                            (["centre"], {"place": "home", "lat": 91, "lon": 0})):
            code, answer = self.api.post(parts, body)
            self.assertEqual(code, 400, (parts, body, answer))
            self.assertTrue(answer["error"])


class RequestTest(unittest.TestCase):
    def test_refused_before_places_runs(self):
        api = placesapi.Places(run=lambda *a: self.fail("ran"))
        for parts, body, code in ((["centre"], {"lat": 1, "lon": 2}, 400), (["centre"], {"place": "--json", "lat": 1, "lon": 2}, 400),
                                  (["centre"], {"place": "home"}, 400), (["centre"], {"place": "home", "lat": "1", "lon": 2}, 400),
                                  (["centre"], {"place": "home", "lat": True, "lon": 2}, 400),
                                  (["centre"], {"place": "home", "lat": int("9" * 400), "lon": 2}, 400), ([], {}, 404), (["hub"], {}, 404)):
            self.assertEqual(api.post(parts, body)[0], code, (parts, body))

    def test_its_own_failure_is_tried_again(self):
        for run in (lambda *a: (1, "", ""), lambda *a: (2, "", "usage"), lambda *a: (3, "", "the signal bus isn't up"),
                    lambda *a: (1, "", "Traceback (most recent call last):\n  …\nKeyError: 'x'"), lambda *a: (0, "not JSON", ""),
                    mock.Mock(side_effect=OSError("no"))):
            self.assertEqual(placesapi.Places(run=run).post(["event"], {})[0], 500)

    def test_demo(self):
        with mock.patch("builtins.print"):
            demo = placesapi.Demo()
            event = {"device": "p1", "place": "work", "event": "arrive", "made": 1}
            self.assertEqual(demo.post(["event"], event)[0], 404)
            self.assertTrue(demo.post(["centre"], {"place": "work", "lat": 1, "lon": 2})[1]["ok"])
            self.assertTrue(demo.post(["event"], event)[1]["told"])
            self.assertEqual([p["centre"]["radius"] for p in demo.get()[1]["places"]], [150, 150])


if __name__ == "__main__":
    unittest.main()
