"""A stand-in for OpenFreeMap's tiles and Nominatim's lookup in the tests of the services (services_test.py,
app/services_test.py): made-up places near Helsinki's middle, in tiles written here as the real ones are (mvt.py reads them)."""
import gzip
import json
import math
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

MIDDLE = (60.17, 24.94)
# id in OpenStreetMap, subclass, name, metres north and east of the middle, its tags in Nominatim (None: it hasn't the place)
PLACES = [
    ("N1", "restaurant", "Always", 50, 0, {"opening_hours": "24/7"}),
    ("N2", "restaurant", "Never", 0, 100, {"opening_hours": "Mo-Su off"}),
    ("W3", "fast_food", "Unknown", -200, 0, {}),
    ("R4", "restaurant", "Far", 0, 900, None),
    ("N5", "fuel", "Pump", 300, 300, {"opening_hours": "24/7"}),
    ("N6", "parking", "", 20, 20, {"access": "private"}),
    ("N7", "parking", "", 30, 30, {}),
    ("N8", "bus_stop", "Stop", 10, 10, {}),
]


def _number(n):
    out = b""
    while n > 127:
        out, n = out + bytes([n & 127 | 128]), n >> 7
    return out + bytes([n])


def _field(number, value):
    return _number(number << 3) + _number(value) if isinstance(value, int) else _number(number << 3 | 2) + _number(len(value)) + value


def tile(z, x, y, places=PLACES, towns=()):
    """The poi layer's places, or in a tile of the whole region the towns, (class, name, metres north and east of the middle)"""
    keys, values, features = ["class", "subclass", "name", "name:fi", "rank"], [], b""
    if z < 14:
        places = [(f"N{i}", kind, name, north, east, None) for i, (kind, name, north, east) in enumerate(towns, 1)]
    for number, subclass, name, north, east, _ in places:
        lat = MIDDLE[0] + north / 111320
        lng = MIDDLE[1] + east / (111320 * math.cos(math.radians(MIDDLE[0])))
        px = ((lng + 180) / 360 * 2 ** z - x) * 4096
        py = ((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2 ** z - y) * 4096
        if not (-64 <= px < 4160 and -64 <= py < 4160):        # a margin, as the real ones have
            continue
        tags = []
        for key, value in (("class", subclass), ("subclass", subclass), ("name", name), ("rank", 7)):
            if value != "":
                values.append(value)
                tags += [keys.index(key), len(values) - 1]
        zigzag = [n * 2 if n >= 0 else -n * 2 - 1 for n in (int(px), int(py))]
        body = _field(1, int(number[1:]) * 10 + " NWR".index(number[0])) + _field(2, b"".join(map(_number, tags))) + _field(3, 1) \
            + _field(4, b"".join(map(_number, [9, *zigzag])))
        features += _field(2, body)
    layer = _field(1, b"poi" if z >= 14 else b"place") + features + b"".join(_field(3, k.encode()) for k in keys) \
        + b"".join(_field(4, _field(1, v.encode()) if isinstance(v, str) else _number(2 << 3 | 5) + struct.pack("<f", v)) for v in values) + _field(5, 4096)
    return _field(3, _field(1, b"water") + _field(5, 4096)) + _field(3, layer)


def start(test):
    """Runs until the test ends: its address, and what it was asked, [(path, query, User-Agent)]. asked.refuse: the paths'
    beginnings it answers with a 503; asked.gone: a tile address that is no more; asked.places and asked.towns: others than those
    here (tile)."""
    class Asked(list):
        refuse = ()
        gone = "/old/"
        week = "new"
        places, towns = None, ()            # None: PLACES
    asked = Asked()

    class Service(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            asked.append((url.path, query, self.headers["User-Agent"]))
            status, body = 200, b""
            if asked.refuse and url.path.startswith(asked.refuse):
                status = 503
            elif url.path == "/planet":
                body = json.dumps({"tiles": [f"http://127.0.0.1:{self.server.server_port}/{asked.week}/{{z}}/{{x}}/{{y}}.pbf"]}).encode()
            elif url.path.startswith("/new/"):
                body = gzip.compress(tile(*(int(v) for v in url.path[5:-4].split("/")), asked.places or PLACES, asked.towns))
            elif url.path == "/lookup":
                known = {p[0]: p for p in asked.places or PLACES if p[5] is not None}
                body = json.dumps([self.place(known[i]) for i in query["osm_ids"].split(",") if i in known]).encode()
            else:
                status = 404
            try:
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                pass            # who asked has gone

        def place(self, p):
            kinds = {"N": "node", "W": "way", "R": "relation"}
            return {"osm_type": kinds[p[0][0]], "osm_id": int(p[0][1:]), "lat": "60.17", "lon": "24.94", "category": "amenity", "type": p[1], "name": p[2],
                    "boundingbox": ["60", "61", "24", "25"], "extratags": p[5], "address": {"road": "Testikatu", "house_number": p[0][1:], "city": "Testby", "country_code": "fi"}}

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return f"http://127.0.0.1:{server.server_port}", asked
