#!/usr/bin/env python3
"""A route on the page (#6114), in a headless Chromium (webmaps_drive.py): made from a place's card, with a stop added, moved and taken away, its line
on the map; a saved one (#6083) opened in the same card, saved anew, and handed to Apple Maps or Google Maps with its stops; and with the computer off,
found by the page itself, or said why it can't be. The places are made up; the route service and the traffic are stand-ins (route_service.py,
traffic_service.py)."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../../../plugins/maps/lib")]
import mapsview  # noqa: E402
import route_service  # noqa: E402
import traffic_service  # noqa: E402
from webmaps_drive import WAYS, App, MapsPage, Service  # noqa: E402

COMMON = r"""
const card = words => until(`!document.querySelector(".mv-card").hidden && ${words}.test(document.querySelector(".mv-card").textContent)`);
const found = () => until(`!!document.querySelector(".mw-place") && !/Finding a route/.test(document.querySelector(".mv-card").textContent)`);
const names = () => ev(`[...document.querySelectorAll(".mw-go > span")].map(s => s.firstChild.textContent).join(", ")`);
// What the page has given the map: its lines and letters. They are drawn, not written
const given = () => ev(`JSON.stringify(window.given || {})`).then(JSON.parse);
const watch = () => ev(`import("/maps/map.js").then(({ maps }) => { window.given = {}; for (const k of ["route", "ends"]) { const was = maps[k]; maps[k] = g => {
  window.given[k] = !g ? null : k === "ends" ? g.map(e => e.letter).join(" ") : [g.lines.length, g.lines[g.index].length, g.index]; was(g); }; } })`);
const start = async () => { await open(); await click('[data-tile="maps"]'); await until(`document.querySelectorAll(".mv-map .mark").length >= 2`, 20000); await watch(); };
"""

MAKE = COMMON + r"""
await start();
await click('.maps .af-rows [data-own="1"]');
await card("/Work/");
out.acts = await text(".mv-acts");
await click('.mv-card [data-way="to"]');
out.asks = await until(`/Choose a start/.test(document.querySelector(".mv-found")?.textContent || "")`);
await shot("start");
await click('.mw-ask [data-way="cancel"]');
out.back = await card("/Work/");             // whose card it began from
await click('.mv-card [data-way="to"]');
await click('.mv-found [data-own="1"]');
out.twice = await until(`/can't be the same/.test(document.querySelector(".toast")?.textContent || "")`);
await click('.mv-found [data-own="0"]');
await found();
out.two = await text(".mv-card");
out.drawn = await given();
await shot("route");
await click('.mw-way[data-i="1"]');
await until(`document.querySelector('.mw-way[data-i="1"]')?.getAttribute("aria-pressed") === "true"`);
out.other = (await given()).route;
await click('[data-way="fold"][data-id="jams"]');
out.jams = await until(`document.querySelectorAll(".mw-jam").length === 3`);
await click('.mw-jam[data-i="0"]');
out.jam = await card("/Tie 13, Mikkeli/");
await click('.mv-card [data-do="close"]');
out.again = await card("/Add stop/");

// A stop: asked for, then taken away and back, and moved by its grip
await click('.mv-card [data-way="add"]');
out.asked = await until(`/Add a stop.*Return to start/.test(document.querySelector(".mv-found")?.textContent || "")`);
await shot("add-stop");
await type("Testikahvila");
await until(`!!document.querySelector('.mv-found [data-found="0"]')`);
await click('.mv-found [data-found="0"]');
await until(`document.querySelectorAll(".mw-place").length === 3`);
await found();
out.stopped = await names();
out.three = await text(".mv-card");
out.letters = (await given()).ends;
await shot("stop");
await click('.mw-place[data-at="1"] .mw-x');
await until(`document.querySelectorAll(".mw-place").length === 2`);
out.dropped = await names();
await click(".toast-act");
await until(`document.querySelectorAll(".mw-place").length === 3`);
await found();
out.undone = await names();
await ev(`(() => {
  const grip = document.querySelector('.mw-place[data-at="2"] .mw-grip'), r = grip.getBoundingClientRect(), up = document.querySelector('.mw-place[data-at="1"]').getBoundingClientRect().height;
  grip.setPointerCapture = () => {};
  const go = (type, y) => grip.dispatchEvent(new PointerEvent(type, { bubbles: true, pointerId: 1, clientX: r.left + 5, clientY: y }));
  go("pointerdown", r.top + 5); go("pointermove", r.top + 5 - up); go("pointerup", r.top + 5 - up);
})()`);
await until(`document.querySelectorAll(".mw-go > span")[2]?.firstChild.textContent === "Testikahvila"`);
out.moved = await names();
await click('[data-way="reverse"]');
await until(`document.querySelector(".mw-go > span").firstChild.textContent === "Testikahvila"`);
out.reversed = await names();
await found();

