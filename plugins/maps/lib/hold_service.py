"""A stand-in for Valhalla whose ways part (holdway_test.py, app/pick_test.py): from FROM to TO there is a straight road, the best, and one by
the west and one by the east, longer. As the real one it finds them between two places alone; through a stop it takes the straight
road again, unless points to go through (holdway.py's) keep it off it."""
import json
import math
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

FROM, TO = (60.17, 25.1), (60.47, 25.1)
WEST, EAST = 25.0, 25.24       # the longitudes of the two others, between LOW and HIGH
LOW, HIGH = 60.2, 60.44
SPEED = 25                      # metres a second


def _flat(a, b):
    return math.hypot((b[0] - a[0]) * 110574, (b[1] - a[1]) * 111320 * math.cos(math.radians(a[0])))


def _code(values):
    out = ""
    for v in values:
        v = ~(v << 1) if v < 0 else v << 1
        while v >= 32:
            out += chr((32 | v & 31) + 63)
            v >>= 5
        out += chr(v + 63)
    return out


def _leg(points, name):
    """One through points (lat, lng), its road with a corner every 500 m or so"""
    line = [points[0]]
    for a, b in zip(points, points[1:]):
        many = max(1, round(_flat(a, b) / 500))
        line += [(a[0] + (b[0] - a[0]) * i / many, a[1] + (b[1] - a[1]) * i / many) for i in range(1, many + 1)]
    whole, shape = [(round(lat * 1e6), round(lng * 1e6)) for lat, lng in line], ""
    for a, b in zip([(0, 0), *whole], whole):
        shape += _code((b[0] - a[0], b[1] - a[1]))
    # A step for each piece of the road, so what a battery loses is even along it
    steps = [{"type": 1 if not i else 8, "instruction": "Drive on.", "length": _flat(a, b) / 1000, "time": _flat(a, b) / SPEED, "begin_shape_index": i, "end_shape_index": i + 1, "street_names": [name]}
             for i, (a, b) in enumerate(zip(line, line[1:]))]
    steps.append({"type": 4, "instruction": "You have arrived at your destination.", "length": 0, "time": 0, "begin_shape_index": len(line) - 1, "end_shape_index": len(line) - 1})
    return {"shape": shape, "summary": {"length": sum(s["length"] for s in steps), "time": sum(s["time"] for s in steps)}, "maneuvers": steps}


def _trip(legs):
    return {"trip": {"legs": legs, "summary": {k: sum(leg["summary"][k] for leg in legs) for k in ("length", "time")}}}


def answer(locations, roads=((WEST, "West Road"), (EAST, "East Road"))):
    legs = [[]]
    for p in locations:
        legs[-1].append((p["lat"], p["lon"]))
        if p.get("type") != "through":
            legs.append([legs[-1][-1]])
    trip = _trip([_leg(leg, "Straight Road") for leg in legs[1:-1]])
    if len(locations) == 2:
        a, b = legs[1]
        trip["alternates"] = [_trip([_leg([a, (LOW, side), (HIGH, side), b] if a[0] < b[0] else [a, (HIGH, side), (LOW, side), b], name)])
                              for side, name in roads]
    return trip


def start(test):
    """Runs until the test ends: its address, and the locations it was asked, [[{ lat, lon … } …] …]. asked.refuse: it has no road by the points to go through.
    asked.gone: the west one is closed. asked.clients: each request's X-Client-Id"""
    class Asked(list):
        refuse = gone = False
    asked = Asked()
    asked.clients = []

    class Service(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            places = json.loads(parse_qs(url.query)["json"][0])["locations"] if url.path == "/route" else []
            status, body = (200, answer(places, ((EAST, "East Road"),)) if asked.gone else answer(places)) if places else (404, {})
            if places:
                asked.clients.append(self.headers["X-Client-Id"])
                asked.append(places)
            if len(places) > 10:
                status, body = 400, {"error_code": 150, "error": "Exceeded max locations"}
            elif asked.refuse and any("type" in p for p in places):
                status, body = 400, {"error_code": 442, "error": "No path could be found for input"}
            try:
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())
            except OSError:
                pass            # who asked has gone

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return f"http://127.0.0.1:{server.server_port}", asked
