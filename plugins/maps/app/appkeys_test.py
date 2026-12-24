#!/usr/bin/env python3
"""The shared keys in Maps' window (kit/appkeys_case.py, #5667), and its own, which move the map (MapMath.js). Offscreen and
without QtWebEngine (#5930): the view is worked out in the app, so it moves without the page that draws it."""
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

START = {"lat": 60.17, "lng": 24.94, "zoom": 12}


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Maps(appkeys_case.Case):
    APP, FOLDER = "maps", "plugins/maps/app"
    PLACES = {"map": [], "sidebar": ["Tab"], "narrow map": [], "narrow sidebar": ["Tab"]}
    ENV = {"QS_WEBENGINE": ""}

    @classmethod
    def fill(cls, home, env):
        state = home / ".local/state/maps"
        state.mkdir(parents=True, exist_ok=True)
        at = {"view": START, "page": 1, "shade": ""}
        (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": at, "place": at, "at": 1}))

    def ready(self, s):
        return len(s["nav"]) == 3

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def moved(self, app, *keys):
        """What the keys did to the view: px right, px down, zoom steps"""
        a = self.where(app)
        app.press(*keys)
        b = self.where(app)
        size = 512 * 2 ** a["zoom"]
        y = lambda v: math.asinh(math.tan(math.radians(v["lat"]))) / (2 * math.pi) * size      # noqa: E731
        return round((b["lng"] - a["lng"]) / 360 * size), round(y(a) - y(b)), round(b["zoom"] - a["zoom"], 3)

    def test_the_map_opens_where_it_was_and_moves(self):
        app = self.fresh()
        at = self.where(app)
        self.assertEqual({k: at[k] for k in START}, START)
        for keys, did in ((["Right"], (90, 0, 0)), (["Left"], (-90, 0, 0)), (["Down"], (0, 90, 0)), (["k"], (0, -90, 0)),
                          (["="], (0, 0, 1)), (["-"], (0, 0, -1)), (["Right", "Right", "Up"], (180, -90, 0))):
            self.assertEqual(self.moved(app, *keys), did, keys)
        away = self.where(app)
        app.press("0")
        self.assertAlmostEqual(self.where(app)["lng"], START["lng"], 6)
        app.press("0")                      # and back
        self.assertAlmostEqual(self.where(app)["lng"], away["lng"], 6)

    def test_a_first_start_is_at_the_time_zones_city(self):
        # Asia/Kolkata: a browser calls it Asia/Calcutta, which zone.tab doesn't have
        with appkeys.App(self.FOLDER, env={**self.ENV, "TZ": "Asia/Kolkata"}) as app:
            app.until(lambda s: self.where(app).get("zoom"))
            at = self.where(app)
            self.assertEqual((round(at["lat"], 1), round(at["lng"], 1), at["zoom"]), (22.5, 88.4, 10))

    def test_the_ends(self):
        app = self.fresh()
        app.press(*["-"] * 14)
        self.assertEqual(self.where(app)["zoom"], 1.5)
        app.press(*["Up"] * 12)
        self.assertLessEqual(self.where(app)["lat"], 85.06)
        app.press(*["="] * 21)
        self.assertEqual(self.where(app)["zoom"], 20)

    def test_light_and_the_sidebars_keys(self):
        app = self.fresh()
        self.assertFalse(self.where(app)["light"])
        app.press("t")
        self.assertTrue(self.where(app)["light"])
        app.press("t")
        self.assertFalse(self.where(app)["light"])
        app.press("Tab")
        self.assertEqual(self.moved(app, "Down", "j", "="), (0, 0, 0), "in the sidebar the keys are its own")


if __name__ == "__main__":
    appkeys_case.main()
