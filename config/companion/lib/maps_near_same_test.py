"""Services nearby and the charging points are the same on the page as in the desktop's Maps (#6021): the places in the map's tiles, their
hours, the sites made of Fintraffic's stations, what is free and what it costs, worked out by web/mapsservices.js, mapsafir.js,
mapstariff.js and mapschargers.js in Node and by plugins/maps/lib in Python from the same made-up answers.

    .github/ci/check.py --test config/companion/lib/maps_near_same_test.py
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
MAPS = HERE.parents[2] / "plugins/maps"
sys.path[:0] = [str(HERE), str(MAPS / "lib")]
import charge_service  # noqa: E402
import chargers  # noqa: E402
import chargesources  # noqa: E402
import fintraffic  # noqa: E402
import mapsfiles  # noqa: E402
import nominatim  # noqa: E402
import prefs  # noqa: E402
import services  # noqa: E402
import tariff  # noqa: E402
import tile_service  # noqa: E402

NODE = shutil.which("node")
JS = """
import { readFileSync } from "node:fs";
const web = process.argv[1], g = JSON.parse(readFileSync(0));
const [A, T, C, S, P] = await Promise.all(["mapsafir", "mapstariff", "mapschargers", "mapsservices", "mapsplace"].map(n => import(`${web}/${n}.js`)));
P.setWords(g.words);
const net = { ...A.distil(g.locations, g.tariffs), states: A.heard(A.take({}, g.statuses), g.now) };
const without = ({ operators, ...c }) => ({ ...c, operators: operators.map(({ hours, ...o }) => ({ ...o, hours: hours && { ...hours, now: null } })) });
const bytes = t => Uint8Array.from(Buffer.from(t, "base64")).buffer;
const found = {};
for (const k of g.kinds.filter(k => k.tags.length)) {
  found[k.id] = await S.area(k, g.kinds, g.box, { lat: g.at[0], lng: g.at[1] }, "fi", async (z, x, y) => bytes(g.tiles[`${x} ${y}`]));
}
const many = P.fromMany(g.lookup), m = S.more(found.restaurant, many, g.zones);
console.log(JSON.stringify({
  sites: net.sites, tariffs: net.tariffs, states: net.states, outline: A.OUTLINE, country: A.COUNTRY, zone: A.ZONE,
  plugs: Object.keys(C.PLUGS), powers: Object.keys(C.POWERS).map(Number), plugWords: Object.values(C.PLUGS), powerWords: Object.values(C.POWERS),
  layers: g.filters.map(f => C.layer(net, f)),
  cards: g.whens.map(w => net.sites.map(s => without(C.card(net, s, g.zones, Date.parse(w))))),
  near: g.whens.map(w => g.filters.map(f => C.within(net, [19, 59, 32, 71], { lat: 60.17, lng: 24.94 }, f, 10, Date.parse(w)).sites)),
  prices: g.prices.map(([t, when, kw]) => T.price(t, { clock: new Date(when + "Z"), at: 1e9 }, kw)),
  even: g.halves.map(([v, d]) => A.even(v, d)), tiles: g.boxes.map(b => S.tilesOf(b).sort((a, b) => a[0] - b[0] || a[1] - b[1])),
  found, many, shut: Object.fromEntries(Object.entries(m).map(([k, v]) => [k, [v.street, v.shut, v.hours?.raw ?? null]])),
}));
"""
# Every rule tariff.py reads, each with others beside it
RULES = [{}, {"startTime": "21:00", "endTime": "07:00"}, {"startTime": "07:00", "endTime": "23:59"}, {"dayOfWeek": ["SATURDAY", "SUNDAY"]}, {"minPower": 50},
         {"maxPower": 50.5}, {"minDuration": 2700}, {"minDuration": 7200, "startTime": "08:00"}, {"maxDuration": 3600}, {"startDate": "2026-12-01", "endDate": "2026-12-22"},
         {"reservation": "RESERVATION"}, {"minPower": None}]
TYPES = ["ENERGY", "FLAT", "TIME", "PARKING_TIME", "CONGESTION_TIME"]


def element(kind, price, rule, vat=25.5):
    return {"priceComponents": [{"type": kind, "price": price, **({"vat": vat} if vat is not None else {})}], "restrictions": rule}


def tariffs():
    out = []
    for i, rule in enumerate(RULES):
        for j, kind in enumerate(TYPES):
            other = RULES[(i * 5 + j * 3 + 1) % len(RULES)]
            for taxed in ("YES", "NO", None):
                out.append([{"currency": ["EUR", "SEK", None][(i + j) % 7 % 3], "type": ["REGULAR", "AD_HOC_PAYMENT", None][j % 3], "taxIncluded": taxed, "start": 0, "end": 0,
                             "minPrice": {"afterTaxes": 2.125} if i == 2 else None,
                             "elements": [element(kind, 0.375 + i / 7, rule), element(TYPES[(j + i) % 5], 1.5, other, None), element("ENERGY", 0.3, RULES[(i + 4) % len(RULES)])]}])
    several = [out[1][0], out[7][0], out[40][0]]
    fine = {"currency": "EUR", "elements": [element("ENERGY", 0.3, {})]}
    slips = [[{**fine, **slip}] for slip in ({"minPrice": 5}, {"start": "2026-01-01"}, {"elements": None}, {"elements": [{}]})]
    return [*out, *slips, several, [{**out[0][0], "end": 5}], []]


@unittest.skipUnless(NODE, "needs Node to run the page's scripts")
class Same(unittest.TestCase):
    maxDiff = 3000

    @classmethod
    def setUpClass(cls):
        zones = mapsfiles.served("maps/zones.json")
        if not zones:
            raise unittest.SkipTest("no zone.tab")
        cls.now = datetime.now().timestamp()
        locations = json.loads(json.dumps(charge_service.ANSWER["locations"]))
        slip = json.loads(json.dumps(locations[0]))         # an odd one: a slip in its power, its hours by the day, no operator
        slip["geometry"]["coordinates"] = [25.5, 62.5]
        slip["properties"].update(name=" Odd  one ", operator=None, openingTimes={"twentyFourSeven": False, "regularHours": [
            {"weekday": "MONDAY", "periodBegin": "12:00", "periodEnd": "21:00"}, {"weekday": "MONDAY", "periodBegin": "06:00", "periodEnd": "11:00"}]})
        for e in slip["properties"]["evses"]:
            for c in e["connectors"]:
                c.update(powerType="AC_3_PHASE", maxElectricPower=220110, maxVoltage=230, maxAmperage=32)
        cls.locations = [*locations, slip, {"properties": {}, "geometry": None}]
        points = [e["id"] for f in locations for e in f["properties"]["evses"]]
        words = ["AVAILABLE", "CHARGING", "OUTOFORDER", "PLANNED", "RESERVED"]
        cls.statuses = [{"evseId": p, "status": "AVAILABLE" if p.startswith("FI*OLD") else words[i % 5],
                         "lastUpdatedAt": charge_service.stamp(cls.now - (30 * 24 * 3600 if p.startswith("FI*OLD") else 60 * i))} for i, p in enumerate(points)]
        cls.box = [24.93, 60.165, 24.97, 60.175]
        cls.filters = [("", 0), ("ccs", 150), ("type2", 0), ("chademo", 50)]
        cls.whens = ["2026-12-26T10:00:00Z", "2026-07-06T21:30:00Z", "2026-12-28T05:10:00Z"]
        cls.prices = [[t, when, kw] for t in tariffs() for when, kw in (("2026-12-21T17:30:00", 100), ("2026-12-26T23:10:00", 22), ("2026-12-22T03:00:00", 50))]
        cls.halves = [[v, d] for v in (0.125, 0.375, 1.005, 2.675, 22.5, 23.5, 0.045, 7) for d in (0, 1, 2)]
        cls.boxes = [cls.box, [179.95, 60.1, -179.95, 60.2], [-0.05, -0.05, 0.05, 0.05], [20, 84.9, 20.1, 90]]
        kinds = {p[0]: p for p in tile_service.PLACES if p[5] is not None}
        cls.lookup = [{"osm_type": {"N": "node", "W": "way"}[i[0]], "osm_id": int(i[1:]), "extratags": p[5], "address": {"pedestrian": "Test Street", "house_number": "4",
                       "country_code": "gb" if i == "N1" else "fi"}} for i, p in kinds.items()]
        given = {"locations": {"features": cls.locations}, "tariffs": {"tariffs": charge_service.ANSWER["tariffs"]}, "statuses": cls.statuses, "now": cls.now,
                 "filters": [{"plug": p, "power": k} for p, k in cls.filters], "whens": cls.whens, "prices": cls.prices, "halves": cls.halves, "boxes": cls.boxes,
                 "zones": json.loads(zones), "words": json.loads(mapsfiles.served("maps/osmwords.json")), "kinds": json.loads(mapsfiles.served("maps/kinds.json")),
                 "box": cls.box, "at": tile_service.MIDDLE, "lookup": cls.lookup,
                 "tiles": {f"{x} {y}": base64.b64encode(tile_service.tile(14, x, y)).decode() for x, y in services.tiles(cls.box)}}
        done = subprocess.run([NODE, "--input-type=module", "-e", JS, (HERE.parent / "web").as_uri()], input=json.dumps(given), capture_output=True, text=True,
                              timeout=60, env={**os.environ, "TZ": "America/Lima"})
        if done.returncode:
            raise AssertionError(done.stderr)
        cls.page = json.loads(done.stdout)
        # The desktop's, made as when they are renewed, with nothing asked nor written. Its ids have their source before them
        answers = {"locations/all": {"features": cls.locations}, "tariffs/all": given["tariffs"]}
        with mock.patch.object(fintraffic, "_ask", lambda path, **_: answers[path]):
            sites, costs = chargesources.distil(fintraffic)
        states = {}
        fintraffic._take(states, cls.statuses)
        with mock.patch.object(chargesources.time, "time", lambda: cls.now):
            told = chargesources.heard(fintraffic, states)
        area = {"name": fintraffic.AREA["name"], "outline": fintraffic.AREA["outline"]}
        cls.net = {"sites": sites, "tariffs": costs, "states": told, "read": cls.now, "trouble": "", "failed": "",
                   "sources": [{"id": fintraffic.ID, "area": area, "credit": fintraffic.CREDIT, "read": cls.now, "priced": cls.now, "trouble": ""}]}

    def setUp(self):
        patch = mock.patch.object(chargesources, "known", lambda *_, **__: self.net)
        patch.start()
        self.addCleanup(patch.stop)

    def same(self, desk, page):
        self.assertEqual(json.loads(json.dumps(desk)), page)

    def test_the_sites_and_their_states(self):
        self.assertEqual(len(self.net["sites"]), 7)
        bare = json.loads(json.dumps({k: self.net[k] for k in ("sites", "states", "tariffs")}).replace(f'"{fintraffic.ID}:', '"'))
        self.same([{k: v for k, v in s.items() if k != "source"} for s in bare["sites"]], self.page["sites"])
        self.same(bare["states"], self.page["states"])
        whole = {k: {**t, "start": int(t["start"]), "end": int(t["end"])} for k, t in bare["tariffs"].items()}       # the page's clock has no µs
        self.same(whole, {k: {**t, "start": int(t["start"]), "end": int(t["end"])} for k, t in self.page["tariffs"].items()})
        self.same([fintraffic.AREA[k] for k in ("outline", "name", "zone")], [self.page[k] for k in ("outline", "country", "zone")])

    def test_the_filter_and_its_words(self):
        for (plug, power), page in zip(self.filters, self.page["layers"], strict=True):
            self.same(chargers.layer(plug, power)["sites"], page)
        self.assertEqual((self.page["plugs"], self.page["powers"]), (list(prefs.PLUGS), list(prefs.POWERS)))
        qml = (MAPS / "app/Chargers.qml").read_text()
        for words in (*self.page["plugWords"], *self.page["powerWords"]):
            self.assertIn(json.dumps(words), qml)
        said = (MAPS / "app/Prefs.qml").read_text()
        self.assertEqual([json.loads(re.search(rf"property var {k}: (\[.*\])", said)[1]) for k in ("plugs", "powers")], [self.page["plugs"], self.page["powers"]])

    def test_cards_and_rows(self):
        for when, cards, near in zip(self.whens, self.page["cards"], self.page["near"], strict=True):
            clock = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(ZoneInfo(fintraffic.AREA["zone"]))
            with mock.patch.object(chargers, "_clock", lambda _, clock=clock: clock):
                for site, page in zip(self.net["sites"], cards, strict=True):
                    card = chargers.card(site["lat"], site["lng"])
                    for o in card["operators"]:
                        o["hours"] = o["hours"] and {**o["hours"], "now": None}
                    # Open now, and on a holiday, are maps_same_test.py's
                    self.same([[card["place"], card["mark"]], [{k: v for k, v in o.items() if k != "hours"} for o in card["operators"]]],
                              [[page["place"], page["mark"]], [{k: v for k, v in o.items() if k != "hours"} for o in page["operators"]]])
                    self.assertEqual([o["hours"] and o["hours"]["raw"] for o in card["operators"]], [o["hours"] and o["hours"]["raw"] for o in page["operators"]])
                with mock.patch.object(chargers, "FAR", 1e9):
                    for (plug, power), page in zip(self.filters, near, strict=True):
                        self.same([{k: v for k, v in s.items() if k not in ("operators", "price_notes", "credit")} for s in chargers.near(60.17, 24.94, plug, power)["sites"]], page)

    def test_every_rule_of_a_tariff(self):
        for (given, when, kw), page in zip(self.prices, self.page["prices"], strict=True):
            now = mock.Mock(wraps=datetime.fromisoformat(when), timestamp=lambda: 1e9)
            now.strftime, now.date, now.weekday = (getattr(datetime.fromisoformat(when), k) for k in ("strftime", "date", "weekday"))
            with self.subTest(tariff=given, when=when, kw=kw):
                self.same(tariff.price(given, now, kw), page)
        self.assertGreater(sum(p is not None for p in self.page["prices"]), 200)
        self.assertEqual([round(v, d) for v, d in self.halves], self.page["even"])

    def test_services_in_an_area(self):
        for page, box in zip(self.page["tiles"], self.boxes, strict=True):
            self.same(services.tiles(box, 1000), page)
        with mock.patch.object(services, "_rows", self.rows):
            for kind, page in self.page["found"].items():
                self.same(services.area(kind, self.box, tile_service.MIDDLE, "fi"), page)
            found = services.area("restaurant", self.box, tile_service.MIDDLE, "fi")
        self.assertEqual([p["name"] for p in found], ["Always", "Never", "Unknown", "Far"])
        with mock.patch.object(nominatim, "_ask", return_value=self.lookup):
            many = nominatim.many([d for d in self.page["many"]])
        self.same(many, self.page["many"])
        with mock.patch.object(services, "_known", return_value=(many, "")):
            more = services.more(found)["more"]
        self.same({k: [m["street"], m["shut"], m["hours"] and m["hours"]["raw"]] for k, m in more.items()}, self.page["shut"])

    def rows(self, box, lang, most):
        with mock.patch.object(services.fetch, "raw", lambda url: tile_service.tile(*map(int, url.split()))), \
             mock.patch.object(services.fetch, "_read", return_value=None), mock.patch.object(services.fetch, "_write"):
            return [r for at in services.tiles(box, most) for r in services._tile(at, "{z} {x} {y}", lang)]


if __name__ == "__main__":
    unittest.main()
