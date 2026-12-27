"""A stand-in for the traffic sources in the tests (traffic_test.py, app/traffic_test.py, Companion's): Fintraffic's messages as they were
on 26.12.2026 (traffic_answer.json: four, shortened; Source: Fintraffic / digitraffic.fi, CC BY 4.0) moved onto route_service's way
through Helsinki, and those of testland.py, a made-up country that begins halfway along it."""
import copy
import gzip
import json
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import route_service
import valhalla

REAL = json.loads(Path(__file__).with_name("traffic_answer.json").read_text())
WAY = valhalla._route(route_service.ANSWER["trip"])["line"]
HOUR = 3600


def stamp(at):
    return datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def message(name, geometry, start=-HOUR, end=None, **more):
    p = copy.deepcopy(REAL[name])
    p.update(more)
    now, a = time.time(), p["announcements"][0]
    for t in (a, *a["roadWorkPhases"]):
        t["timeAndDuration"] = {"startTime": stamp(now + start), **({"endTime": stamp(now + end)} if end is not None else {})}
    return {"type": "Feature", "geometry": geometry, "properties": p}


def lines(*of):
    return {"type": "MultiLineString", "coordinates": [[list(p) for p in line] for line in of]}


def feeds():
    lng, lat = WAY[40]
    return {
        "traffic-announcements": [
            message("accident", lines(WAY[55:70])),
            message("closed", lines([(lng - 0.01, lat - 0.002), (lng + 0.01, lat + 0.002)]), end=48 * HOUR),       # a road the way crosses
            message("accident", lines(WAY[10:20]), end=-60, situationId="OVER"),
            message("accident", lines(WAY[10:20]), situationId="TAKEN-BACK", trafficAnnouncementType="retracted"),
            message("closed", {"type": "Polygon", "coordinates": [[[24, 60], [25, 60], [25, 61], [24, 60]]]}, situationId="AREA"),
            {"type": "Feature", "geometry": None, "properties": {"situationId": "BROKEN", "announcements": [{}]}}],
        "roadworks": [
            message("roadwork", lines(WAY[20:35]), end=30 * 24 * HOUR),
            message("roadwork", lines(WAY[20:35]), start=HOUR, end=48 * HOUR, situationId="TO-COME"),
            message("shut", {"type": "Point", "coordinates": [22.6, 60.7]}, end=48 * HOUR)]}


TESTLAND = [{"n": 1, "type": "roadwork", "where": "North Road", "what": "New bridge", "road": WAY[-45:-5], "how": "high", "until": None},
            {"n": 2, "type": "elk", "where": "Forest Road", "what": "An elk on the road", "road": [[25.0, 60.3], [25.01, 60.31]], "how": "awful", "until": None}]


def start(test):
    """Runs until the test ends: the environment that has it asked, and what it was asked, [(path, query, headers)]. asked.refuse: the HTTP
    status by path it answers instead; asked.go: cleared, the answers wait until it is set; asked.feeds, asked.testland: what it gives"""
    class Asked(list):
        refuse = {}
    asked = Asked()
    asked.refuse, asked.feeds, asked.testland = {}, feeds(), copy.deepcopy(TESTLAND)
    asked.go = threading.Event()
    asked.go.set()

    class Service(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            name = url.path.strip("/")
            asked.append((name, dict(parse_qsl(url.query)), dict(self.headers)))
            asked.go.wait(20)
            given = asked.testland if name == "jams" else {"type": "FeatureCollection", "features": asked.feeds.get(name)}
            body = json.dumps(given).encode()
            packed = "gzip" in (self.headers["Accept-Encoding"] or "")
            try:
                self.send_response(asked.refuse.get(name, 200))
                if packed:
                    self.send_header("Content-Encoding", "gzip")
                self.end_headers()
                self.wfile.write(gzip.compress(body) if packed else body)
            except OSError:
                pass            # who asked has gone

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    base = f"http://127.0.0.1:{server.server_port}"
    return {"MAPS_TRAFFIC": "digitraffic testland", "MAPS_DIGITRAFFIC": base, "MAPS_TESTLAND": base}, asked
