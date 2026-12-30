#!/usr/bin/env python3
"""A stop suggested on the open route on the page (#6115), in a headless Chromium (webmaps_drive.py): Cafe gives one at once, changed, put on the route and undone, and it goes
along to the maps app; why there is none; where to charge when the charge doesn't last, and a cafe that goes along with that stop; and with the computer off it is said.
The places are made up; the services are stand-ins (route_service.py, tile_service.py, charge_service.py), whose way across Helsinki is as long again for each stop."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../../../plugins/maps/lib")]
import charge_service  # noqa: E402
import mapsview  # noqa: E402
import mapsview_demo  # noqa: E402
import route_service  # noqa: E402
import tile_service  # noqa: E402
from mapssuggest_test import CAFES, CAR  # noqa: E402
from webmaps_drive import App, MapsPage  # noqa: E402

COMMON = r"""
const card = words => until(`!document.querySelector(".mv-card").hidden && ${words}.test(document.querySelector(".mv-card").textContent)`, 20000);
const found = () => until(`!!document.querySelector(".mw-place") && !/Finding a route/.test(document.querySelector(".mv-card").textContent)`, 20000);
const names = () => ev(`[...document.querySelectorAll(".mw-go > span")].map(s => s.firstChild.textContent).join(", ")`);
const toasted = re => until(`${re}.test(document.querySelector(".toast")?.textContent || "")`, 20000);
const idea = (what, i) => click(`.mv-card [data-idea="${what}"]${i === undefined ? "" : `[data-i="${i}"]`}`);
const press = id => click(`.mv-card [data-idea="kind"][data-id="${id}"]`);
const watch = () => ev(`import("/maps/map.js").then(({ maps }) => { window.given = {}; for (const k of ["services", "service", "chargers", "charger"]) { const was = maps[k]; maps[k] = g => { window.given[k] = g; was(g); }; } })`);
const given = () => ev(`JSON.stringify(window.given || {})`).then(JSON.parse);
await open(); await click('[data-tile="maps"]'); await until(`document.querySelectorAll(".mv-map .mark").length >= 2`, 20000); await watch();
await click('.maps .af-rows [data-route="0"]');
await card("/Across/"); await found();
"""

CAFE = COMMON + r"""
out.buttons = await text(".ms-kinds");
out.high = await ev(`Math.min(...[...document.querySelectorAll(".ms-kinds .pill")].map(b => b.getBoundingClientRect().height))`);
await press("cafe");
out.looking = await ev(`/Looking for a cafe/.test(document.querySelector(".mv-card").textContent)`);
await card("/Corner/");
out.words = await text(".mv-card");
out.drawn = await given();
await shot("cafe");
await idea("change");
out.rows = await text(".ms-others");
await shot("cafe-others");
await idea("pick", 0);
await card("/Second/");
await until(`!document.querySelector('[data-idea="accept"]').disabled`);
out.second = await text(".mv-card");
await idea("earlier");
out.earlier = await toasted(/No cafes found earlier/);
out.stays = await card("/Second/");
// The other one tapped on the map
await ev(`import("/mapswayview.js").then(V => V.marked({ service: "N1" }))`);
out.tapped = await card("/Corner/");
await until(`!document.querySelector('[data-idea="accept"]').disabled`);
await idea("details");
out.details = await card("/Testikahvila|Add stop/");
await click('.mv-card [data-do="close"]');
out.back = await card("/Accept/");
await idea("accept");
out.added = await toasted(/Corner added as stop B/);
await found();
out.names = await names();
out.cleared = (await given()).service;
await click('.mv-card [data-do="directions"]');
out.links = await ev(`[...document.querySelectorAll(".mv-app")].map(a => a.href).join(" ")`);
await ev(`(() => { const s = document.querySelector(".scrim"); s.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true })); s.click(); return !document.querySelector(".scrim"); })()`);
await click(".toast-act");
await until(`document.querySelectorAll(".mw-place").length === 2`);
await found();
out.undone = await names();