// A place on the map while it is open: its card has Add stop, and the route is under it
await click('[data-way="mode"][data-mode="foot"]');
await card("/On foot/");
await found();
out.foot = await text(".mv-card");
await click('[data-way="save"]');
await ev(`(() => { const f = document.querySelector(".sheet .mv-edit"); f.elements.name.value = "Sunday round"; f.requestSubmit(); })()`);
out.saved = await until(`[...document.querySelectorAll(".maps .af-rows [data-route]")].some(e => /Sunday round/.test(e.textContent) && e.classList.contains("on"))`);
out.named = await card("/Sunday round/");
await click('.mv-card [data-way="close"]');
out.closed = await until(`document.querySelector(".mv-card").hidden`);
out.cleared = await given();
"""

SAVED = COMMON + r"""
await start();
out.listed = await until(`document.querySelectorAll(".maps .af-rows [data-route]").length === 2`);
await click('.maps .af-rows [data-route="0"]');
await card("/Cottage/");
await found();
out.words = await text(".mv-card");
out.drawn = await given();
out.unnamed = await text(".mv-acts .main span");
await click('.mv-card [data-do="directions"]');
out.links = JSON.parse(await ev(`JSON.stringify([...document.querySelectorAll(".mv-app")].map(a => a.href))`));
await ev(`addEventListener("click", e => { if (e.target.closest("a")) e.preventDefault(); }, true); document.querySelector('.mv-app[data-app-key="apple"]').click()`);
out.chosen = await until(`/apple.*waypoint/.test(document.querySelector(".mv-acts a.main")?.href || "")`);
out.chose = await text(".mv-acts a.main span");
// The arrow changes it. The longer name is on one line, whole
await click('.mv-acts .mv-which[data-do="directions"]');
await click('.mv-app[data-app-key="google"]');
await until(`/google.*waypoints/.test(document.querySelector(".mv-acts a.main")?.href || "")`);
out.changed = await text(".mv-acts a.main span");
out.fits = await ev(`(() => { const s = document.querySelector(".mv-acts a.main span"); return s.scrollWidth <= s.clientWidth && s.getClientRects().length === 1; })()`);
await click('.mv-card .mw-head');
out.folded = await ev(`document.querySelector(".mv-card").classList.contains("folded")`);
await shot("saved-folded");
await click('.mv-card [data-way="close"]');

