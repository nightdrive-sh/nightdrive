#!/usr/bin/env python3
"""A charger the open route stops at, on the page (#6142), in a headless Chromium (webmaps_drive.py) with the demo's made-up country: its row and its letter open its card,
another takes its place between the same stops with the route found anew, Undo has the one before back, one that doesn't get there leaves it, and it can be removed."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../../../plugins/maps/lib")]
import mapsview_demo  # noqa: E402
from webmaps_drive import App, MapsPage  # noqa: E402

STEPS = r"""
const card = words => until(`!document.querySelector(".mv-card").hidden && ${words}.test(document.querySelector(".mv-card").textContent)`, 20000);
const found = () => until(`import("/mapsway.js").then(W => !!W.now() && !W.now().busy)`, 20000);
const toasted = re => until(`${re}.test(document.querySelector(".toast")?.textContent || "")`, 20000);
const way = what => ev(`import("/mapsway.js").then(W => JSON.stringify(${what}))`).then(JSON.parse);
const stops = () => way("W.stops().map(p => [p.name, p.lat, p.lng, p.charge.to])");
const idea = (what, i) => click(`.mv-card [data-idea="${what}"]${i === undefined ? "" : `[data-i="${i}"]`}:not([disabled])`);
const row = i => click(`.mw-place[data-at="${i}"] .mw-go`);
const free = () => until(`!!document.querySelector('.mv-card [data-idea="change"]:not([disabled])')`, 20000);
const listed = () => until(`document.querySelectorAll(".ms-others .mw-jam").length > 0`, 20000);
const asked = () => ev(`JSON.stringify(window.asked)`).then(JSON.parse);
await open(); await click('[data-tile="maps"]'); await until(`document.querySelectorAll(".mv-map .mark").length >= 2`, 20000);
await ev(`(() => { window.asked = []; const was = window.fetch; window.fetch = (url, o) => { if (/api.maps.charge/.test(url)) window.asked.push([url.split("/").pop(), JSON.parse(o.body)]); return was(url, o); }; })();
  import("/maps/map.js").then(({ maps }) => { window.given = {}; for (const k of ["chargers", "charger", "ends"]) { const was = maps[k]; maps[k] = g => { window.given[k] = g; was(g); }; } })`);
await click('.maps .af-rows [data-route="1"]');
await card("/North/"); await found();
await click('.mv-card [data-idea="kind"][data-id="charge"]');
await card("/Accept all 2/");
await idea("all");
await toasted(/2 charging stops added/); await found();
out.before = await stops();
await shot("1-route");

await row(1);
await card("/On arrival/"); await free();
await ev(`document.querySelector(".toast")?.remove()`);
out.words = await text(".mv-card");
out.lifted = await ev(`JSON.stringify(window.given.ends.map(e => e.beside || 0))`);
out.pill = await ev(`window.given.charger?.slice(0, 2)`);
await shot("2-charger");
await ev(`window.asked.length = 0`);
await idea("change");
await listed();
out.rows = await text(".ms-others");
out.asked = await asked();
out.pills = await ev(`window.given.chargers.length`);
await shot("3-others");
await idea("pick", 0);
out.said = await toasted(/ changed to /);
await found(); await free();
out.after = await stops();
out.on = await text(".mv-card h3");
out.anew = await text(".ms-facts");
await shot("4-changed");
await click(".toast-act");
await until(`import("/mapsway.js").then(W => W.stops()[0].lat === ${out.before[0][1]})`); await found(); await free();
out.undone = await stops();
out.back = await text(".mv-card h3");
await idea("close");
out.closed = await until(`!!document.querySelector(".mw-place")`);
out.unlit = await ev(`window.given.charger === null`);

// The second one, by its letter on the map: it changes on its own part of the way
await ev(`(async () => { const [V, W] = await Promise.all([import("/mapswayview.js"), import("/mapsway.js")]); const p = W.stops()[1]; window.opened = [V.opens({ lng: p.lng, lat: p.lat }), V.opens({ lng: p.lng + 3, lat: p.lat })]; })()`);
out.letter = await ev(`JSON.stringify(window.opened)`);
await card("/Stop C/"); await free();
await ev(`window.asked.length = 0`);
// Its letter is over its pill now: tapped there, it is still its own, and no place is looked up
out.over = await ev(`(async () => { const [V, W, m, G] = await Promise.all([import("/mapswayview.js"), import("/mapsway.js"), import("/mapsmap.js"), import("/shared/MapMath.js")]);
  return V.opens(G.pan({ ...m.map.view, ...(({ lng, lat }) => ({ lng, lat }))(W.stops()[1]) }, 0, -33)); })()`);
