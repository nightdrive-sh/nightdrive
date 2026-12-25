"""The page's Maps makes the same places as the desktop's (#6020): the search's answers (Photon), a place's details
(Nominatim), its opening hours and time zone, and a saved one's key, worked out by web/mapsplace.js, mapshours.js and
mapskey.js in Node and by plugins/maps/lib in Python from the same made-up answers. A place saved on the phone is then
the desktop's own, and a change to one side only fails here.

    .github/ci/check.py --test config/companion/lib/maps_same_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
MAPS = HERE.parents[2] / "plugins/maps/lib"
sys.path[:0] = [str(HERE), str(MAPS)]
import favstore  # noqa: E402
import hours  # noqa: E402
import mapsfiles  # noqa: E402
import nominatim  # noqa: E402
import osmplace  # noqa: E402
import photon  # noqa: E402
import zone  # noqa: E402

NODE = shutil.which("node")
JS = """
import { readFileSync } from "node:fs";
const web = process.argv[1], { words, zones, ask } = JSON.parse(readFileSync(0));
const P = await import(web + "/mapsplace.js"), H = await import(web + "/mapshours.js"), K = await import(web + "/mapskey.js");
P.setWords(words);
const does = {
  photon: a => P.fromPhoton(a, 8),
  nominatim: a => { const p = P.fromNominatim(a, zones); if (p.details.hours) delete p.details.hours.now; return p; },
  website: P.website,
  point: t => { const p = P.coordinates(t); return p && P.spot(p.lat, p.lng); },
  hours: ([raw, when]) => H.read(raw, "fi", 60.2, 24.9, zones, new Date(when)),
  zone: ([cc, lat, lng]) => H.zoneOf(cc, lat, lng, zones, new Date()),
  key: K.keyOf,
  sha: K.sha256,
};
console.log(JSON.stringify(ask.map(([what, given]) => does[what](given))));
"""


def feature(key, value, name="", at=(24.94, 60.17), **more):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": list(at)},
            "properties": {"osm_type": "N", "osm_id": 7, "osm_key": key, "osm_value": value, "name": name, "country": "Testland",
                           "countrycode": "FI", **more}}


STREET = {"street": "Test Street", "housenumber": "4", "city": "Testby", "postcode": "00100", "district": "Middle"}
PHOTON = {"features": [
    feature("amenity", "cafe", "Café Å", **STREET), feature("amenity", "cafe", "Café Å", **STREET),
    feature("shop", "bakery", "Bread", **STREET), feature("shop", "supermarket", "Big", city="Testby"), feature("shop", "yes", "Some"),
    feature("shop", "convenience", "Corner", **{**STREET, "countrycode": "GB"}),
    feature("building", "yes", "", **STREET), feature("place", "house", "", **{**STREET, "countrycode": "US"}),
    feature("place", "city", "Testby", type="city", state="South", postcode="00100", city="Testby", extent=[24.7, 60.3, 25.2, 60.1]),
    feature("boundary", "administrative", "Middle", type="district", city="Testby", extent=[24.7, 60.3, 25.2, 60.1]),
    feature("highway", "residential", "Test Street", type="street", city="Testby", extent=[1, 4, 3, 2]),
    feature("railway", "station", "Central", type="district", locality="Middle"), feature("railway", "subway_entrance", "Central", city="Testby"),
    feature("railway", "stop", "Tram", county="Shire"), feature("natural", "peak", "Hill", at=(-0.000001, -12.3456789)),
    feature("tourism", "constructor", "Odd"), feature("historic", "", "Old", osm_type="", osm_id=None),
    {"geometry": {"coordinates": [1, 2]}}, feature("man_made", "tower_block", "", at=(-3.5, 54.25))]}


def answer(category, kind, tags=None, address=None, **more):
    return {"osm_type": "way", "osm_id": 12, "lat": "60.17", "lon": "24.94", "category": category, "type": kind, "name": "Café Test",
            "address": {"road": "Test Street", "house_number": "4", "suburb": "Middle", "city": "Testby", "postcode": "00100",
                        "country": "Testland", "country_code": "fi", **(address or {})},
            "extratags": tags, "boundingbox": ["60.1", "60.2", "24.9", "25.0"], "addresstype": "amenity", **more}


NOMINATIM = [
    answer("amenity", "cafe", {"opening_hours": "Mo-Fr 08:00-16:00; Sa 10:00-14:00", "phone": "+358 1;+358 2", "contact:phone": "+358 2",
                               "contact:mobile": "3;4;5", "website": "cafe.example/menu", "cuisine": "coffee_shop;cake", "wheelchair": "limited",
                               "internet_access": "wlan", "email": "not one;hi@cafe.example", "description": "Small"}),
    answer("amenity", "cafe", {"website": "javascript:alert(1)", "url": "https://x.example", "email": "a@b?bcc=c", "wheelchair": "designated"}),
    answer("railway", "station", {"station": "subway"}), answer("railway", "station", {}),
    answer("place", "city", None, {"road": None, "city": "Café Test", "state": "South"}, addresstype="city"),
    answer("boundary", "administrative", None, {"road": None}, addresstype="country"),
    answer("building", "yes", None, None, name=""), answer("highway", "footway", None, {"road": "", "footway": "Lane"}, name="Lane", addresstype="road"),
]
SITES = ["https://a.example", "http://a.example/x?y#z", "a.example", "a.example:8080/x", "javascript:alert(1)", "mailto:a@b.example", "https://user@evil.example",
         "ftp://a.example", "two words.example", "", "localhost", "//a.example", "HTTPS://A.example"]
POINTS = ["60.17, 24.94", " -33.85 151.2 ", "60.17;24.94", "60,24", "91.5, 3", "12.5,181", "Street 4", "1.23456789, -0.000001"]
RAW = ["24/7", "Mo-Fr 08:00-21:00; Sa 08:00-18:00; Su 12:00-18:00", "Fr,Sa 18:00-02:00", "Mo-Su 10:00-26:00", "Mo-Fr 00:00-24:00",
       "Mo-Su 09:00-17:00; We off; Mo-Fr 08:00-11:00, 12:00-16:00", "Mo-Fr 08:00-16:00, Sa 10:00-14:00, Mo 18:00-20:00",
       "Mo-Su 09:00-18:00, Su off", "Mo-Su 09:00-18:00, Dec 25 off", "Mo-Su 10:00-16:00; Jun-Aug Mo-Su 10:00-20:00; Dec 24-26 off; Dec 31-Jan 1 off",
       "Mo–Fr 9:00–17:00; PH off", "Oct 15-Mar 10 Sa,Su 11:00-15:00", "Jul off; Mo 10:00-12:00", "open", "off", "Fr 10:00-12:00",
       "sunrise-sunset", "Mo[1] 10:00-12:00", '"by appointment"', "Mo-Fr 10:00+", "Mo-Fr 08:75-16:00", "easter off", "PH-Mo 10:00-12:00", "  "]
WHEN = ["2026-11-02T10:00:00Z", "2026-11-06T23:30:12Z", "2026-11-08T11:00:00Z", "2026-12-25T11:00:00Z", "2026-12-31T23:10:00Z",
        "2027-03-28T00:59:00Z", "2026-07-01T17:45:30Z", "2026-04-03T09:00:00Z"]
WHERE = [("fi", 65.0, 25.5), ("us", 40.75, -73.99), ("us", 41.88, -87.63), ("us", 39.0, -101.5), ("au", -28.643, 153.612), ("es", 41.39, 2.17),
         ("nz", -43.9, -176.5), ("ru", 55.75, 37.6), ("", 0, 0), ("xx", 1, 1)]
PLACES = [{"id": "N1378007268", "lat": 1, "lng": 2}, {"id": "", "lat": 60.17, "lng": 24.94}, {"id": "", "lat": -0.000001, "lng": 0.0000049},
          {"id": "", "lat": -33.8567844, "lng": 151.2152967}]
TEXTS = ["", "abc", "ä" * 27, "x" * 55, "x" * 56, "x" * 64, "€" * 100]


def python(what, given):
    if what == "photon":
        with mock.patch.object(photon.fetch, "get", return_value=given):
            return photon.search("anything")
    if what == "nominatim":
        with mock.patch.object(nominatim.fetch, "get", return_value=[given]):
            p = nominatim.lookup("W12")
        if p["details"]["hours"]:
            p["details"]["hours"].pop("now")        # the two run a moment apart; hours below at given ones
        return p
    if what == "website":
        return nominatim.website(given)
    if what == "point":
        at = osmplace.coordinates(given)
        return at and osmplace.spot(*at)
    if what == "hours":
        when = datetime.fromisoformat(given[1].replace("Z", "+00:00")).astimezone(zone.of("fi", 60.2, 24.9)).replace(tzinfo=None)
        return hours.read(given[0], "fi", 60.2, 24.9, when)
    if what == "zone":
        return str(zone.of(*given) or "")
    if what == "key":
        return favstore.key_of(given)
    return favstore.hashlib.sha256(given.encode()).hexdigest()


@unittest.skipUnless(NODE, "needs Node to run the page's scripts")
class Same(unittest.TestCase):
    maxDiff = None

    def test_the_page_and_the_desktop(self):
        zones = mapsfiles.served("maps/zones.json")
        if not zones:
            self.skipTest("no zone.tab")
        ask = [("photon", PHOTON), *(("nominatim", a) for a in NOMINATIM), *(("website", s) for s in SITES), *(("point", p) for p in POINTS),
               *(("hours", [r, w]) for r in RAW for w in WHEN), *(("zone", w) for w in WHERE), *(("key", p) for p in PLACES), *(("sha", t) for t in TEXTS)]
        given = {"words": json.loads(mapsfiles.served("maps/osmwords.json")), "zones": json.loads(zones), "ask": ask}
        # Another zone than the place's: nothing may come from the device's own
        done = subprocess.run([NODE, "--input-type=module", "-e", JS, (HERE.parent / "web").as_uri()], input=json.dumps(given), capture_output=True,
                              text=True, timeout=60, env={**os.environ, "TZ": "America/Lima"})
        self.assertEqual(done.returncode, 0, done.stderr)
        for (what, one), page in zip(ask, json.loads(done.stdout), strict=True):
            with self.subTest(what=what, given=one if what != "photon" else "the search"):
                self.assertEqual(json.loads(json.dumps(python(what, one))), page)


if __name__ == "__main__":
    unittest.main()
