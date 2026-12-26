#!/usr/bin/env python3
"""The sidebar's lists in Maps (#6065): a long one folds under a More… row, the keys pass over it and open it, and a favourite goes to
its own place with ⌥↑ ⌥↓, which stays after a restart. Offscreen and without QtWebEngine; the places are made up. Dragging: favdrag_test.py."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import favstore  # noqa: E402

AT = "2026-12-01T12:00:%02d.000+00:00"
FAVOURITES = ["F%02d" % i for i in range(1, 31)]
RECENTS = ["Oulu", "Turku", "Vaasa", "Lahti", "Pori", "Kotka", "Kuopio", "Joensuu"]
NONE = ["Add home address", "Add work address"]


def place(name, lat, lng):
    return {"id": "", "name": name, "kind": "City", "glyph": "map", "lat": lat, "lng": lng, "address": ["Finland"], "brief": "Finland", "zoom": 11}


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class SideRows(unittest.TestCase):
    def open(self, favourites=FAVOURITES, recents=RECENTS):
        def fill(home, env):
            state, data, settings = home / ".local/state/maps", home / ".local/share/nightdrive/maps", home / ".config/nightdrive/settings"
            for d in (state, data, settings):
                d.mkdir(parents=True, exist_ok=True)
            (settings / "maps.json").write_text('{"homeAsked": true}')      # address_test.py's
            for i, n in enumerate(favourites):
                p = place(n, 60 + i / 100, 25)
                key = favstore.key_of(p)
                (data / (key + ".json")).write_text(favstore.dump({**p, "key": key, "note": "", "created": AT % i, "updated": AT % i}))
            (state / "recents.json").write_text(json.dumps([place(n, 61 + i / 10, 24) for i, n in enumerate(recents)]))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "MAPS_NOMINATIM": "http://127.0.0.1:9", "MAPS_PHOTON": "http://127.0.0.1:9"},
                          stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        first = favourites[0] if favourites else "Oulu"
        app.until(lambda s: first in [n["label"] for n in s["nav"]] and self.where(app).get("zoom"))
        return app

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def nav(self, app):
        return [n["label"] for n in app.state()["nav"]]

    def on(self, app):
        """The row the keys are on"""
        return [n["label"] for n in app.state()["nav"] if n["selected"]]

    def place(self, app):
        return (self.where(app)["place"] or {}).get("name")

    def test_long_lists_fold(self):
        app = self.open()
        folded = [*NONE, *FAVOURITES[:8], "More…", *RECENTS[:5], "More…"]
        self.assertEqual(self.nav(app), folded)
        app.press("Tab", "3", *["j"] * 7)
        self.assertEqual((self.on(app), self.place(app)), (["F08"], "F08"))
        app.press("j")
        self.assertEqual((self.on(app), self.place(app)), (["More…"], "F08"), "only passed over")
        app.press("d")
        self.assertEqual(self.nav(app), folded, "nothing to remove there")
        app.press("j")
        self.assertEqual(self.on(app), ["Oulu"], "past it to Recents")
        app.press("k", "Return")
        self.assertEqual(self.nav(app), [*NONE, *FAVOURITES, "Show fewer", *RECENTS[:5], "More…"])
        self.assertEqual(self.on(app), ["F09"], "on to the first of the rest")
        app.press("G")
        self.assertEqual(self.on(app), ["More…"])
        app.press("Return")
        self.assertEqual((self.nav(app)[-4:], self.on(app)), ([*RECENTS[5:], "Show fewer"], ["Kotka"]))
        app.press("G", "Return")
        self.assertEqual((self.nav(app)[-3:], self.on(app)), (["Pori", "Kotka", "More…"], ["More…"]), "with the one whose card is open")

    def test_more_gone_from_under_the_keys(self):
        app = self.open(FAVOURITES[:9])
        app.press("Tab", "9", "j", "j")
        self.assertEqual(self.on(app), ["More…"])
        gone = next(f for f in (app.home / ".local/share/nightdrive/maps").glob("*.json") if json.loads(f.read_text())["name"] == "F01")
        gone.unlink()                   # as a sync does
        app.until(lambda s: "More…" not in [n["label"] for n in s["nav"]][:11])
        self.assertEqual(self.on(app), ["F08"])
        app.press("Return")
        self.assertNotIn("TypeError", app.output())

    def test_short_lists_dont(self):
        app = self.open(FAVOURITES[:8], RECENTS[:5])
        self.assertEqual(self.nav(app), [*NONE, *FAVOURITES[:8], *RECENTS[:5]])

    def test_one_of_the_rest_picked_elsewhere_shows(self):
        app = self.open()
        app.press("ctrl+k", *"f25", "Return")
        self.assertEqual((self.nav(app)[8:12], self.on(app)), (["F07", "F08", "F25", "More…"], ["F25"]))
        app.press("Tab", "k")
        self.assertEqual((self.nav(app)[8:11], self.on(app)), (["F07", "F08", "More…"], ["F08"]))

    def test_moved_by_the_keys_and_kept(self):
        app = self.open()
        app.press("Tab", "5", "alt+Up", "alt+Up")
        self.assertEqual((self.nav(app)[:6], self.on(app)), ([*NONE, "F03", "F01", "F02", "F04"], ["F03"]))
        app.press("alt+Up")
        self.assertEqual(self.nav(app)[:4], [*NONE, "F03", "F01"], "not over Home and Work")
        app.press(*["j"] * 7)
        self.assertEqual(self.on(app), ["F08"])
        app.press("alt+Down")
        want = ["F03", "F01", "F02", "F04", "F05", "F06", "F07", "F09", "F08", *FAVOURITES[9:]]
        self.assertEqual((self.nav(app)[2:33], self.on(app)), ([*want, "Show fewer"], ["F08"]), "into the rest, which show then")
        self.assertEqual(self.where(app)["favourites"], want)
        app.press("ctrl+q")
        app.proc.wait(20)
        app.start()
        app.until(lambda s: "F03" in [n["label"] for n in s["nav"]])
        self.assertEqual(self.where(app)["favourites"], want)
        self.assertEqual(self.nav(app)[2:5], ["F03", "F01", "F02"])

    def test_as_a_routes_end(self):
        app = self.open()
        app.press("n")
        self.assertEqual(self.nav(app)[:11], [*FAVOURITES[:10], "More…"], "no Home without an address")
        app.press("Tab", "G", "g", "g", *["j"] * 10, "Return")
        self.assertIn("Show fewer", self.nav(app))
        self.assertEqual(self.on(app), ["F11"])
        app.press("Return")
        self.assertIn("F11", json.dumps(self.where(app)["route"]))


if __name__ == "__main__":
    unittest.main()