await press("food");
out.none = await card("/No restaurants found near the route/");
await press("cafe");
await card("/Corner/");
await idea("close");
out.closed = await ev(`!/No restaurants/.test(document.querySelector(".mv-card").textContent) && !!document.querySelector(".mw-place")`);
// The computer goes off with the route open; and a route the device found itself
await ev(`fetch("/test/off")`);
await press("cafe");
out.off = await card("/Suggesting a stop needs your computer, which doesn't answer/");
await shot("off");
await ev(`fetch("/test/on")`);
await ev(`import("/mapsway.js").then(W => { W.now().by = "device"; })`);
await press("food");
out.device = await card("/ask for the route again/");
// On foot there is nothing to charge
await click('[data-way="mode"][data-mode="foot"]');
await card("/changed/"); await found();
out.foot = await text(".ms-kinds");
"""

CHARGE = COMMON + r"""
out.needs = await card("/Requires charging/");
await press("charge");
await card("/On arrival[^]*Leaving/");
out.words = await text(".mv-card");
const name = await text(".mv-card h3");
out.drawn = await given();
await shot("charge");
await idea("change");
await until(`!!document.querySelector(".ms-others, .mv-card .mw-said") && !/Finding other/.test(document.querySelector(".mv-card").textContent)`, 20000);
out.others = await ev(`document.querySelectorAll(".ms-others .mw-jam").length`);
if (out.others) {
  await idea("pick", 0);
  await until(`!document.querySelector('[data-idea="accept"]').disabled`, 20000);
  out.changed = await text(".mv-card h3") !== name || await toasted(/as before/);
}
await idea("accept");
await toasted(/added/); await found();
out.stops = await ev(`import("/mapsway.js").then(W => JSON.stringify(W.stops().map(p => [p.planned, p.charge.to > 0, !!p.near])))`).then(JSON.parse);
await click(".toast-act");
await until(`document.querySelectorAll(".mw-place").length === 2`); await found();
// A cafe by the charger: it goes along with that stop, which goes on the route with it
await press("cafe");
await card("/Charging .* at .*cafe\\s.*away/");
out.beside = await text(".mv-card");
await shot("cafe-by-charger");
await idea("accept");
out.with = await toasted(/added, with/);
await found();
out.near = await ev(`import("/mapsway.js").then(W => JSON.stringify(W.stops().map(p => [p.planned, p.charge.to > 0, p.near?.what, p.near?.glyph])))`).then(JSON.parse);
out.row = await text(".mw-places");
"""

# The demo's made-up country: a way that takes two stops to charge at
LONG = COMMON.replace('data-route="0"', 'data-route="1"').replace("/Across/", "/North/") + r"""
const way = what => ev(`import("/mapsway.js").then(W => JSON.stringify(${what}))`).then(JSON.parse);
const free = () => until(`!!document.querySelector('[data-idea="accept"]:not([disabled])')`, 20000);
await press("charge");
await card("/Stop 1 of 2/");
out.first = await text(".mv-card h3");
out.ends = await ev(`document.querySelector('[data-idea="earlier"]').disabled && !document.querySelector('[data-idea="later"]').disabled`);
await idea("later");
out.second = await card("/Stop 2 of 2/");
await idea("earlier");
await card("/Stop 1 of 2/");
await idea("change");
await until(`document.querySelectorAll(".ms-others .mw-jam").length === 3`);
await shot("charge-others");
// Closed before it is known whether the picked one does: it isn't kept. Both taps at once, or on a slow machine it is known between them
await ev(`for (const s of ['[data-idea="pick"][data-i="1"]', '[data-idea="close"]']) document.querySelector(".mv-card " + s).click()`);
await press("charge");
await card("/Stop 1 of 2/");
out.unpicked = await text(".mv-card h3") === out.first;
out.credit = await ev(`/Fintraffic/.test([...document.querySelectorAll(".mv-credits > span:not([hidden])")].map(e => e.textContent).join(" "))`);
await idea("change");
await until(`document.querySelectorAll(".ms-others .mw-jam").length === 3`);
await idea("pick", 1);
await free();
out.changed = await text(".mv-card h3");
out.still = await card("/Stop 1 of 2/");
await idea("accept");
await toasted(/added/); await found();
out.one = await way("W.stops().map(p => p.name)");
await press("charge");
await card("/Accept/");
out.left = [await text(".mv-card h3"), await ev(`!!document.querySelector(".ms-all")`)];
await idea("accept");
await until(`document.querySelectorAll(".mw-place").length === 4`); await found();
out.two = await way("W.stops().map(p => [p.name, p.charge.to])");
await click(".toast-act");
await until(`document.querySelectorAll(".mw-place").length === 3`); await found();
await click('.mw-place[data-at="1"] .mw-x');
await until(`document.querySelectorAll(".mw-place").length === 2`); await found();
await press("charge");
await card("/Accept all 2/");
await shot("charge");
await idea("all");
out.all = await toasted(/2 charging stops added/);
await found();
out.both = await way("W.stops().map(p => p.planned)");
// Too little charge at those: more is enough, and no stop more
await ev(`import("/mapsway.js").then(W => W.order(W.now().places.map(p => p.charge ? { ...p, charge: { ...p.charge, to: 30 } } : p)))`);
await card("/Requires charging/"); await found();
await press("charge");
out.raise = await card("/Enough with more charge at your stops/");
out.sight = await ev(`(() => { const p = document.querySelector(".ms-kinds + p").getBoundingClientRect(); return p.top > 0 && p.bottom <= innerHeight; })()`);
await shot("raise");
await idea("all");
out.raised = await toasted(/Charging updated/);
await found();
out.to = await way("W.stops().map(p => p.charge.to)");
// The same places asked for again, as an Undo does: what is open goes with the way it was for
await press("food");
out.open = await card("/Accept/");
await ev(`import("/mapsway.js").then(W => W.ask())`);
out.asked = await until(`!!document.querySelector(".mw-place")`);
await found();
// Another charge at a stop, or the route turned: what is open goes, as it was for the route before
await press("food");
await card("/Accept/");
await ev(`import("/mapsway.js").then(W => W.reverse())`);
out.gone = await until(`!!document.querySelector(".mw-place")`);
"""


class Suggested(MapsPage):
    def begin(self, **settings):
        ways, self.routes = route_service.start(self)
        points, self.points = charge_service.start(self)
        tiles, self.tiles = tile_service.start(self)
        self.tiles.places = CAFES
        # Without the charger at the very start, where one doesn't eat
        self.points.locations = [f for f in self.points.locations if abs(f["geometry"]["coordinates"][1] - charge_service.STOCKMANN[0]) > 0.001]
        os.environ.update(MAPS_VALHALLA=ways, MAPS_AFIR=points, MAPS_TILES=tiles, MAPS_NOMINATIM=tiles)      # MapsPage's patch puts them back
        if settings:
            path = self.home / ".config/nightdrive/settings/maps.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(settings))
        ends = [{"id": "", "name": name, "kind": "", "glyph": "map-pin", "lat": at[0], "lng": at[1]} for name, at in (("Station", route_service.FROM), ("Stadium", route_service.TO))]
        mapsview.run("save", given={"name": "Across", "mode": "car", "places": ends}, command=mapsview.ROUTES)

    def test_a_cafe(self):
        self.begin()
        self.steps = CAFE
        s, _ = self.drive(390, 844)
        App.off = False
        self.assertEqual([], s["errors"])
        for k in ("looking", "earlier", "stays", "tapped", "details", "back", "added", "none", "closed", "off", "device"):
            self.assertTrue(s[k], (k, s))
        self.assertEqual(("ChargeFoodCafe", "FoodCafe"), tuple("".join(c for c in s[k] if c.isascii() and c.isalpha()) for k in ("buttons", "foot")))
        self.assertGreaterEqual(s["high"], 44)
        for words in ("Open 24 hours", "From the start", "Extra time", "Accept", "Change", "Earlier", "Later"):
            self.assertIn(words, s["words"])
        self.assertEqual(("Corner", 2, None), (s["drawn"]["service"][3], len(s["drawn"]["services"]["marks"]), s["drawn"].get("charger")))
        self.assertIn("Second", s["rows"])
        self.assertIn("Opening hours unknown", s["second"])
        self.assertEqual(("Station, Corner, Stadium", None, "Station, Stadium"), (s["names"], s["cleared"], s["undone"]))
        self.assertIn("waypoint", s["links"])

    def test_where_to_charge_and_a_cafe_beside(self):
        self.begin(car={k: CAR[k] for k in ("name", "usable", "use", "plug", "dc", "ac")}, carStart=35, carLeastStop=5)
        self.steps = CHARGE
        s, _ = self.drive(1100, 800)
        self.assertEqual([], s["errors"])
        for k in ("needs", "with"):
            self.assertTrue(s[k], (k, s))
        self.assertTrue(s.get("changed", True), s)
        self.assertTrue(s["drawn"]["charger"])
        self.assertEqual([[True, True, False]], s["stops"])
        self.assertIn("Extra timeNone", s["beside"])
        self.assertEqual([[True, True, "cafe", "coffee"]], s["near"])
        self.assertIn("Corner", s["row"])

    def test_a_long_way(self):
        self.begin()
        App.state.maps = demo = mapsview_demo.Demo()
        end = {"id": "", "kind": "", "glyph": "map-pin"}
        demo.post(["saveroute"], {"name": "North", "mode": "car", "places": [{**end, "name": "Helsinki", "lat": 60.17, "lng": 24.94}, {**end, "name": "Rovaniemi", "lat": 66.5, "lng": 25.72}]})
        self.steps = LONG
        s, _ = self.drive(390, 844)
        self.assertEqual([], s["errors"])
        for k in ("ends", "second", "still", "all", "gone", "unpicked", "credit", "raise", "raised", "asked", "open", "sight"):
            self.assertTrue(s[k], (k, s))
        self.assertNotEqual(s["first"], s["changed"])
        self.assertEqual(1, len(s["one"]))
        self.assertFalse(s["left"][1], "one is left of the plan")
        self.assertEqual(2, len(s["two"]))
        self.assertEqual([True, True], s["both"])
        self.assertEqual([80, 80], s["to"])


if __name__ == "__main__":
    unittest.main()
