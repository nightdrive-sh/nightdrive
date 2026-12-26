"""A stand-in for the sources of charging points in the tests (chargers_test.py, app/chargers_test.py): Fintraffic's with seven stations and their
tariffs as they were on 25.12.2026 (charge_answer.json, a few posts of each; Source: Fintraffic / digitraffic.fi, CC BY 4.0;
one operator renamed, whose feed is silent), with states given here, as old as the test wants them."""
import gzip
import json
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

ANSWER = json.loads(Path(__file__).with_name("charge_answer.json").read_text())
STOCKMANN, AALTO = (60.168228, 24.9405), (60.175243, 24.938409)       # both beside route_service's way
HOUR = 3600
# testcharge.py's, a made-up country's that begins halfway along route_service's way: beside it, and one whose price has no currency
NORTH = (60.1848, 24.934)
POSTS = [{"n": "1", "where": "North Yard", "at": NORTH, "kw": 240, "money": "TLD", "costs": 4.2}, {"n": "2", "where": "Forest Road", "at": (60.3, 25.3), "kw": 60, "money": None, "costs": 3}]


def stamp(at):
    return datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def both(base):
    """The environment that has the made-up country's asked too"""
    return {"MAPS_CHARGERS": "fintraffic testcharge", "MAPS_TESTCHARGE": base}


def start(test):
    """Runs until the test ends: its address, and what it was asked, [(path, query, headers)]. asked.states: {point: [status,
    seconds since it changed]}, asked.changes: what a modifiedAfter gives, asked.refuse: an HTTP status it answers instead,
    asked.posts: testcharge.py's, which is asked when the environment is both(address)."""
    class Asked(list):
        refuse = 0
        states = {}
        changes = {}
        posts = POSTS
        locations, tariffs = ANSWER["locations"], ANSWER["tariffs"]
    asked = Asked()
    points = [e["id"] for f in ANSWER["locations"] for e in f["properties"]["evses"]]
    asked.states = {p: ["AVAILABLE", 26 * 24 * HOUR if p.startswith("FI*OLD") else 1.5 * HOUR] for p in points}       # one feed is dead
    asked.states["FI*AIM*ET184-IT1-4022-099*0991"] = ["CHARGING", 600]
    asked.states["FI*PLG*E32314"] = ["OUTOFORDER", 3 * 24 * HOUR]

    def rows(states):
        return [{"evseId": p, "status": s, "modifiedAt": stamp(time.time()), "lastUpdatedAt": stamp(time.time() - ago)} for p, (s, ago) in states.items()]

    class Service(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            asked.append((url.path, dict(parse_qsl(url.query)), dict(self.headers)))
            page = {"pagination": {"limit": 500}, "modifiedAt": stamp(time.time())}
            packed = url.path != "/posts"
            body = asked.posts if not packed else {"/locations/all": {"features": asked.locations}, "/tariffs/all": {"tariffs": asked.tariffs},
                    "/locations/statuses/all": {"statuses": rows(asked.states)}, "/locations/statuses": {"statuses": rows(asked.changes)}}.get(url.path)
            status = asked.refuse or (200 if body else 404)
            try:
                self.send_response(status)
                if packed:
                    self.send_header("Content-Encoding", "gzip")
                self.end_headers()
                self.wfile.write(gzip.compress(json.dumps({**page, **(body or {})}).encode()) if packed else json.dumps(body).encode())
            except OSError:
                pass            # who asked has gone

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return f"http://127.0.0.1:{server.server_port}", asked
