#!/usr/bin/env python3
"""`maps chargers` and the window's charging points (#5980): Fintraffic's answers made into sites, what is free, what it costs,
those along a way, and how the service is asked."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import charge_service  # noqa: E402
import chargers  # noqa: E402
import chargesources  # noqa: E402
import fintraffic  # noqa: E402
import route_service  # noqa: E402
import tariff  # noqa: E402

FROM, TO = (",".join(map(str, p)) for p in (route_service.FROM, route_service.TO))
STOCKMANN, AALTO = (",".join(map(str, p)) for p in (charge_service.STOCKMANN, charge_service.AALTO))


class Chargers(unittest.TestCase):
    def setUp(self):
        base, self.asked = charge_service.start(self)
        ways, self.routes = route_service.start(self)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "cache/nightdrive/maps/chargers"
        self.env = {"PATH": os.environ["PATH"], "HOME": tmp.name, "XDG_CACHE_HOME": tmp.name + "/cache", "LANG": "C.UTF-8", "no_proxy": "*",
                    "MAPS_AFIR": base, "MAPS_VALHALLA": ways, "MAPS_PHOTON": "http://127.0.0.1:9", "MAPS_NOMINATIM": "http://127.0.0.1:9"}

    def run_it(self, script, *args):
        return subprocess.run([sys.executable, HERE / script, *args], env=self.env, capture_output=True, text=True, timeout=30)

    def ask(self, script, *args):
        r = self.run_it(script, *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def paths(self):
        return [path for path, *_ in self.asked]

    def older(self, name, **by):
        """The copy on the disk as if read so many seconds ago"""
        path = self.cache / f"fintraffic-{name}"
        d = json.loads(path.read_text())
        for k, s in by.items():
            of = d if k in d else d["own"]
            of[k] -= s
        path.write_text(json.dumps(d))

    def test_the_layer_and_its_filter(self):
        d = self.ask("chargers.py", "layer")
        self.assertEqual(len(d["sites"]), 6, "seven, without the operators' own trial")
        self.assertGreater(len(d["sources"][0]["area"]["outline"]), 20)
        at = {tuple(s[:2]): s[2:] for s in d["sites"]}
        self.assertEqual(at[24.9405, 60.168228], [180, "free", 3, 4])
        self.assertEqual(at[24.952292, 60.171575], [22, "unknown", 0, 2], "a feed silent for 26 days isn't free")
        fast = self.ask("chargers.py", "layer", "--power=150")["sites"]
        self.assertEqual(sorted(s[2:] for s in fast), [[180, "free", 1, 2], [300, "free", 3, 4]], "the numbers are of the points that fit")
        self.assertEqual([s[2] for s in self.ask("chargers.py", "layer", "--connector=chademo")["sites"]], [50, 50])
        self.asked.states["FI*AIM*ET184-IT1-4022-099*0992"] = ["BLOCKED", 60]
        self.older("states.json", read=60, whole=4000)
        self.assertIn([180, "taken", 0, 2], [s[2:] for s in self.ask("chargers.py", "layer", "--power=150")["sites"]])

    def test_how_it_is_asked(self):
        self.ask("chargers.py", "layer")
        self.assertEqual(self.paths(), ["/locations/all", "/tariffs/all", "/locations/statuses/all"])
        for _, query, headers in self.asked:
            self.assertEqual((query, headers["Digitraffic-User"], headers["Accept-Encoding"]), ({}, "Nightdrive/Maps", "gzip"))
        self.ask("chargers.py", "layer", "--power=50")
        self.assertEqual(len(self.asked), 3, "within a minute from the disk")
        self.asked.changes = {"FI*AIM*ET184-IT1-4022-099*0991": ["AVAILABLE", 5]}
        self.older("states.json", read=60)
        self.assertIn([180, "free", 4, 4], [s[2:] for s in self.ask("chargers.py", "layer")["sites"]])
        path, query, _ = self.asked[-1]
        self.assertEqual((path, list(query)), ("/locations/statuses", ["modifiedAfter"]), "only what has changed")
        self.older("sites.json", read=25 * 3600)
        self.ask("chargers.py", "layer")
        self.assertEqual(self.paths()[4:], ["/locations/all", "/tariffs/all"], "the places once a day")

    def test_without_the_service(self):
        self.asked.refuse = 503
        r = self.run_it("chargers.py", "layer")
        self.assertEqual((r.returncode, r.stderr.strip()), (1, "The charging data service returned an error (503)."))
        self.asked.refuse = 0
        self.ask("chargers.py", "layer")
        self.asked.refuse = 429
        self.older("sites.json", read=25 * 3600)
        self.older("states.json", read=300)
        d = self.ask("chargers.py", "layer")
        self.assertEqual((len(d["sites"]), d["trouble"]), (6, "The charging data service is busy. Try again in a moment."))
        self.assertIn("free", [s[3] for s in d["sites"]], "five minutes old does")
        self.older("states.json", read=3000)
        self.assertEqual({s[3] for s in self.ask("chargers.py", "layer")["sites"]}, {"unknown"}, "an hour old doesn't")
        self.assertEqual(self.paths().count("/locations/all"), 3, "not asked again at once after a failure")

    def test_a_card(self):
        d = self.ask("chargers.py", "card", AALTO)
        self.assertEqual((d["place"]["name"], d["place"]["kind"], d["place"]["address"]), ("Alvar Aallon katu", "Charging point", ["Alvar Aallon katu 1", "00100 Helsinki"]))
        who, = d["operators"]
        plug, = who["plugs"]
        self.assertEqual((who["name"], who["hours"]["now"]["always"]), ("Plugit Finland Oy", True))
        self.assertEqual([plug[k] for k in ("words", "kw", "total", "free", "broken")], ["CCS", 300, 4, 3, 1])
        self.assertEqual(plug["cost"], {"price": "0.38 €/kWh", "more": ["12.00 €/h after 1 h"], "fees": False, "plan": ""})
        self.assertAlmostEqual(who["last"], time.time() - 5400, delta=60)
        silent = self.ask("chargers.py", "card", "60.17158,24.95229")["operators"][0]
        self.assertEqual((silent["unknown"], silent["hours"], silent["plugs"][0]["cost"]), (2, None, {"price": "6.02 €/h", "more": [], "fees": False, "plan": "regular"}))
        lidl = self.ask("chargers.py", "card", "60.284375,25.028956")["operators"][0]
        self.assertEqual([p["words"] for p in lidl["plugs"]], ["CCS", "CHAdeMO", "Type 2"])
        self.assertTrue(lidl["hours"]["week"][0]["spans"], "as the shop's yard is open")
        self.assertIsNone(self.ask("chargers.py", "card", "59.33,18.06"))

    def test_near_and_along(self):
        d = self.ask("cli.py", "chargers", "--json", "--near", "60.17,24.94")["sites"]
        self.assertEqual([s["name"] for s in d[:2]], ["Stockmann Helsinki", "Alvar Aallon katu"])
        self.assertEqual((d[0]["price"], d[0]["metres"]), ("0.35 €/kWh", 198))
        way = self.ask("cli.py", "chargers", "--json", "--route", FROM, TO)
        self.assertEqual([s["name"] for s in way["sites"]], ["Stockmann Helsinki", "Alvar Aallon katu", "Kuortaneenkatu"], "in driving order")
        far = [s["metres"] for s in way["sites"]]
        self.assertTrue(0 < far[0] < far[1] < far[2] <= way["way"]["metres"], far)
        self.assertEqual(way["power"], 50)
        slow = self.ask("cli.py", "chargers", "--json", "--power=0", "--route", FROM, TO)["sites"]
        self.assertEqual(len(slow), 4)
        by = self.ask("cli.py", "chargers", "--json", "--route", FROM, TO, "--via", "60.18,24.93")
        self.assertEqual((by["stops"][0]["lat"], by["way"]["metres"]), (60.18, 2 * way["way"]["metres"]))
        self.assertIn("--via needs --route", self.run_it("cli.py", "chargers", "--via", STOCKMANN).stderr)
        words = self.run_it("cli.py", "chargers", "--near", STOCKMANN).stdout
        self.assertIn("Stockmann Helsinki, Mannerheimintie 1, Helsinki  180 kW  3 of 4 free  0.35 €/kWh", words)
        self.assertIn("availability unknown", words)
        self.assertEqual(self.run_it("cli.py", "chargers", "--near=59.33,18.06").stdout, "No charging points nearby. Only Finland is covered.\n")
        self.assertIn("Give a location", self.run_it("cli.py", "chargers").stderr)

    def test_there_and_back(self):
        # 20 km east and back on the other carriageway, some metres nearer the sites
        out = [[25 + n / 1000, 60.2] for n in range(361)]
        line = out + [[lng - 0.0004, 60.20005] for lng, _ in reversed(out)]
        sites = [{"id": str(n), "source": "fintraffic", "lat": 60.201 + n / 2000, "lng": 25.05 + n / 20} for n in range(5)]
        s = chargers.source
        with mock.patch.multiple(s, known=lambda *_: {"sites": sites, "states": {}, "tariffs": {}, "read": 0, "trouble": "", "failed": "", "sources": []}), \
             mock.patch.multiple(chargers, fit=lambda *_: {"x": 1}, named=lambda p: {"id": p["id"]}, operators=lambda p: [], _priced=lambda *_: {}):
            there = chargers.along({"line": out, "metres": 20000})["sites"]
            both = chargers.along({"line": line, "metres": 40000})["sites"]
        self.assertEqual([p["id"] for p in both], list("01234"))
        for a, b in zip(there, both):
            self.assertAlmostEqual(a["metres"], b["metres"], delta=60, msg="where the car first comes by")

    def test_the_strongest_taken(self):
        for p in ("0992", "0991"):
            self.asked.states["FI*AIM*ET184-IT1-4022-099*" + p] = ["CHARGING", 60]
        s = self.ask("cli.py", "chargers", "--json", "--near", STOCKMANN)["sites"][0]
        self.assertEqual([s[k] for k in ("kw", "kw_free", "free", "price")], [180, 22, 2, "0.23 €/kWh"], "the price of those one can have")
        self.assertIn([22, "free", 2, 4], [s[2:] for s in self.ask("chargers.py", "layer")["sites"]])

    def test_an_operator_that_has_given_up(self):
        old = json.loads(json.dumps(next(f for f in self.asked.locations if f["properties"]["name"] == "Alvar Aallon katu")))
        for e in old["properties"]["evses"]:
            e["id"] = e["id"].replace("FI*PLG", "FI*HLN")
        self.asked.locations = [*self.asked.locations, old]
        self.assertIn([300, "free", 3, 4], [s[2:] for s in self.ask("chargers.py", "layer")["sites"]], "its posts aren't counted twice")
        d = json.loads((self.cache / "fintraffic-sites.json").read_text())
        (self.cache / "fintraffic-sites.json").write_text(json.dumps({**d, "format": 1}))
        self.ask("chargers.py", "layer")
        self.assertEqual(self.paths().count("/locations/all"), 2, "an older copy is read again at once")

    def test_opening_times_are_each_posts_own(self):
        yard = json.loads(json.dumps(self.asked.locations))
        aalto = next(f for f in yard if f["properties"]["name"] == "Alvar Aallon katu")
        other = json.loads(json.dumps(aalto))
        other["properties"].pop("openingTimes")
        self.asked.locations = [aalto, other]
        who, = self.ask("chargers.py", "card", AALTO)["operators"]
        self.assertEqual((who["hours"], who["hours_differ"]), (None, True))

    def test_claudes(self):
        first = self.ask("claude.py", "chargers", f"--near={STOCKMANN}", "--limit=1", "--power=150")["chargers"][0]
        self.assertEqual((first["name"], first["kw"], first["points"], first["free"], first["price"]), ("Stockmann Helsinki", 180, 2, 1, "0.35 €/kWh"))
        d = self.ask("claude.py", "chargers", "--route", FROM, TO)
        self.assertEqual((len(d["chargers"]), d["at_least_kw"], d["country"]), (3, 50, "Finland"))
        by = self.ask("claude.py", "chargers", "--route", FROM, TO, "--via", "60.18,24.93", "--power=50")
        self.assertEqual(by["stops"][0]["at"], "60.18000,24.93000")
        self.assertIsNone(d["chargers"][2]["free"], "not known is no zero")


class Parts(unittest.TestCase):
    MONDAY = datetime(2026, 12, 21, 17, 30)

    def price(self, *elements, taxed="YES", kw=100, now=MONDAY, **more):
        return tariff.price([{"currency": "EUR", "taxIncluded": taxed, "elements": [{"priceComponents": [{"type": t, "price": p, "vat": 25.5}], "restrictions": r} for t, p, r in elements],
                              **more}], now, kw)

    def test_a_price_by_the_time_of_day(self):
        day = [("ENERGY", 0.30, {"startTime": "21:00", "endTime": "07:00"}), ("ENERGY", 0.40, {"startTime": "07:00", "endTime": "21:00"})]
        self.assertEqual(self.price(*day), {"price": "0.40 €/kWh", "more": ["0.30–0.40 € depending on the time of day"], "fees": False, "plan": ""})
        self.assertEqual(self.price(*day, now=self.MONDAY.replace(hour=23))["price"], "0.30 €/kWh")
        self.assertEqual(self.price(*day, now=self.MONDAY.replace(hour=3))["price"], "0.30 €/kWh")

    def test_what_isnt_told_isnt_guessed(self):
        self.assertIsNone(tariff.price([], self.MONDAY, 100))
        self.assertIsNone(self.price(("ENERGY", 0.4, {"dayOfWeek": ["SUNDAY"]})), "no price for this day")
        self.assertIsNone(self.price(("ENERGY", 0.4, {}), end=self.MONDAY.timestamp() - 1), "it has ended")
        self.assertIsNone(self.price(("FLAT", 1, {"reservation": "RESERVATION"})))
        self.assertIsNone(self.price(("ENERGY", 0.4, {}), currency=None), "of which money isn't told")

    def test_vat_power_and_fees(self):
        self.assertEqual(self.price(("ENERGY", 0.2, {}), taxed="NO")["price"], "0.25 €/kWh")
        bare = [{"currency": "EUR", "taxIncluded": "NO", "elements": [{"priceComponents": [{"type": "ENERGY", "price": 0.37}]}, {"priceComponents": [{"type": "CONGESTION_TIME", "price": 30}]}]}]
        self.assertEqual(tariff.price(bare, self.MONDAY, 250), {"price": "0.37 €/kWh + VAT", "more": ["extra fee at busy times"], "fees": False, "plan": ""})
        by_power = [("ENERGY", 1, {"maxPower": 50}), ("ENERGY", 0.39, {"minPower": 50})]
        self.assertEqual(self.price(*by_power, kw=150), {"price": "0.39 €/kWh", "more": ["1.00 €/kWh under 50 kW"], "fees": False, "plan": ""})
        self.assertEqual(self.price(*by_power, kw=22)["price"], "1.00 €/kWh")
        late = self.price(("ENERGY", 0.3, {}), ("FLAT", 0.5, {}), ("TIME", 6, {"minDuration": 2700}), ("PARKING_TIME", 6, {"minDuration": 2700}))
        self.assertEqual((late["more"], tariff.brief(late)), (["0.50 € per session", "6.00 €/h after 45 min"], "0.30 €/kWh + fees"))
        idle = self.price(("ENERGY", 0.3, {}), ("PARKING_TIME", 6, {}))
        self.assertEqual((idle["more"], idle["fees"]), (["6.00 €/h after charging ends"], False), "nothing to pay from the start")
        idle = self.price(("ENERGY", 0.3, {}), ("PARKING_TIME", 6, {"minDuration": 7200}))
        self.assertEqual(idle["more"], ["6.00 €/h after 2 h, also after charging ends"])
        dearer = self.price(("TIME", 1, {"maxDuration": 14400}), ("TIME", 2, {"minDuration": 14400}))
        self.assertEqual((dearer["price"], dearer["more"]), ("1.00 €/h", ["2.00 €/h after 4 h"]))

    def test_posts_of_different_prices_keep_their_own_terms(self):
        with_vat = self.price(("ENERGY", 0.39, {}), ("FLAT", 0.3, {}))
        without = tariff.price([{"currency": "EUR", "taxIncluded": "NO", "elements": [{"priceComponents": [{"type": "ENERGY", "price": 0.43}]}]}], self.MONDAY, 250)
        both = tariff.join([with_vat, without, without, None])
        self.assertEqual(both["price"], "0.39 €/kWh or 0.43 €/kWh + VAT")
        self.assertEqual(both["more"], ["0.39 €/kWh: 0.30 € per session", "not known for all plugs"])

    def test_without_a_contract_first(self):
        t = [{"type": k, "currency": "EUR", "taxIncluded": "YES", "elements": [{"priceComponents": [{"type": "ENERGY", "price": p}]}]} for k, p in (("REGULAR", 0.3), ("AD_HOC_PAYMENT", 0.5))]
        self.assertEqual(tariff.price(t, self.MONDAY, 50), {"price": "0.50 €/kWh", "more": [], "fees": False, "plan": ""})
        self.assertEqual(tariff.price(t[:1], self.MONDAY, 50)["plan"], "regular")

    def test_stations_of_one_place(self):
        def station(lat, lng, kw):
            return {"name": "", "lat": lat, "lng": lng, "points": [["", [["ccs", kw, []]]]]}
        sites = chargesources.gather([station(60, 25, 22), station(60.0004, 25, 150), station(60.0008, 25, 50), station(60.01, 25, 11)])
        self.assertEqual([(s["lat"], len(s["stations"])) for s in sites], [(60.0004, 3), (60.01, 1)], "a chain of neighbours is one, at its strongest")

    def test_a_slip_in_the_power_and_the_hours(self):
        self.assertEqual(fintraffic._kw({"powerType": "AC_3_PHASE", "maxElectricPower": 220110, "maxVoltage": 230, "maxAmperage": 32}), 22)
        self.assertEqual([fintraffic._kw({"powerType": "AC_1_PHASE", "maxElectricPower": w}) for w in (3680, 11040)], [3.7, 11])
        days = [{"weekday": "MONDAY", "periodBegin": "06:00", "periodEnd": "21:00"}]
        self.assertEqual(fintraffic._hours({"twentyFourSeven": False, "regularHours": days})[:19], "Mo 06:00-21:00; Tu ")


if __name__ == "__main__":
    unittest.main()
