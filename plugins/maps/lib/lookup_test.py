#!/usr/bin/env python3
"""Maps' search and places (#5931): what Photon and Nominatim answer made into places, from a stand-in for both on this
machine; how they are asked (their usage policies); and geo: links."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fetch  # noqa: E402
import geolink  # noqa: E402
import nominatim  # noqa: E402
import osmplace  # noqa: E402


def feature(n, key, value, name="", kind="house", **more):
    return {"properties": {"osm_type": "N", "osm_id": n, "osm_key": key, "osm_value": value, "name": name, "type": kind,
                           "city": "Testby", "postcode": "00100", "country": "Finland", "countrycode": "FI", **more},
            "geometry": {"coordinates": [24.9 + n / 1000, 60.1]}}


FOUND = {"features": [
    feature(1, "railway", "subway_entrance", "Kamppi", street="Testikatu"),
    feature(2, "place", "suburb", "Kamppi", "district", extent=[24.92, 60.17, 24.94, 60.16]),
    feature(3, "highway", "residential", "Testikatu", "street"),
    feature(4, "highway", "residential", "Testikatu", "street"),
    feature(5, "place", "house", street="Testikatu", housenumber="10"),
    {"properties": {}}]}
CAFE = {"osm_type": "node", "osm_id": 7, "lat": "60.1", "lon": "24.9", "category": "amenity", "type": "cafe", "addresstype": "amenity",
        "name": "Café Test", "boundingbox": ["60.0", "60.2", "24.8", "25.0"],
        "address": {"road": "Testikatu", "house_number": "10", "city": "Testby", "postcode": "00100", "country": "Finland", "country_code": "fi"},
        "extratags": {"opening_hours": "24/7", "phone": "+358 1;+358 2", "contact:phone": "+358 2", "website": "cafe.example/menu",
                      "wheelchair": "limited", "cuisine": "coffee_shop;cake", "email": "a@b.example?cc=x"}}


class Service(BaseHTTPRequestHandler):
    asked, status = [], 200

    def do_GET(self):
        url = urlsplit(self.path)
        asked = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.asked.append((url.path, asked, self.headers["User-Agent"]))
        body = {"/api": FOUND, "/lookup": [CAFE] if asked.get("osm_ids") == "N7" else [],
                "/reverse": {"error": "Unable to geocode"} if asked.get("lat", "").startswith("0") else CAFE}[url.path]
        self.send_response(self.status)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, *_):
        pass


class Lookup(unittest.TestCase):
    def setUp(self):
        Service.asked, Service.status = [], 200
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        base = f"http://127.0.0.1:{self.server.server_port}"
        self.env = {**os.environ, "HOME": self.home.name, "XDG_CACHE_HOME": self.home.name + "/cache", "XDG_STATE_HOME": self.home.name,
                    "MAPS_PHOTON": base, "MAPS_NOMINATIM": base, "LANG": "fi_FI.UTF-8", "LC_ALL": "", "LC_MESSAGES": "", "no_proxy": "*"}

    def run_cli(self, *args):
        return subprocess.run([sys.executable, HERE / "cli.py", *args], env=self.env, capture_output=True, text=True, timeout=30)

    def ask(self, *args):
        r = self.run_cli(args[0], "--json", *args[1:])
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_search(self):
        got = self.ask("search", "kamppi", "--at=-60.1712,24.9384", "--zoom=13.4")
        self.assertEqual([(p["id"], p["name"], p["kind"], p["brief"]) for p in got],
                         [("N2", "Kamppi", "Suburb", "Testby, Finland"), ("N3", "Testikatu", "Street", "Testby, Finland"),
                          ("N5", "Testikatu 10", "Address", "Testby"), ("N1", "Kamppi", "Subway entrance", "Testikatu, Testby")],
                         "one row a street, a station's doors last, what can't be read left out")
        self.assertEqual(got[0]["box"], [24.92, 60.16, 24.94, 60.17])
        path, asked, agent = Service.asked[0]
        self.assertEqual((asked["lat"], asked["lon"], asked["zoom"]), ("-60.17", "24.94", "13"), "near the view, not where to the metre")
        self.assertNotIn("lang", asked, "Photon has no Finnish, and refuses")
        self.assertEqual(agent, fetch.UA)
        self.ask("search", "kamppi", "--at=-60.1711,24.9383", "--zoom=13.4")
        self.assertEqual(len(Service.asked), 1, "the same again from the disk")

    def test_nothing_is_asked_for_coordinates_or_a_letter(self):
        self.assertEqual([(p["lat"], p["lng"]) for p in self.ask("search", "60.17, 24.94")], [(60.17, 24.94)])
        self.assertEqual(self.ask("search", "k"), [])
        self.assertEqual(Service.asked, [])

    def test_a_place_and_its_details(self):
        p = self.ask("place", "N7")
        self.assertEqual((p["name"], p["kind"], p["address"]), ("Café Test", "Café", ["Testikatu 10", "00100 Testby", "Finland"]))
        d = p["details"]
        self.assertEqual((d["phones"], d["website"], d["wheelchair"], d["cuisine"], d["email"]),
                         (["+358 1", "+358 2"], "https://cafe.example/menu", "limited", "Coffee shop, cake", ""))
        self.assertTrue(d["hours"]["now"]["always"])
        self.assertIsNone(self.ask("place", "N8"), "gone from the map")
        self.assertEqual(self.run_cli("place", "N7,N8").returncode, 1)

    def test_here(self):
        p = self.ask("here", "--zoom=16", "--", "-33.85,151.2")
        self.assertEqual((p["name"], p["lat"], p["lng"]), ("Café Test", -33.85, 151.2), "the point asked for")
        self.assertEqual((Service.asked[0][1]["zoom"], Service.asked[0][1]["accept-language"]), ("18", "fi"))
        self.ask("here", "--zoom=11.2", "--", "-33.85,151.2")
        self.assertEqual(Service.asked[1][1]["zoom"], "12", "a town from afar")
        self.assertEqual(self.ask("here", "0.5,-30")["kind"], "Dropped pin", "out at sea")

    def test_offline_and_refused(self):
        self.ask("search", "kamppi")
        Service.status = 429
        r = self.run_cli("search", "other")
        self.assertEqual((r.returncode, r.stderr.strip()), (1, "The search service is busy. Try again in a moment."))
        self.server.shutdown()
        self.server.server_close()
        for f in Path(self.env["XDG_CACHE_HOME"]).rglob("*.json"):
            os.utime(f, (1, 1))
        self.assertTrue(self.ask("search", "kamppi"), "an old answer, with no network")
        r = self.run_cli("search", "third")
        self.assertEqual((r.returncode, r.stderr.strip()), (1, "Can't connect to the search service."))

    def test_a_request_a_second(self):
        old = os.environ.get("XDG_CACHE_HOME")
        os.environ["XDG_CACHE_HOME"] = self.home.name
        self.addCleanup(lambda: os.environ.pop("XDG_CACHE_HOME") if old is None else os.environ.update(XDG_CACHE_HOME=old))
        start = time.monotonic()
        for _ in range(3):
            fetch._turn("https://a.example", 0.3)
        self.assertGreaterEqual(time.monotonic() - start, 0.59)

    def test_geo_links(self):
        for uri, want in (("geo:60.17,24.94", (60.17, 24.94, 16.0, "")), ("GEO:-33.8,151.2,20;u=35?z=12", (-33.8, 151.2, 11.0, "")),
                          ("geo:0,0?q=60.17,24.94(The%20office)", (60.17, 24.94, 16.0, "The office"))):
            self.assertEqual(tuple(geolink.read(uri)[k] for k in ("lat", "lng", "zoom", "name")), want, uri)
        self.assertEqual(geolink.read("geo:0,0?q=Testikatu+10%2C+Testby"), {"find": "Testikatu 10, Testby", "lat": None, "lng": None})
        self.assertEqual(geolink.read("geo:48.21,16.365?q=Cafe+Central"), {"find": "Cafe Central", "lat": 48.21, "lng": 16.365})
        for bad in ("geo:", "geo:x,y", "geo:91,0", "http://a.example", "geo:1,2,3,4"):
            self.assertIsNone(geolink.read(bad), bad)

    def test_only_a_web_address_opens(self):
        for text, want in (("www.a.example", "https://www.a.example"), ("http://a.example/x", "http://a.example/x"),
                           ("a.example:8080/x", "https://a.example:8080/x"), ("javascript:alert(1)", ""), ("file:///etc/passwd", ""),
                           ("https://user@a.example", ""), ("-", "")):
            self.assertEqual(nominatim.website(text), want, text)

    def test_the_whole_address_to_copy(self):
        parts = {"street": "Testikatu", "number": "10", "city": "Testby", "cc": "fi"}
        shop = osmplace.place("way", 1, "building", "retail", "", parts, 60, 24)
        self.assertEqual((shop["name"], shop["address"], shop["full"]), ("Testikatu 10", ["Testby"], ["Testikatu 10", "Testby"]))
        road = osmplace.place("way", 1, "highway", "pedestrian", "Keskuskatu", {"city": "Testby", "cc": "fi"}, 60, 24)
        self.assertEqual(road["full"], ["Keskuskatu", "Testby"])

    def test_an_address_as_its_country_writes_it(self):
        parts = {"street": "Main Street", "number": "10", "city": "Boston", "postcode": "02108", "country": "United States", "cc": "us"}
        self.assertEqual([osmplace.kind("place", v) for v in ("yes", "city")], ["", "City"], "no kind says only that it is a place")
        self.assertEqual(osmplace.lines(parts), ["10 Main Street", "Boston 02108", "United States"])
        self.assertEqual(osmplace.lines({**parts, "cc": "de"}), ["Main Street 10", "02108 Boston", "United States"])


if __name__ == "__main__":
    unittest.main()
