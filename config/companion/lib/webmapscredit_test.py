#!/usr/bin/env python3
"""Whose data the map shows, behind the © button in the lower right corner of Maps on the page (#6132, mapscredit.js): open at first, folded after
five seconds or by a move of the map, opened and closed by a tap, open for a moment with a new source, and clear of the search, a card and a
list. What it runs in: webmaps_drive.py.

    .github/ci/check.py --test config/companion/lib/webmapscredit_test.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../../../plugins/maps/lib")]
import route_service  # noqa: E402
import traffic_service  # noqa: E402
from webmaps_drive import MapsPage  # noqa: E402

DRIVE = r"""
const isOpen = () => ev(`document.querySelector(".mv-credit").classList.contains("open")`);
const opens = (yes, ms = 8000) => until(`document.querySelector(".mv-credit").classList.contains("open") === ${yes}`, ms);
const rows = () => ev(`[...document.querySelectorAll(".mv-credits > span")].filter(e => !e.hidden).map(e => e.textContent.trim().split(/[ :]/)[0]).join(" ")`);
// A finger's or a mouse's own press, not click(): what closes it listens for the press
const press = async s => { const [x, y] = JSON.parse(await ev(`(() => { const r = document.querySelector(${JSON.stringify(s)}).getBoundingClientRect(); return JSON.stringify([r.left + r.width / 2, r.top + r.height / 2]); })()`));
  for (const type of ["mousePressed", "mouseReleased"]) await cmd("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 }); };
const drag = async (x, y, by = 60) => { const at = (type, d) => cmd("Input.dispatchMouseEvent", { type, x: x + d, y, button: "left", buttons: 1, clickCount: 1 });
  await at("mousePressed", 0); for (const d of [by / 6, by / 2, by]) await at("mouseMoved", d); await at("mouseReleased", by); };
// Whether nothing lies on the button and it on nothing: its place, and what is there
const corner = async name => { await sleep(300); await shot(name); return JSON.parse(await ev(`(() => { const b = document.querySelector(".mv-copy"), r = b.getBoundingClientRect(), m = document.querySelector(".mv-body").getBoundingClientRect();
  const hits = [[r.left + 2, r.top + 2], [r.right - 2, r.bottom - 2]].every(([x, y]) => b.contains(document.elementFromPoint(x, y)));
  const on = [".af-find", ".mv-found", ".mv-card", ".mv-list"].filter(s => { const o = document.querySelector(".maps " + s).getBoundingClientRect(); return o.width && o.left < r.right && o.right > r.left && o.top < r.bottom && o.bottom > r.top; });
  return JSON.stringify({ hits, on, right: m.right - r.right, foot: m.bottom - r.bottom }); })()`)); };

await open();
await click('[data-tile="maps"]');
await until(`document.querySelectorAll(".mv-map .mark").length === 2`, 20000);
out.first = await isOpen();
out.rows = await rows();
await shot("first");
out.folded = await opens(false, 12000);
out.free = await corner("folded");
await press(".mv-copy");
out.pressed = await isOpen();
out.hits = await ev(`(() => { const r = document.querySelector('.mv-credits a[href*="copyright"]').getBoundingClientRect(); return document.elementFromPoint(r.left + 5, r.top + 5)?.href || ""; })()`);
await sleep(5600);
out.stays = await isOpen();
await ev(`window.dispatchEvent(new Event("resize"))`);
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H - 60, deviceScaleFactor: 1, mobile: true });
await sleep(600);
out.resized = await isOpen();
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
await press(".mv-copy");
out.shut = !await isOpen();
await press(".mv-copy");
await ev(`document.querySelector(".mv-shade").click()`);
out.beside = !await isOpen();