await free();
await idea("change"); await listed();
out.leg = (await asked()).at(-1)[1].current.leg;
// One that turns out not to get there: the stop is as before
await ev(`(() => { const was = window.fetch; window.fetch = async (url, o) => /chargeplan/.test(url) ? (window.fetch = was, new Response(JSON.stringify({ stops: [], trouble: "", dropped: true }))) : was(url, o); })()`);
await idea("pick", 0);
out.refused = await toasted(/doesn't get you there. The stop is as before/);
out.same = await stops();
await free();
await idea("pick", 1);
await toasted(/ changed to /); await found(); await free();
out.second = await stops();
// The route changed under an open list: it was for the route before
await idea("change"); await listed();
await ev(`import("/mapsway.js").then(W => W.ask())`);
out.dropped = await until(`!document.querySelector(".ms-others")`);
await found(); await free();
// Changed, and the route turned before the Undo: the former one is back where it fits, and its card
await ev(`document.querySelector(".toast")?.remove()`);
await idea("change"); await listed(); await idea("pick", 0);
await toasted(/ changed to /); await found(); await free();
const former = (await stops()).length;
await ev(`import("/mapsway.js").then(W => W.reverse())`); await found();
await click(".toast-act"); await found();
out.turned = [former, (await stops()).length, await card("/On arrival/")];
await ev(`import("/mapsway.js").then(W => W.reverse())`); await found(); await free();
// A search over the open card: a charger tapped on the map only puts it away, and the route is as it was
await idea("change"); await listed();
const calm = JSON.stringify(await stops());
await click('.mv-card [data-way="place"]');
await until(`/Choose stop/.test(document.querySelector(".mv-found")?.textContent || "")`);
await ev(`Promise.all([import("/mapsmap.js"), import("/shared/MapMath.js")]).then(([m, G]) => { const [lng, lat] = window.given.charger; m.go(G.pan({ lng, lat, zoom: m.map.view.zoom }, 0, 300)); })`);        // over the list, and the credits while they are open
const spot = () => ev(`Promise.all([import("/mapsmap.js"), import("/shared/MapMath.js")]).then(([m, G]) => { const o = G.offset(m.map.view, ...window.given.charger.slice(0, 2)); return JSON.stringify([o.x, o.y]); })`).then(JSON.parse);
let at = await spot();
for (let i = 0; i < 100 && Math.abs(at[1] + 300) > 1; i++) { await sleep(100); at = await spot(); }         // the map is there
await sleep(300);
await shot("5-search");
await tapMap(at[0] + 25, at[1]);
out.aside = await until(`document.querySelector(".mv-found").hidden`);
out.card = await card("/Stop C/");
out.calm = calm === JSON.stringify(await stops());
await ev(`import("/mapsway.js").then(W => W.ask())`); await found(); await free();
await ev(`fetch("/test/off")`);
await idea("change");
out.off = await toasted(/Changing a charger needs your computer, which doesn't answer/);
await ev(`fetch("/test/on")`);
await idea("details");
out.details = await until(`!!document.querySelector('.mv-card [data-do="close"]')`);
await click('.mv-card [data-do="close"]');
out.again = await card("/Stop C/");
// Twice on the route: Remove takes this one, and its card goes, not on to the other
await ev(`import("/mapsway.js").then(W => { const p = W.now().places; W.order([...p.slice(0, 3), { ...p[1], charge: undefined, name: "Between", lat: 64.5 }, p[2], p[3]]); })`); await found(); await free();
await click('.mv-card [data-way="drop"]');
out.gone = await until(`document.querySelectorAll(".mw-place").length === 5`);
await ev(`import("/mapsway.js").then(W => { const p = W.now().places; W.order([p[0], p[1], p[3], p[4]]); })`); await found();
await row(2); await free();
await click('.mv-card [data-way="drop"]');
out.removed = await toasted(/removed from the route/);
await until(`document.querySelectorAll(".mw-place").length === 3`); await found();
out.left = await stops();
// On foot it is a stop like another
await click('[data-way="mode"][data-mode="foot"]'); await found();
await row(1);
out.foot = await until(`/Choose stop B/.test(document.querySelector(".mv-found")?.textContent || "")`);
"""


class Changed(MapsPage):
    def test_a_charger_on_the_route(self):
        App.state.maps = demo = mapsview_demo.Demo()
        end = {"id": "", "kind": "", "glyph": "map-pin"}
        demo.post(["saveroute"], {"name": "North", "mode": "car", "places": [{**end, "name": "Helsinki", "lat": 60.17, "lng": 24.94}, {**end, "name": "Rovaniemi", "lat": 66.5, "lng": 25.72}]})
        self.steps = STEPS
        s, _ = self.drive(390, 844)
        App.off = False
        self.assertEqual([], s["errors"])
        for k in ("said", "closed", "unlit", "refused", "dropped", "off", "details", "again", "over", "aside", "card", "calm", "gone", "removed", "foot"):
            self.assertTrue(s[k], (k, s))
        for words in ("Stop B", "kW", "On arrival", "Leaving80 %", "Charging~", "Change", "Remove", "Choose another place"):
            self.assertIn(words, s["words"])
        first, second = s["before"]
        self.assertEqual([first[2], first[1]], s["pill"])
        self.assertEqual("[0,33,0,0]", s["lifted"], "its letter is clear of its pill")
        # As the window asks: the route without it, the part it was on, and none proposed
        what, body = s["asked"][-1]
        self.assertEqual(("chargeswap", 3, 0, 0, []), (what, len(body["places"]), body["way"], body["current"]["leg"], body["stops"]))
        self.assertEqual(first[1:3], [body["current"]["lat"], body["current"]["lng"]])
        self.assertEqual(4, s["pills"], "its own and the three others")
        self.assertIn("min", s["rows"])
        self.assertNotEqual(first[1:3], s["after"][0][1:3])
        self.assertEqual((2, second), (len(s["after"]), s["after"][1]), "the other stop stays")
        self.assertEqual(s["after"][0][0], s["on"])
        self.assertNotIn("–", s["anew"])
        self.assertEqual((s["before"], first[0]), (s["undone"], s["back"]))
        self.assertEqual(("[true,false]", 1), (s["letter"], s["leg"]))
        self.assertEqual([2, 2, True], s["turned"])
        self.assertEqual(s["before"], s["same"])
        self.assertEqual((first, 2), (s["second"][0], len(s["second"])))
        self.assertNotEqual(second[1:3], s["second"][1][1:3])
        self.assertEqual([first], s["left"])


if __name__ == "__main__":
    unittest.main()