// The computer off: the page asks the route service itself, and says so
await ev(`fetch("/test/off")`);
await start();
await type("walk");
out.found = await until(`!!document.querySelector('.mv-found [data-route="1"]')`);
await click('.mv-found [data-route="1"]');
out.away = await until(`/Your computer doesn't answer/.test(document.querySelector(".mv-card")?.textContent || "")`, 15000);
out.awayWords = await text(".mv-card");
out.awayDrawn = await given();
await shot("away");
await click('[data-way="save"]');
await ev(`document.querySelector(".sheet .mv-edit").requestSubmit()`);
out.unsaved = await until(`/on your computer, which doesn't answer/.test(document.querySelector(".toast")?.textContent || "")`);
await click(".sheet [data-cancel]");
await click('.mv-card [data-way="close"]');
// Nor the service: why, and the link still there
await click('.maps .af-rows [data-route="0"]');
out.none = await card("/needs your computer or an internet connection/");
out.still = await ev(`/waypoint/.test(document.querySelector(".mv-acts a.main")?.href || "")`);
await shot("none");
await ev(`fetch("/test/on")`);
await click('.mv-card [data-way="again"]');
out.back = await card("/Charge to 70 %/");
"""

# What a hand does besides (the review's): a route begun over a list of services, one left for another, a saved one removed twice, the other ways
# after an Undo and after a change of mode, and a place asked for that is left by another button
TURNS = COMMON + r"""
const toasted = re => until(`${re}.test(document.querySelector(".toast")?.textContent || "")`), others = () => until(`document.querySelectorAll('.mw-way[data-way="other"]').length > 0`, 8000);
await start();
await click('.maps .af-rows [data-route="0"]');
await card("/Cottage/"); await found();
await click('[data-way="fold"][data-id="ways"]');
out.others = await others();
// Another way, the stops moved after it, then its Undo: the way picked before is asked for, not only written down
const way = what => ev(`import("/mapsway.js").then(W => { const r = W.now(); return ${what}; })`);
await click('.mw-way[data-way="other"]');
await toasted(/Way changed/);
out.took = await way("!!r.pick");
await found();
await way("W.move(1, 2)");
await click(".toast-act");
out.unpicked = await way("r.pick === null && r.busy");
await found();
await click('[data-way="fold"][data-id="ways"]');
await others();
await click('[data-way="mode"][data-mode="bike"]');
await card("/changed/"); await found();
out.anew = await others();
await click('.mv-card [data-way="close"]');
await toasted(/Route closed/);
await click(".toast-act");
await card("/changed/");
await click('[data-way="fold"][data-id="ways"]');
await until(`!document.querySelector('.mw-way[data-way="other"]')`);
await click('[data-way="fold"][data-id="ways"]');
out.after = await others();
// New route in its place, and back
await click('.maps .af-rows [data-way="new"]');
await until(`/Choose a destination/.test(document.querySelector(".mv-found")?.textContent || "")`);
await toasted(/Route closed/);
await click(".toast-act");
out.resumed = await card("/Cottage.*changed/");
out.searched = await ev(`document.querySelector(".mv-found").hidden`);
// Add stop, left by the charging points; then an Undo of a stop taken off
await click('.mv-card [data-way="add"]');
await until(`/Add a stop/.test(document.querySelector(".mv-found")?.textContent || "")`);
const had = await names();
await click('.maps .mv-ev');
await click('.maps .mv-ev');
await card("/Cottage/");
await click('.mw-place[data-at="1"] .mw-x');
await until(`document.querySelectorAll(".mw-place").length === 3`);
await click(".toast-act");
out.undone = await until(`document.querySelectorAll(".mw-place").length === 4`);
out.same = had === await names();
await found();
await click('.mv-card [data-way="close"]');
// Begun with a list of services open: the route's card, not the list
await click('.maps .mv-ev');
await until(`!document.querySelector(".mv-list").hidden`);
await click('.maps .af-rows [data-own="1"]');
await click('.mv-card [data-way="to"]');
await click('.mv-found [data-own="0"]');
await found();
out.over = await ev(`document.querySelector(".mv-list").hidden && !document.querySelector(".mv-card").hidden`);
// The device's ways have nothing to be kept to by: a tap on the one that is on leaves the pick
out.left = await way("(W.choose(0), !!r.pick) && (r.routes.forEach(w => { w.hold = null; }), W.choose(0), !!r.pick)");
await click('.mv-card [data-way="close"]');
// To a point tapped whose address hadn't come yet
await ev(`import("/mapswayview.js").then(V => V.to({ id: "", kind: "", name: "60.17000, 24.94000", glyph: "map-pin", lat: 60.17, lng: 24.94 }))`);
await click('.mv-found [data-own="0"]');
out.called = await until(`/Testikahvila|Test Street/.test(document.querySelectorAll(".mw-go > span")[1]?.textContent || "")`);
await click('.mv-card [data-way="close"]');
// Removed twice, as after an answer that was lost: Undo has it back all the same
await click('.maps .af-rows [data-route="0"]');
await card("/Cottage/"); await found();
await click('[data-way="save"]');
await ev(`fetch("/api/maps/removeroute", { method: "POST", headers: { "Content-Type": "application/json", "X-Companion": "1" }, body: JSON.stringify({ key: "KEY" }) }).then(r => r.json())`);
await click(".sheet [data-remove]");
await toasted(/removed from Routes/);
out.fewer = await until(`document.querySelectorAll(".maps .af-rows [data-route]").length === 0`);
await click(".toast-act");
out.restored = await until(`document.querySelectorAll(".maps .af-rows [data-route]").length === 1`);
"""

HERE_SPOT = (60.1712345, 24.9543211)         # made up
FROM_HERE = COMMON + r"""
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `(() => { const asked = window.testAsked = [];
  window.nightdrive = { app: "ios", version: 9, device: "iPhone", settings() {}, desktop() {}, microphone() {}, awake() {}, here: { ask: () => new Promise(done => asked.push(done)), settings() {} } }; })()` });
