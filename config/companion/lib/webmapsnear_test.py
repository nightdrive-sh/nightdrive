"""Services nearby and the charging points in Maps on the page (#6021): a kind picked from the empty search or by its name, its list
over the map, only those open now, another area searched; the charging points by power and plug, a tap on one's mark, its card, and
the same with the computer off. And what the services see: only what has changed asked of Fintraffic again.

What it runs in: webmaps_drive.py, with tile_service.py's and charge_service.py's made-up places (plugins/maps/lib).

    .github/ci/check.py --test config/companion/lib/webmapsnear_test.py
"""
import gzip
import json
import os
import re
import sys
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../../../plugins/maps/lib")]
import charge_service  # noqa: E402
import tile_service  # noqa: E402
from webmaps_drive import CHARGING, PLACES, TILES, MapsPage, Service  # noqa: E402

DRIVE = r"""
const rows = () => ev(`JSON.stringify([...document.querySelectorAll(".mv-list:not([hidden]) .mn-rows .af-item")].map(r => r.innerText.replace(/\\s+/g, " ").trim()))`).then(JSON.parse);
const count = n => until(`document.querySelectorAll(".mv-list:not([hidden]) .mn-rows .af-item").length === ${n}`);
const go = (lng, lat, zoom) => ev(`import("/mapsmap.js").then(m => m.go({ lng: ${lng}, lat: ${lat}, zoom: ${zoom} }))`).then(() => sleep(600));
const near = what => click(`[data-near="${what}"]`);
const shown = s => ev(`(() => { const e = document.querySelector(${JSON.stringify(s)}); return !!e && !e.hidden && e.getClientRects().length > 0; })()`);
const card = words => until(`!document.querySelector(".mv-card").hidden && ${words}.test(document.querySelector(".mv-card").innerText)`);

await open();
await until(`/2 places/.test(document.querySelector('[data-tile="maps"] .tile-state')?.textContent || "")`);      // Maps opens at Home
await click('[data-tile="maps"]');
out.map = await until(`document.querySelectorAll(".mv-map .mark").length === 2`, 20000);
await ev(`document.querySelector(".maps .af-find input").focus()`);
out.kinds = await until(`document.querySelectorAll(".mv-found [data-kind]").length === 10`);
await shot("kinds");
await click('.mv-found [data-kind="restaurant"]');
out.listed = await count(4);
out.known = await until(`/Hours unknown/.test(document.querySelector(".mv-list").innerText)`);
out.rows = await rows();
out.head = await text(".mn-title");
out.said = await text(".mn-said");
out.asks = await shown(".mv-area");
await sleep(500);
await shot("services");
await near("open");
out.open = await count(3) && await rows();
await near("open");
await count(4);

// A row's card, and back to the list; the head alone, and the whole again
await click('.mn-rows [data-service="N1"]');
out.card = await card("/cafe\\.example/");
out.under = await shown(".mv-list");
await click('.mv-card [data-do="close"]');
out.back = await shown(".mv-list");
await near("fold");
out.folded = await ev(`document.querySelector(".mv-list").offsetHeight < 90`);
await near("fold");

// Off the map by now: a row takes the map to it, a tap where it is wouldn't have to
await go(24.90, 60.15, 14);
await click('.mn-rows [data-service="N1"]');
await sleep(900);
out.seen = JSON.parse(await ev(`import("/mapsmap.js").then(m => JSON.stringify([m.map.view.lng, m.map.view.lat]))`));
await click('.mv-card [data-do="close"]');

// The service away: said, and tried again
await told("refuse");
await go(24.80, 60.17, 14);
await near("area");
out.refused = await until(`/returned an error/.test(document.querySelector(".mv-list").innerText)`);
await told("allow");
await near("again");
out.retried = await until(`/None here/.test(document.querySelector(".mv-list").innerText)`);
await go(24.94, 60.17, 13);
await near("area");
await count(4);

// Another area: nothing is searched before it is asked for
await go(24.99, 60.17, 14);
out.moved = await until(`!document.querySelector(".mv-area").hidden`) && await text(".mv-area");
out.kept = (await rows()).length;
await near("area");
out.none = await until(`/None here/.test(document.querySelector(".mv-list").innerText)`);
await go(24.99, 60.17, 9);
out.wide = await text(".mv-area");
await go(24.94, 60.17, 13);

// By its name, in Finnish
await near("close");
out.gone = !await shown(".mv-list") && await shown(".maps .af-find");
await type("huoltoasema");
await until(`!!document.querySelector('.mv-found [data-kind="fuel"]')`);
await ev(`document.querySelector(".maps .af-find").requestSubmit()`);
out.fuel = await count(1) && await rows();

// The charging points
out.early = await ev(`performance.getEntriesByType("resource").filter(r => /mapsafir\\.js/.test(r.name) && r.initiatorType === "fetch").length`);
await click(".mv-ev");
out.charging = await count(3);
out.points = await rows();
out.credit = await shown(".mv-ev-credit");
await sleep(500);
await shot("charging");
await near("power");
await click('.sheet [data-value="150"]');
out.strong = await count(2) && await rows();
out.power = await text('[data-near="power"]');
await near("plug");
await click('.sheet [data-value="type2"]');
out.neither = await until(`/None here/.test(document.querySelector(".mv-list").innerText)`);
await near("plug");
await click('.sheet [data-value=""]');
await near("power");
await click('.sheet [data-value="0"]');
await count(3);
// Its mark on the map
await go(24.9405, 60.168228, 16);
await tapMap(0, 0);
out.site = await card("/Stockmann/");
out.siteWords = await text(".mv-card");
await sleep(400);
await shot("charger");
await click(".mv-light");
await sleep(500);
await shot("charger-light");
await click('.mv-card [data-do="close"]');
await sleep(300);
await shot("charging-light");
await go(5, 52, 10);
out.abroad = await until(`/only in Finland/.test(document.querySelector(".mv-list").innerText)`);
await go(24.94, 60.17, 13);
await told("charged");

// The computer off, and the page opened again
await ev(`fetch("/test/off")`);
await open();
await click('[data-tile="maps"]');
await until(`document.querySelectorAll(".mv-map .mark").length === 2`, 20000);
await click(".mv-ev");
out.away = await count(3);
await click(".mv-ev");
out.off = !await shown(".mv-list");
await ev(`document.querySelector(".maps .af-find input").focus()`);
await click('.mv-found [data-kind="restaurant"]');
await until(`document.querySelectorAll(".mn-rows .af-item").length === 4`);
await ev(`document.querySelector(".mv-list").scrollTop = 60`);
await click(".mv-ev");
await count(3);
out.top = await ev(`document.querySelector(".mv-list").scrollTop`);
await click(".mv-ev");
await ev(`document.querySelector(".maps .af-find input").focus()`);
await click('.mv-found [data-kind="restaurant"]');
out.awayRows = await count(4) && await until(`/Hours unknown/.test(document.querySelector(".mv-list").innerText)`);
"""


