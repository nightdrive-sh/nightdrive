#!/usr/bin/env python3
"""Whose data the map shows, behind the © button of Maps' window (#6132, MapFoot.qml): open at first, folded after five seconds or as the map is
moved, open again for a moment with a new source, and until closed when the user opens it. Offscreen and without QtWebEngine."""
import json
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import route_service  # noqa: E402

AT = {"view": {"lat": 60.178, "lng": 24.935, "zoom": 13}, "shade": ""}


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Credit(unittest.TestCase):
    def setUp(self):
        ways, _ = route_service.start(self)

        def fill(home, _):
            state, conf = home / ".local/state/maps", home / ".config/nightdrive/settings"
            for d in (state, conf):
                d.mkdir(parents=True, exist_ok=True)
            (conf / "maps.json").write_text('{"homeAsked": true}')
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": AT, "place": AT, "at": 1}))
        self.app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TESTS": "1", "MAPS_TRAFFIC": "", "MAPS_VALHALLA": ways, "MAPS_NOMINATIM": ways,
                                                              "MAPS_PHOTON": "http://127.0.0.1:9"}, stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(self.app.close)
        self.app.until(lambda s: self.where().get("zoom"))

    def where(self):
        return json.loads(self.app.call("maps", "where"))

    def credits(self):
        return self.where()["credits"]

    def until(self, is_open):
        self.app.until(lambda s: self.credits()["open"] == is_open)
        self.assertEqual(is_open, self.credits()["open"])

    def test_open_and_folded(self):
        self.assertTrue(self.credits()["open"], "seen without a click")
        self.assertEqual(1, self.credits()["lines"])
        self.until(False)
        room = self.credits()["room"]
        # The user's own stays, but for a move
        self.app.call("maps", "creditsPress")
        time.sleep(5.5)
        self.assertTrue(self.credits()["open"])
        self.app.call("maps", "handMove", "60.178", "24.935")
        self.assertTrue(self.credits()["open"], "a word of where the map is isn't a move")
        self.app.call("maps", "handMove", "60.178", "24.99")
        self.assertFalse(self.credits()["open"])
        self.app.call("maps", "creditsPress")
        self.app.press("+")
        self.until(False)
        # A route's come for a moment, over the map's own
        self.app.call("maps", "way", *route_service.FROM, *route_service.TO, "car")
        self.until(True)
        self.assertEqual(2, self.credits()["lines"])
        self.assertGreaterEqual(self.credits()["room"], room, "what is at the foot makes way")
        self.until(False)
        self.assertEqual(room, self.credits()["room"])

    def test_not_while_the_sidebar_is_over_the_map(self):
        self.app.resize(600)
        self.app.press("Tab")
        time.sleep(6)
        self.assertTrue(self.credits()["open"], "it hasn't been seen yet")
        self.app.press("Tab")
        self.until(False)


if __name__ == "__main__":
    unittest.main()
