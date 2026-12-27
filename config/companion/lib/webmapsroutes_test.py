#!/usr/bin/env python3
"""The routes saved in Maps on the page (#6083): listed as the computer has them, found by their names, a card with the places in order, and
links that hand the route with its stops to Apple Maps or Google Maps, from where the phone is; also with the computer off. In a
headless Chromium (webmaps_drive.py); the places are made up."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mapsview  # noqa: E402
from webmaps_drive import MapsPage  # noqa: E402

STEPS = r"""
await open();
await click('[data-tile="maps"]');
out.listed = await until(`document.querySelectorAll(".maps .af-rows [data-route]").length === 2`, 20000);
await until(`document.querySelectorAll(".mv-map .mark").length === 2`, 20000);
await click('.maps .af-rows [data-route="0"]');
out.card = await until(`/Cottage/.test(document.querySelector(".mv-card h3")?.textContent || "") && !document.querySelector(".mv-card").hidden`);
out.words = await text(".mv-card");
out.letters = await ev(`document.querySelectorAll(".mv-map .letter").length`);        // drawn, not written
await sleep(700);
await shot("route");
await click('.mv-card [data-do="directions"]');
out.links = JSON.parse(await ev(`JSON.stringify([...document.querySelectorAll(".mv-app")].map(a => a.href))`));
await ev(`addEventListener("click", e => { if (e.target.closest("a")) e.preventDefault(); }, true); document.querySelector('.mv-app[data-app-key="apple"]').click()`);
out.chosen = await until(`/apple.*waypoint/.test(document.querySelector(".mv-acts a.main")?.href || "")`);
await click('.mv-card [data-do="close"]');
out.closed = await until(`document.querySelector(".mv-card").hidden && !document.querySelector(".mv-map .letter")`);
await ev(`fetch("/test/off")`);
await open();
await click('[data-tile="maps"]');
await until(`!!document.querySelector(".maps .af-rows [data-route]")`);
await type("walk");
out.found = await until(`!!document.querySelector('.mv-found [data-route="1"]')`);
await click('.mv-found [data-route="1"]');
out.away = await until(`/On foot/.test(document.querySelector(".mv-card")?.textContent || "")`);
"""


def place(name, lat, lng, **more):
    return {"id": "", "name": name, "kind": "", "glyph": "map-pin", "lat": lat, "lng": lng, **more}


class Routes(MapsPage):
    steps = STEPS

    def test_a_phone_and_a_wide_window(self):
        for r in ({"name": "Cottage <b>", "mode": "car", "places": [place("Home", 60.18, 24.95), place("Example Charging", 60.5, 25.1, charge={"to": 70, "kw": 150}),
                                                                place("Shop", 60.8, 25.2), place("Cottage", 61.1, 25.3)]},
                  {"name": "Evening walk", "mode": "foot", "places": [place("Home", 60.18, 24.95), place("Park", 60.19, 24.96)]}):
            mapsview.run("save", given=r, command=mapsview.ROUTES)
        for size in ((390, 780), (1100, 760)):
            with self.subTest(size):
                s, _ = self.drive(*size)
                self.assertEqual([], s["errors"])
                self.assertTrue(all(s[k] for k in ("listed", "card", "chosen", "closed", "found", "away")), s)
                for words in ("Cottage <b>", "By car · 2 stops", "Charge to 70 %", "Shop"):
                    self.assertIn(words, s["words"])
                self.assertEqual(4, s["letters"], "each place has its letter on the map")
                self.assertEqual(["https://maps.apple.com/directions?destination=61.100000,25.300000&waypoint=60.500000,25.100000&waypoint=60.800000,25.200000&mode=driving",
                                  "https://www.google.com/maps/dir/?api=1&destination=61.100000%2C25.300000&waypoints=60.500000%2C25.100000%7C60.800000%2C25.200000&travelmode=driving"], s["links"])
            self.httpd.RequestHandlerClass.off = False


if __name__ == "__main__":
    unittest.main()
