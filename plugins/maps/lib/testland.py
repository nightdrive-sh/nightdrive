"""A made-up country's traffic, a second source for the tests (traffic_service.py), and the shortest there can be: README.md › Adding a
traffic source. MAPS_TRAFFIC names it; without that it is never asked."""
import json
import os
import urllib.request
from urllib.parse import urlencode

import fetch

ID, NAME = "testland", "Testland's roads"
AREA = {"name": "Testland", "cc": "tl", "zone": "Asia/Tokyo", "outline": ((24.92, 60.178), (25.5, 60.178), (25.5, 60.6), (24.92, 60.6))}       # its border goes across Helsinki
CREDIT = {"text": "Testland Roads", "url": "https://roads.example/", "licence": "Open Test Licence", "licence_url": "https://roads.example/licence"}
FEEDS = {"all": 60}
WHOLE, KEY = False, ""


def read(feed, box=None):
    try:
        with urllib.request.urlopen(os.environ["MAPS_TESTLAND"] + "/jams?" + urlencode({"box": ",".join(map(str, box))}), timeout=10) as r:
            return [{"id": j["n"], "kind": j["type"], "title": j["where"], "details": j["what"], "language": "en", "end": j["until"], "severity": j["how"],
                     "geometry": {"type": "LineString", "coordinates": j["road"]}} for j in json.loads(r.read())]
    except (OSError, ValueError, KeyError) as e:
        raise fetch.Error("Testland's traffic can't be read.") from e
