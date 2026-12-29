#!/usr/bin/env python3
"""Where Maps on the page opens the first time (#6237): at Home, also when the computer's list with it comes only after the map is
there, unless the map has been moved by then. What it runs in: webmaps_drive.py.

    .github/ci/check.py --test config/companion/lib/webmapsfirst_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webmaps_drive import MapsPage  # noqa: E402

# The list is held until the test lets it go
DRIVE = r"""
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `{ const real = window.fetch, held = new Promise(r => window.letGo = r);
  window.fetch = async (...a) => { if (a[0] === "/api/maps") await held; return real(...a); }; }` });
const at = () => ev(`import("/mapsmap.js").then(m => m.map.view)`);
const opened = async () => {
  await open();
  await click('[data-tile="maps"]');
  await until(`!!document.querySelector(".mv-map canvas") && import("/mapsmap.js").then(m => m.map.some)`, 20000);
};
const listed = async () => { await ev(`letGo()`); await until(`document.querySelectorAll(".mv-map .mark").length === 2`); await sleep(300); };

await opened();
out.before = await at();
await listed();
out.home = await at();

await ev(`localStorage.clear()`);
await opened();
const [x, y] = JSON.parse(await ev(`(() => { const r = document.querySelector(".mv-map").getBoundingClientRect(); return JSON.stringify([r.left + r.width / 2, r.top + 100]); })()`));
const mouse = (type, d) => cmd("Input.dispatchMouseEvent", { type, x: x + d, y, button: "left", buttons: 1, clickCount: 1 });
await mouse("mousePressed", 0); for (const d of [10, 40, 80]) await mouse("mouseMoved", d); await mouse("mouseReleased", 80);
await until(`import("/mapsmap.js").then(m => Math.abs(m.map.view.lng - ${out.before.lng}) > 1)`);
await sleep(300);
out.moved = await at();
await listed();
out.stays = await at();
"""


class First(MapsPage):
    steps = DRIVE

    def test_home_comes_after_the_map(self):
        s = self.drive(390, 780)[0]
        self.assertEqual([], s["errors"])
        self.assertLess(s["before"]["zoom"], 11, "Home isn't known yet")
        self.assertEqual((24.95, 60.18, 13), tuple(round(s["home"][k], 4) for k in ("lng", "lat", "zoom")))
        self.assertNotAlmostEqual(s["before"]["lng"], s["moved"]["lng"], 1)
        self.assertEqual(s["moved"], s["stays"], "moved by hand: it stays there")


if __name__ == "__main__":
    unittest.main()
