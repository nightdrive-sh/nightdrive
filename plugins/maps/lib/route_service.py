"""A stand-in for Valhalla in the tests (route_test.py, app/route_test.py): its answer from the Central Station to the Olympic
Stadium in Helsinki, as it was on 25.12.2026 (route_answer.json), with another way beside it. By a stop it is that way once for each
part, as the service has a leg for each."""
import copy
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ANSWER = json.loads(Path(__file__).with_name("route_answer.json").read_text())
FROM, TO = (60.1709, 24.9414), (60.1868, 24.9271)

ADDRESS = {"osm_type": "node", "osm_id": 7, "lat": "61.5", "lon": "23.77", "category": "place", "type": "house", "name": "",
           "boundingbox": ["61", "62", "23", "24"], "address": {"road": "Testikatu", "house_number": "1", "city": "Testby", "country_code": "fi"}}


def answer(places=2):
    if places > 2:
        trip = copy.deepcopy(ANSWER["trip"])
        trip["legs"] = [copy.deepcopy(trip["legs"][0]) for _ in range(places - 1)]
        for k in ("time", "length"):
            trip["summary"][k] *= places - 1
        return {"trip": trip}
    other = copy.deepcopy(ANSWER)
    other["trip"]["summary"].update(time=700, length=3.1, has_toll=True)
    return {**ANSWER, "alternates": [other]}


def start(test):
    """Runs until the test ends: its address, and what it was asked, [(path, request, User-Agent)]. asked.clients: each one's
    X-Client-Id. asked.refuse: (HTTP status, body) it says instead, asked.slow: seconds a way takes. It is Nominatim's address of any point too, which waits while asked.hold is cleared."""
    class Asked(list):
        refuse = None
        slow = 0
        hold = threading.Event()
    asked = Asked()
    asked.clients = []
    asked.hold.set()

    class Service(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            if url.path == "/reverse":
                asked.hold.wait(30)
                self.say(200, ADDRESS)
                return
            time.sleep(asked.slow)
            asked.clients.append(self.headers["X-Client-Id"])
            asked.append((url.path, json.loads(parse_qs(url.query)["json"][0]), self.headers["User-Agent"]))
            self.say(*(asked.refuse or (200, answer(len(asked[-1][1]["locations"])))))

        def say(self, status, body):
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
