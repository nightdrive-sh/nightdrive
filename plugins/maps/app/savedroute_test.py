#!/usr/bin/env python3
"""A route saved with a name in Maps' window (#6083): with its charging stop, closed, and opened again after a restart as it was; found in
the sidebar, ⌘K and the search; changed, renamed and removed with Undo; and what is otherwise since then told. As chargeplan_test.py,
whose window it is."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chargeplan_test as base  # noqa: E402


@unittest.skipUnless(base.appkeys.available(), "needs Quickshell (qs)")
class SavedRoute(unittest.TestCase):
    open, where, route, plan, has = (vars(base.ChargePlan)[n] for n in ("open", "where", "route", "plan", "has"))

    def files(self, app):
        return [json.loads(f.read_text()) for f in sorted((app.home / ".local/share/nightdrive/maps").glob("route-*.json"))]

    def saved(self, app):
        """An open route with its charging stop, saved as Trip"""
        self.plan(app)
        app.press("N")
        app.until(lambda s: (self.route(app)["charge"] or {}).get("charging"))
        app.press("f")
        self.has(app, "Save route")
        app.press("ctrl+a", *"Trip", "Return")
        app.until(lambda s: self.where(app)["routes"] == ["Trip"])
        app.until(lambda s: self.where(app)["saved"]["name"] == "Trip")

    def again(self, app):
        app.until(lambda s: (self.route(app) or {}).get("ways") and self.route(app)["charge"])
        return self.route(app)

    def test_saved_closed_and_opened_after_a_restart(self):
        app = self.open()
        self.saved(app)
        before = self.route(app)
        self.assertEqual(self.where(app)["saved"], {"key": self.files(app)[0]["key"], "name": "Trip", "altered": False, "news": []})
        app.press("Escape")
        self.assertIsNone(self.route(app))
        app.press("ctrl+q")
        app.proc.wait(30)
        settings = app.home / ".config/nightdrive/settings/maps.json"
        settings.write_text(json.dumps({**json.loads(settings.read_text()), "carStart": 90, "carWinterOn": True}))
        app.start()
        app.until(lambda s: "Trip" in [n["label"] for n in s["nav"]])
        nav = [n["label"] for n in app.state()["nav"]]
        app.press("Tab", *["j"] * (nav.index("Trip") + 1))
        self.assertIsNone(self.route(app), "going past it doesn't open it")
        app.press("Return")
        after = self.again(app)
        for k in ("from", "to", "stops", "marks", "mode", "index", "ways", "charge"):
            self.assertEqual(after[k], before[k], k)
        self.has(app, "Charge at the start 35 %, Winter off, as saved")
        self.assertEqual((self.where(app)["saved"]["altered"], self.where(app)["saved"]["news"]), (False, []))
        app.press("ctrl+z")
        app.until(lambda s: self.where(app)["saved"]["altered"])

        # It is still that one in a window opened again
        app.proc.kill()
        app.proc.wait()
        app.start()
        self.again(app)
        app.until(lambda s: self.where(app)["saved"]["name"] == "Trip")

    def test_changed_renamed_and_removed(self):
        app = self.open()
        self.saved(app)
        app.press("b")
        app.until(lambda s: self.where(app)["saved"]["altered"])
        self.has(app, "Trip  ·  changed")
        app.press("f", "ctrl+a", *"Back", "Return")
        app.until(lambda s: self.where(app)["routes"] == ["Back"] and not self.where(app)["saved"]["altered"])
        self.assertAlmostEqual(self.files(app)[0]["places"][0]["lat"], base.route_service.TO[0], 4)
        app.press("ctrl+z")
        app.until(lambda s: self.where(app)["routes"] == ["Trip"] and self.where(app)["saved"]["altered"])
        self.assertAlmostEqual(self.files(app)[0]["places"][0]["lat"], base.route_service.FROM[0], 4)

        # With no route open: its name alone, by the keys in the sidebar
        app.press("Escape")
        nav = [n["label"] for n in app.state()["nav"]]
        app.press("Tab", *["j"] * (nav.index("Trip") + 1), "r", "ctrl+a", *"Game", "Return")
        app.until(lambda s: self.where(app)["routes"] == ["Game"])
        self.assertEqual(len(self.files(app)[0]["places"]), 3)
        app.press("d")
        app.until(lambda s: self.where(app)["routes"] == [])
        app.press("ctrl+z")
        app.until(lambda s: self.where(app)["routes"] == ["Game"])

    def test_a_name_alone_leaves_the_rest(self):
        """An open route as it was saved is only renamed; one saved without a car isn't changed by there being one; and a route opened
        from elsewhere isn't saved by the panel of the one before it"""
        app = self.open()
        self.saved(app)
        d = self.files(app)[0]
        self.assertTrue(d["enough"])
        path = next((app.home / ".local/share/nightdrive/maps").glob("route-*.json"))
        path.write_text(json.dumps({**d, "start": None, "winter": None, "way": {"seconds": 60, "metres": 1}}))
        app.until(lambda s: self.where(app)["saved"]["news"])
        self.assertFalse(self.where(app)["saved"]["altered"])
        app.press("f", "ctrl+a", *"Named", "Return")
        app.until(lambda s: self.where(app)["routes"] == ["Named"])
        self.assertEqual({k: self.files(app)[0][k] for k in ("start", "way")}, {"start": None, "way": {"seconds": 60, "metres": 1}})

        app.press("b")
        app.until(lambda s: self.where(app)["saved"]["altered"])
        app.press("f")
        self.has(app, "Save changes to the route")
        app.call("maps", "trip", "Named")
        self.again(app)
        self.assertFalse(any(t == "Save changes to the route" for t in app.state()["texts"]))
        self.assertAlmostEqual(self.files(app)[0]["places"][0]["lat"], base.route_service.FROM[0], 4)

    def test_found_by_its_name(self):
        app = self.open()
        self.saved(app)
        app.press("Escape", "ctrl+k", *"tri", "Return")
        self.assertEqual(len(self.again(app)["stops"]), 1)
        app.press("Escape", "ctrl+f", *"trip")
        app.until(lambda s: self.where(app)["found"] == ["Trip"])
        app.press("Return")
        self.again(app)
        app.press("Escape")
        app.call("maps", "trip", "trip")
        self.again(app)
        app.call("maps", "trip", "nowhere")
        app.until(lambda s: "No saved route called nowhere" in s["texts"])
        # To somewhere else, it isn't that route
        app.press("Escape")
        app.call("maps", "way", *base.route_service.FROM, *base.route_service.TO, "car")
        self.again(app)
        self.assertEqual(self.where(app)["saved"]["name"], "")

    def test_what_has_changed_is_told(self):
        app = self.open()
        self.saved(app)
        name = self.route(app)["stops"][0]
        app.press("Escape", "ctrl+q")
        app.proc.wait(30)
        for p in self.asked.states:
            self.asked.states[p] = ["OUTOFORDER", 60]
        for f in (app.home / ".cache/nightdrive/maps/chargers").rglob("*states*.json"):
            f.unlink()
        path = next((app.home / ".local/share/nightdrive/maps").glob("route-*.json"))
        d = json.loads(path.read_text())
        path.write_text(json.dumps({**d, "way": {"seconds": 60, "metres": 5000}}))
        app.start()
        app.until(lambda s: self.where(app)["routes"] == ["Trip"])
        app.call("maps", "trip", "Trip")
        self.again(app)
        app.until(lambda s: len(self.where(app)["saved"]["news"]) == 2)
        self.has(app, "The way takes ")
        self.has(app, name + " is out of order")
        self.assertEqual((self.route(app)["stops"], self.where(app)["saved"]["altered"]), ([name], False), "told, not changed")


if __name__ == "__main__":
    unittest.main()
