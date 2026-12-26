"""The traffic's disturbances in Maps on the page (#6064): their marks, one tapped and its card, whose they are, hidden and shown again, a
country without any, and the computer off. From plugins/maps/lib/traffic_service.py's two sources, the second a made-up country's.

What it runs in: webmaps_drive.py.

    .github/ci/check.py --test config/companion/lib/webmapstraffic_test.py
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../../../plugins/maps/lib")]
import mapsview  # noqa: E402
import traffic_service  # noqa: E402
from webmaps_drive import MapsPage  # noqa: E402

DRIVE = r"""
const go = (lng, lat, zoom) => ev(`import("/mapsmap.js").then(m => m.go({ lng: ${lng}, lat: ${lat}, zoom: ${zoom} }))`).then(() => sleep(900));
const shown = s => ev(`(() => { const e = document.querySelector(${JSON.stringify(s)}); return !!e && !e.hidden && e.getClientRects().length > 0; })()`);
const card = words => until(`!document.querySelector(".mv-card").hidden && ${words}.test(document.querySelector(".mv-card").innerText)`);
const pressed = yes => until(`document.querySelector(".mv-jams")?.getAttribute("aria-pressed") === "${yes}"`);

await open();
await until(`/2 places/.test(document.querySelector('[data-tile="maps"] .tile-state')?.textContent || "")`);
await click('[data-tile="maps"]');
await until(`document.querySelectorAll(".mv-map .mark").length === 2`, 20000);
out.on = await pressed(true);
await go(AT, 15);
out.credit = await text(".mv-jams-credit");
await shot("marks");
await tapMap(0, 0);
out.card = await card("/Tie 13, Mikkeli/");
out.words = await text(".mv-card");
out.lang = await ev(`document.querySelector(".mv-card h3")?.lang || ""`);
await sleep(300);
await shot("card");
await click(".mv-light");
await sleep(500);
await shot("card-light");
await click('.mv-card [data-do="close"]');
out.closed = !await shown(".mv-card");
await click(".mv-light");

// Hidden: nothing is there to tap, nor to credit
await click(".mv-jams");
out.hidden = await pressed(false);
await sleep(300);
out.none = await text(".mv-jams-credit");
await go(AT, 15);
await tapMap(0, 0);
await until(`!document.querySelector(".mv-card").hidden`);
out.other = await text(".mv-card h3");
await click('.mv-card [data-do="close"]');
await open();
await click('[data-tile="maps"]');
await until(`document.querySelectorAll(".mv-map .mark").length === 2`, 20000);
out.kept = await pressed(false);

// Far from any of the sources' areas
out.holds = JSON.parse(await ev(`import("/shared/TrafficInfo.js").then(I => JSON.stringify([
  I.current([{ id: 1, end: 0 }, { id: 2, end: 100 }, { id: 3, end: 90 }], 95000, 95000).map(i => i.id), I.current([{ id: 1, end: 0 }], 0, 1800001).length]))`));
await go(2.35, 48.86, 11);
await click(".mv-jams");
out.abroad = await until(`/only in Finland and Testland/.test(document.querySelector(".toast")?.textContent || "")`);

// The computer off: the map is as before, and only a press tells why there are none
await go(24.95, 60.18, 13);
await ev(`fetch("/test/off")`);
await open();
await click('[data-tile="maps"]');
await until(`document.querySelectorAll(".mv-map .mark").length === 2`, 20000);
await sleep(800);
out.away = await pressed(false);
out.quiet = await ev(`!document.querySelector(".toast")`);
await click(".mv-jams");
out.said = await until(`/Traffic information/.test(document.querySelector(".toast")?.textContent || "")`);
await ev(`fetch("/test/on")`);
await click(".mv-jams");
out.again = await pressed(true);

// Told of them before its style has loaded, the map has their roads in the kinds' colours too (a page of its own: the kinds aren't known yet)
await open();
out.colour = await ev(`(async () => {
  const lib = await import("/maps/vendor/maplibre-gl.mjs"), was = lib.Map.prototype.getLayer;
  let map = null;
  lib.Map.prototype.getLayer = function (...a) { map = this; return was.apply(this, a); };
  const mod = await import("/maps/map.js"), worker = await (await fetch("/maps/vendor/maplibre-gl-worker.mjs")).blob(), el = document.createElement("div");
  el.style.cssText = "width: 200px; height: 200px";
  document.body.append(el);
  const grey = "#777777", look = { light: false, ground: "#000000", primary: "#0000ff", text: "#ffffff", go: "#00ff00", goDark: "#008800", busy: "#ffff00", stop: "#ff0000", stopDark: "#880000",
    faint: grey, warn: "#ff8800", warnDark: "#884400", font: "Inter", icons: "lucide", lang: "en" };
  mod.begin(el, () => {}, URL.createObjectURL(new Blob([worker], { type: "text/javascript" })));
  mod.maps.start(look, { lng: 25, lat: 60, zoom: 10 });
  mod.maps.traffic({ kinds: { accident: { glyph: "x", tone: "danger" } }, marks: [{ id: "1", kind: "accident", at: [25, 60], lines: [[[25, 60], [25.1, 60]]] }] });
  let colour = null;
  for (let i = 0; i < 50 && !Array.isArray(colour); i++) { await new Promise(r => setTimeout(r, 100)); try { colour = map && map.getPaintProperty("traffic-road", "line-color"); } catch { } }
  mod.maps.end();
  return JSON.stringify(colour);
})()`);
"""


class TrafficPageTest(MapsPage):
    def setUp(self):
        super().setUp()
        env, self.asked = traffic_service.start(self)
        os.environ.update(env)          # MapsPage's patch puts them back
        items = json.loads(subprocess.run(["python3", str(mapsview.TRAFFIC), "layer", "24.8,60.1,25,60.2"], capture_output=True, text=True, check=True).stdout)["items"]
        lng, lat = next(i for i in items if i["kind"] == "accident")["at"]
        self.steps = DRIVE.replace("AT,", f"{lng}, {lat},")

    def check(self, s):
        self.assertEqual([], s["errors"])
        self.assertTrue(s["on"] and s["card"] and s["closed"] and s["hidden"] and s["kept"] and s["abroad"], s)
        self.assertEqual("Traffic: Fintraffic / digitraffic.fi, CC BY 4.0", s["credit"].split(" · ")[0])
        self.assertIn("Accident", s["words"])
        self.assertRegex(s["words"], r"Since .*, no end time given")
        self.assertIn("Source: Fintraffic / digitraffic.fi, CC BY 4.0", s["words"])
        self.assertEqual("fi", s["lang"], "its own words are in the country's language")
        self.assertEqual("", s["none"])
        self.assertNotIn("Tie 13", s["other"])
        self.assertTrue(s["away"] and s["quiet"] and s["said"] and s["again"], s)
        self.assertEqual([[1, 2], 0], s["holds"], "one that ended goes, and all when no newer answer has come")
        self.assertIn("#ff0000", s["colour"] or "")
        self.assertLessEqual(len(self.asked), 4, "a source is asked no oftener for the page")

    def test_a_phone(self):
        self.check(self.drive(390, 780)[0])

    def test_a_wide_window(self):
        self.check(self.drive(1100, 760)[0])


if __name__ == "__main__":
    unittest.main()