def fetched(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            body = r.read()
            return r.status, gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body
    except urllib.error.HTTPError as e:
        return e.code, b""


class NearPageTest(MapsPage):
    steps = DRIVE
    refuse = False

    def at(self, step):
        self.refuse = step == "refuse"

    def setUp(self):
        super().setUp()
        charge, self.charge = charge_service.start(self)
        tiles, _ = tile_service.start(self)

        def more(host, path):
            if host == CHARGING:
                return fetched(charge + path.removeprefix("/api/charging-network/v1"))
            at = re.fullmatch(r"/planet/\w+/14/(\d+)/(\d+)\.pbf", path)
            if host == TILES and at and self.refuse:
                return 503, b""
            if host == TILES and at:
                return 200, tile_service.tile(14, int(at[1]), int(at[2]))
            if host == PLACES and "%2C" in path:            # the many; one alone is webmaps_drive.py's
                return fetched(tiles + path)
            return None
        Service.more = staticmethod(more)

    def check(self, s):
        self.assertEqual([], s["errors"])
        self.assertTrue(s["map"])
        self.assertTrue(s["kinds"] and s["listed"] and s["known"])
        self.assertEqual(["Always Open 24 hours", "Far Hours unknown", "Never Closed", "Unknown Hours unknown"], sorted(self.told(r) for r in s["rows"]))
        self.assertEqual("4", s["head"][-1])
        far = [float(m[1]) * (1000 if m[2] == "km" else 1) for m in (re.search(r"([\d.]+) (k?m)$", r) for r in s["rows"])]
        self.assertEqual(sorted(far), far, "nearest first")
        self.assertIn("4 found, by distance from the map's middle", s["said"])
        self.assertFalse(s["asks"], "asked to search what has just been searched")
        self.assertEqual(3, len(s["open"]))
        self.assertNotIn("Never", " ".join(s["open"]))
        self.assertTrue(s["card"])
        self.assertFalse(s["under"], "the list and a card at once")
        self.assertTrue(s["back"] and s["folded"])
        self.assertLess(max(abs(s["seen"][0] - 24.94), abs(s["seen"][1] - 60.17)), 0.03, "a row's place is off the map")
        self.assertTrue(s["refused"] and s["retried"])
        self.assertEqual(0, s["top"], "scrolled as the kind before was")
        self.assertIn("Search this area", s["moved"])
        self.assertEqual(4, s["kept"], "searched as the map moved")
        self.assertTrue(s["none"])
        self.assertIn("Zoom in to search", s["wide"])
        self.assertTrue(s["gone"])
        self.assertIn("Pump", s["fuel"][0])
        self.assertEqual(0, s["early"], "the charging points were read before they were asked for")
        self.assertTrue(s["charging"] and s["credit"])
        points = " ".join(s["points"])
        for words in ("Stockmann Helsinki", "180 kW · 3/4 free", "300 kW · 3/4 free", "22 kW · availability unknown"):
            self.assertIn(words, points)
        self.assertIn("1/2 free", " ".join(s["strong"]), "the numbers are of the points that fit")
        self.assertIn("150 kW", s["power"])
        self.assertTrue(s["neither"])
        self.assertTrue(s["site"], "a tap on its mark didn't open the charging point")
        for words in ("Charging point", "CCS · 180 kW", "1 of 2 free", "€/kWh", "Mannerheimintie 1", "Fintraffic / digitraffic.fi, CC BY 4.0", "Status changed"):
            self.assertIn(words, s["siteWords"])
        self.assertTrue(s["abroad"])
        self.assertTrue(s["away"] and s["off"] and s["awayRows"], "not there with the computer off")
        paths = [p for p, _, _ in self.charge]
        self.assertEqual(sorted(paths[:3]), ["/locations/all", "/locations/statuses/all", "/tariffs/all"])
        self.assertFalse([p for p in paths[3:] if p.endswith("/all")], "the whole country read again")
        self.assertEqual(1, sum("%2C" in p for h, p, _ in Service.asked if h == PLACES and "N1" in p and "N2" in p), "the hours are kept")
        for host, path, heads in Service.asked:
            self.assertEqual("null", heads.get("Origin"), path)
            self.assertNotIn("Referer", heads)

    @staticmethod
    def told(row):
        """A row's name and hours, without its icon and distance"""
        return re.sub(r"[\ue000-\uf8ff]| [\d.]+ k?m$", "", row).strip()

    def test_ipad_landscape(self):
        self.check(self.drive(1180, 820)[0])

    def test_phone(self):
        self.check(self.drive(390, 844)[0])


if __name__ == "__main__":
    unittest.main()