// A new source: open for a moment, and gone at once as the map is dragged
await click(".mv-ev");
out.fresh = await opens(true, 3000);
out.more = await rows();
await until(`!document.querySelector(".mv-list").hidden`);
out.list = await corner("list");
await drag(+W * 0.75, await ev(`document.querySelector('.mv-map').getBoundingClientRect().top + 60`));
out.dragged = await opens(false, 1500);
// Over the button to search the area, which stays free
await click('[data-near="close"]');
await ev(`import("/mapsnear.js").then(n => { const cafe = n.kinds.find(k => k.id === "cafe"); document.querySelector(".maps .af-find input").focus(); return cafe.id; })`);
await click('.mv-kinds [data-kind="cafe"]');
await until(`/None here/.test(document.querySelector(".mv-list").textContent)`);         // searched: until then there is no button
out.early = await ev(`!document.querySelector(".mv-area").hidden`);
// More than the fifth of the map after which it shows (MapMath.beyond), and let go on the map: over the list MapLibre hears of it
// only as the mouse moves next
await drag(+W * 0.95, await ev(`document.querySelector('.mv-map').getBoundingClientRect().top + 60`), -W * 0.25);
out.area = await until(`!document.querySelector(".mv-area").hidden`, 4000);
await press(".mv-copy");
out.clear = await ev(`(() => { const a = document.querySelector(".mv-area"), r = a.getBoundingClientRect(); return [[r.left + 4, r.top + r.height / 2], [r.right - 4, r.top + r.height / 2], [r.left + r.width / 2, r.top + 3]].every(([x, y]) => a.contains(document.elementFromPoint(x, y))); })()`);
await shot("area");
await press(".mv-copy");
await click('[data-near="close"]');
await click(".mv-ev");
await sleep(400);
out.known = await isOpen();
await click('[data-near="close"]');

await click('.maps .af-rows [data-own="1"]');
await until(`!document.querySelector(".mv-card").hidden`);
out.card = await corner("card");
await click('.mv-card [data-way="to"]');
await until(`!!document.querySelector('.mv-found [data-own="0"]')`);
out.search = await corner("search");
await click('.mv-found [data-own="0"]');
out.route = await opens(true, 10000);
out.way = await rows();
await sleep(1500);
out.over = await corner("route");
"""


class CreditTest(MapsPage):
    steps = DRIVE

    def setUp(self):
        super().setUp()
        base, _ = route_service.start(self)
        env, _ = traffic_service.start(self)
        os.environ.update(env, MAPS_VALHALLA=base)

    def check(self, s):
        self.assertEqual([], s["errors"])
        self.assertTrue(s["first"], "seen without a tap")
        self.assertIn("©", s["rows"])
        self.assertTrue(s["folded"], "after five seconds")
        self.assertTrue(s["pressed"] and s["stays"], "opened by a tap it has no clock")
        self.assertIn("openstreetmap.org/copyright", s["hits"])
        self.assertTrue(s["resized"], "a map made lower isn't one moved")
        self.assertTrue(s["shut"] and s["beside"], s)
        self.assertTrue(s["fresh"] and s["dragged"], s)
        self.assertIn("Charging", s["more"])
        self.assertFalse(s["early"], "the area shown is the one searched")
        self.assertTrue(s["area"] and s["clear"], (s["area"], s["clear"]))
        self.assertFalse(s["known"], "a source shown before doesn't open it")
        self.assertTrue(s["route"])
        self.assertIn("Route", s["way"])
        for name in ("free", "list", "card", "search", "over"):
            with self.subTest(name):
                self.assertTrue(s[name]["hits"], s[name])
                self.assertEqual([], s[name]["on"])
                self.assertEqual(8, s[name]["right"])

    def test_a_phone(self):
        self.check(self.drive(390, 780)[0])

    def test_a_wide_window(self):
        s = self.drive(1100, 760)[0]
        self.check(s)
        self.assertEqual({8}, {s[n]["foot"] for n in ("free", "list", "card", "search", "over")}, "always the corner")


if __name__ == "__main__":
    unittest.main()
