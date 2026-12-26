"""A made-up country's charging points, a second source for the tests (charge_service.py), and the shortest there can be: README.md › Adding a
source of charging points. It has no live states, and prices of its own money. MAPS_CHARGERS names it; without that it is never asked."""
import json
import os
import urllib.request

import fetch
import testland

ID, NAME = "testcharge", "Testland's chargers"
AREA = testland.AREA
CREDIT = {"text": "Testland Power", "url": "https://power.example/", "licence": "Open Test Licence", "licence_url": "https://power.example/licence"}
STATES, KEY = 0, ""


def places():
    try:
        with urllib.request.urlopen(os.environ["MAPS_TESTCHARGE"] + "/posts", timeout=10) as r:
            posts = json.loads(r.read())
        return ([{"name": p["where"], "operator": "Testland Power", "lat": p["at"][0], "lng": p["at"][1], "points": [[p["n"], [["ccs", p["kw"], [p["n"]]]]]]} for p in posts],
                {p["n"]: {"currency": p["money"], "elements": [{"priceComponents": [{"type": "ENERGY", "price": p["costs"]}]}]} for p in posts})
    except (OSError, ValueError, KeyError) as e:
        raise fetch.Error("Testland's chargers can't be read.") from e
