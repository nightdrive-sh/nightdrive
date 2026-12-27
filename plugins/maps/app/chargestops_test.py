#!/usr/bin/env python3
"""A charging stop's tile on Maps' map (#6060): opened by a click on its mark, accepted alone, changed to another charger from the menu
before and after that, removed, and closed; and what a taken charger is said to be. As chargeplan_test.py, whose window it is."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chargeplan_test as base  # noqa: E402


@unittest.skipUnless(base.appkeys.available(), "needs Quickshell (qs)")
class ChargeStops(unittest.TestCase):
    open, where, route, plan, has = (vars(base.ChargePlan)[n] for n in ("open", "where", "route", "plan", "has"))

    def tile(self, app):
        return self.route(app)["tile"]

    def click(self, app, at=None):
        """On a mark, as the page tells of it: the first one there is"""
        app.call("maps", "chargerMark", *(at or self.where(app)["chargers"]["marks"][0][1::-1]))
        app.until(lambda s: self.tile(app))
        return self.tile(app)

    def menu(self, app):
        """Change's rows, once they have come"""
        app.press("X")
        app.until(lambda s: any("kW · " in t and "Instead of" not in t for t in s["texts"]) and any(t.startswith("Instead of ") for t in s["texts"])
                  and "Finding other chargers…" not in s["texts"])

    def test_opened_accepted_changed_and_removed(self):
        app = self.open()
        (name, arrive, leave), = self.plan(app)["stops"]
        t = self.click(app)
        self.assertEqual((t["name"], t["arrive"], t["leave"], t["place"], t["ready"]), (name, arrive, leave, -1, True))
        self.assertIsNone(self.where(app)["place"], "no card in its stead")
        self.has(app, "On arrival")
        self.has(app, "Accept")
        app.press("Escape")
        self.assertIsNone(self.tile(app))
        self.assertTrue(self.route(app), "Esc closed the tile alone")

        self.click(app)
        app.press("n")
        app.until(lambda s: (self.route(app)["charge"] or {}).get("charging"))
        r = self.route(app)
        self.assertEqual((r["stops"], r["tile"], r["charge"]["there"][1]["to"]), ([name], None, leave))
        self.has(app, name + " added")
        app.press("ctrl+z")
        app.until(lambda s: self.route(app)["plan"] and self.route(app)["plan"]["stops"])
        self.assertEqual(self.route(app)["stops"], [])

        # Another in its place: proposed, and not on the route before it is accepted
        self.click(app)
        asked = len(self.routes)
        self.menu(app)
        self.assertEqual(len(self.routes), asked, "nothing is asked of the route service for the menu")
        app.press("Return")
        app.until(lambda s: self.tile(app) and self.tile(app)["name"] != name and self.tile(app)["ready"])
        other = self.tile(app)
        r = self.route(app)
        self.assertEqual((r["stops"], [s[0] for s in r["plan"]["stops"]]), ([], [other["name"]]))
        self.assertLessEqual(len(self.routes), asked + 1, "only the one picked")
        app.press("n")
        app.until(lambda s: (self.route(app)["charge"] or {}).get("charging"))
        self.assertEqual(self.route(app)["stops"], [other["name"]])

        # On the route it is changed there, and removed
        app.until(lambda s: self.where(app)["chargers"]["marks"])
        t = self.click(app)
        self.assertEqual((t["name"], t["place"], t["ready"]), (other["name"], 1, True))
        self.has(app, "Remove")
        self.menu(app)
        app.press("Return")
        app.until(lambda s: self.route(app)["stops"] and self.route(app)["stops"] != [other["name"]] and self.route(app)["charge"])
        self.assertEqual(len(self.route(app)["stops"]), 1)
        self.assertEqual(self.tile(app)["place"], 1, "its tile is the new one's")
        app.press("d")
        app.until(lambda s: self.route(app)["plan"])
        self.assertEqual((self.route(app)["stops"], self.tile(app)), ([], None))

    def pick(self, app):
        self.menu(app)
        app.press("Return")

    def test_when_the_route_changes_or_the_service_is_busy(self):
        app = self.open()
        (name, *_), = self.plan(app)["stops"]
        self.click(app)
        # The other one's way has been weighed for the plan already: forgotten, so that it is asked for
        files = sorted((app.home / ".cache/nightdrive/maps").glob("*.json"), key=lambda f: f.stat().st_mtime)
        lat = base.charge_service.AALTO[0]
        files[next(i for i, (_, asked, _) in enumerate(self.routes) if any(abs(p["lat"] - lat) < 1e-4 for p in asked["locations"][1:-1]))].unlink()
        self.routes.refuse = (429, {})
        self.pick(app)
        app.until(lambda s: any("is busy" in t for t in s["texts"]))
        self.assertEqual(self.plan(app)["stops"][0][0], name, "what was proposed before the pick, from the disk")
        self.routes.refuse = None

        # A pick is held to no others beside it only among the places it was made with
        app.until(lambda s: self.route(app)["plan"]["stops"])
        self.click(app)
        self.pick(app)
        app.until(lambda s: self.tile(app) and self.tile(app)["ready"] and self.tile(app)["name"] != name)
        other = self.tile(app)["name"]
        self.assertEqual(self.route(app)["plan"]["wish"]["most"], 1)
        app.call("maps", "back")
        app.until(lambda s: self.route(app)["plan"] and self.route(app)["plan"]["stops"])
        wish = self.route(app)["plan"]["wish"]
        self.assertEqual((len(wish["want"]), "most" in wish), (1, False))
        app.press("ctrl+z")
        app.until(lambda s: self.route(app)["plan"] and self.route(app)["plan"]["stops"] and not self.route(app)["stops"])

        # Changed on the route, then the route reversed: Undo gives the first one back
        self.assertEqual(self.route(app)["plan"]["stops"][0][0], other)
        app.press("N")
        app.until(lambda s: (self.route(app)["charge"] or {}).get("charging"))
        self.click(app)
        self.pick(app)
        app.until(lambda s: self.route(app)["stops"] and self.route(app)["stops"] != [other] and self.route(app)["charge"])
        app.press("Escape", "b", "ctrl+z")
        app.until(lambda s: self.route(app)["charge"])
        self.assertEqual(self.route(app)["stops"], [other])

        # The route given a place more while the picked one is being routed: it stays, and the user is told
        app.until(lambda s: self.route(app)["charge"])
        self.click(app)
        self.menu(app)
        self.routes.slow = 1.5
        app.ask({"keys": ["Return"], "quiet": 0, "width": 0})
        app.call("maps", "back")
        app.until(lambda s: "The route changed meanwhile. Choose the charger again" in s["texts"])
        self.assertEqual((self.route(app)["stops"][0], len(self.route(app)["stops"])), (other, 2))

    def test_a_place_of_the_users_beside_a_charger(self):
        app = self.open()
        self.plan(app)
        app.proc.kill()
        app.proc.wait()
        path = app.home / ".local/state/maps/place.json"
        kept = json.loads(path.read_text())
        lng, lat = base.charge_service.STOCKMANN[1], base.charge_service.STOCKMANN[0]
        kept["place"]["route"]["stops"] = [{"id": "", "name": "The shop", "glyph": "star", "kind": "", "lat": lat + 0.0002, "lng": lng}]
        path.write_text(json.dumps({**kept, "closed": False}))
        app.start()
        app.until(lambda s: ((self.route(app) or {}).get("plan") or {}).get("stops"))
        self.assertEqual((self.route(app)["stops"], self.click(app)["place"]), (["The shop"], -1))
        app.press("n")
        app.until(lambda s: (self.route(app)["charge"] or {}).get("charging"))
        t = self.click(app)
        self.assertEqual((t["name"], t["place"], t["state"]), ("The shop", 1, "free"))
        self.assertIn("Remove", app.state()["texts"])

    def test_a_taken_one_isnt_broken(self):
        app = self.open()
        self.plan(app)
        states = {f: e for f, e in self.asked.states.items()}
        for p in states:
            self.asked.states[p] = ["CHARGING", 60]
        app.proc.kill()
        app.proc.wait()
        for f in (app.home / ".cache/nightdrive/maps/chargers").glob("*states.json"):
            f.unlink()
        app.start()
        app.until(lambda s: (self.route(app) or {}).get("plan") and self.route(app)["plan"]["stops"])
        self.assertEqual(self.click(app)["state"], "taken")
        self.assertTrue(any("aken now, may be free when you get there" in t for t in app.state()["texts"]), app.state()["texts"])
        self.assertEqual(self.where(app)["chargers"]["marks"][0][3:5], ["taken", 0])


if __name__ == "__main__":
    unittest.main()