const answer = a => ev(`testAsked.shift()(${JSON.stringify(a)})`), toasted = re => until(`${re}.test(document.querySelector(".toast")?.textContent || "")`);
await start();
await sleep(700);
out.view = await ev(`localStorage.getItem("nightdrive.maps.view")`);
await click('.maps .af-rows [data-own="1"]');
await click('.mv-card [data-way="to"]');
out.offered = await until(`/My location/.test(document.querySelector('.mv-found [data-way="here"]')?.textContent || "")`);
await click('.mv-found [data-way="here"]');
await answer({ error: "denied" });
out.denied = await toasted(/allowed to see your location/);
await click('.mv-found [data-way="here"]');
await answer({ lat: LAT, lon: LON, accuracy: 4000 });
out.rough = await toasted(/known only roughly/);
await click('.mv-found [data-way="here"]');
await answer({ lat: LAT, lon: LON, accuracy: 12 });
await until(`document.querySelectorAll(".mw-place").length === 2`);
await found();
out.names = await names();
out.drawn = await given();
await click('[data-way="save"]');
out.unsaved = await toasted(/can't be saved/);
// A tap where it was, the dot gone: nobody is asked what is there
out.under = await ev(`Promise.all([import("/mapswayview.js"), import("/mapsmap.js")]).then(([v, m]) => v.under({ lng: LON, lat: LAT, zoom: m.map.view.zoom }) && !v.under({ lng: LON + 1, lat: LAT, zoom: m.map.view.zoom }))`);
await sleep(1200);
out.kept = await ev(`JSON.stringify({ ...localStorage })`);
await click(".af-head [data-back]");
await until(`!document.querySelector(".mv-card .mw-place")`);
await sleep(800);
await click('[data-tile="maps"]');
await until(`document.querySelectorAll(".mv-map .mark").length >= 2`, 20000);
out.gone = await ev(`document.querySelector(".mv-card").hidden`);
""".replace("LAT", str(HERE_SPOT[0])).replace("LON", str(HERE_SPOT[1]))


def place(name, lat, lng, **more):
    return {"id": "", "name": name, "kind": "", "glyph": "map-pin", "lat": lat, "lng": lng, **more}


class Routes(MapsPage):
    def setUp(self):
        super().setUp()
        address, self.asked = route_service.start(self)
        os.environ.update(MAPS_VALHALLA=address)           # MapsPage's patch puts them back
        self.device = []
        Service.more = self.itself

    def itself(self, host, path):
        """The route service as the page asks it: on foot it answers, by car it is broken"""
        if host != WAYS:
            return None
        self.device.append(path)
        return (200, json.dumps(route_service.answer(2)).encode()) if "pedestrian" in path else (0, b"")

    def test_one_is_made(self):
        traffic, _ = traffic_service.start(self)
        os.environ.update(traffic)
        self.steps = MAKE
        s, _ = self.drive(390, 780)
        self.assertEqual([], s["errors"])
        for k in ("asks", "back", "twice", "jams", "jam", "again", "asked", "saved", "named", "closed"):
            self.assertTrue(s[k], (k, s))
        self.assertIn("Route", s["acts"])
        for words in ("Home", "Work", "By car", "Accident and 2 more"):
            self.assertIn(words, s["two"])
        self.assertEqual("A B", s["drawn"]["ends"])
        self.assertEqual((2, 0), (s["drawn"]["route"][0], s["drawn"]["route"][2]))
        self.assertGreater(s["drawn"]["route"][1], 50, "the line")
        self.assertEqual(1, s["other"][2])
        self.assertEqual(["Home, Testikahvila, Work", "Home, Work", "Home, Testikahvila, Work", "Home, Work, Testikahvila", "Testikahvila, Work, Home"],
                         [s[k] for k in ("stopped", "dropped", "undone", "moved", "reversed")])
        self.assertIn("1 stop", s["three"])
        self.assertEqual("A B C", s["letters"])
        self.assertNotIn("Accident", s["foot"])
        self.assertEqual({"route": None, "ends": None}, s["cleared"])
        kept = {r["name"]: r for r in mapsview.run("list", "--json", command=mapsview.ROUTES)}["Sunday round"]
        self.assertEqual(("foot", ["Testikahvila", "Work", "Home"]), (kept["mode"], [p["name"] for p in kept["places"]]))
        self.assertEqual([], self.device, "the page asks nobody while the computer answers")

    def test_a_saved_one(self):
        for r in ({"name": "Cottage <b>", "mode": "car", "places": [place("Home", 60.18, 24.95), place("Example Charging", 60.5, 25.1, charge={"to": 70, "kw": 150}),
                                                                place("Shop", 60.8, 25.2), place("Cottage", 61.1, 25.3)]},
                  {"name": "Evening walk", "mode": "foot", "places": [place("Home", 60.18, 24.95), place("Park", 60.19, 24.96)]}):
            mapsview.run("save", given=r, command=mapsview.ROUTES)
        self.steps = SAVED
        for size in ((375, 780), (1100, 760)):
            with self.subTest(size):
                self.device.clear()
                s, _ = self.drive(*size)
                self.assertEqual([], s["errors"])
                for k in ("listed", "chosen", "fits", "folded", "found", "away", "unsaved", "none", "still", "back"):
                    self.assertTrue(s[k], (k, s))
                self.assertEqual(["Open in Maps app…", "Open in Apple Maps", "Open in Google Maps"], [s[k] for k in ("unnamed", "chose", "changed")])
                for words in ("Cottage <b>", "2 stops", "Charge to 70 %", "Shop"):
                    self.assertIn(words, s["words"])
                self.assertEqual("A B C D", s["drawn"]["ends"], "each place has its letter on the map")
                self.assertEqual(1, s["drawn"]["route"][0])
                self.assertEqual(["https://maps.apple.com/directions?destination=61.100000,25.300000&waypoint=60.500000,25.100000&waypoint=60.800000,25.200000&mode=driving",
                                  "https://www.google.com/maps/dir/?api=1&destination=61.100000%2C25.300000&waypoints=60.500000%2C25.100000%7C60.800000%2C25.200000&travelmode=driving"], s["links"])
                self.assertIn("Evening walk", s["awayWords"])
                self.assertGreater(s["awayDrawn"]["route"][1], 50)
                self.assertEqual(2, len(self.device))
                self.assertNotIn("Home", "".join(self.device), "it learns no names")
            App.off = False

    def test_turns(self):
        saved = {"name": "Cottage", "mode": "car", "places": [place("Home", 60.18, 24.95), place("Mill", 60.5, 25.1), place("Shop", 60.8, 25.2), place("Cottage", 61.1, 25.3)]}
        key = mapsview.run("save", given=saved, command=mapsview.ROUTES)["saved"]["key"]
        self.steps = TURNS.replace("KEY", key)
        s, _ = self.drive(1100, 760)
        self.assertEqual([], s["errors"])
        for k in ("others", "took", "unpicked", "left", "called", "anew", "after", "resumed", "searched", "undone", "same", "over", "fewer", "restored"):
            self.assertTrue(s[k], (k, s))
        kept, = mapsview.run("list", "--json", command=mapsview.ROUTES)
        self.assertEqual((key, 4), (kept["key"], len(kept["places"])))

    def test_from_where_the_phone_is(self):
        """Only by its press, exactly known, and kept nowhere"""
        self.steps = FROM_HERE
        s, _ = self.drive(390, 780)
        self.assertEqual([], s["errors"])
        for k in ("offered", "denied", "rough", "unsaved", "under", "gone"):
            self.assertTrue(s[k], (k, s))
        self.assertEqual("My location, Work", s["names"])
        self.assertEqual("A B", s["drawn"]["ends"])
        self.assertNotIn("60.171", s["kept"], "the page keeps it not")
        self.assertNotIn("My location", s["kept"])
        self.assertFalse([p for p in self.home.rglob("*") if p.is_file() and b'"trip"' in p.read_bytes()], "nor does the computer")


if __name__ == "__main__":
    unittest.main()
