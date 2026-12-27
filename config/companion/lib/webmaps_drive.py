"""What the tests of Maps on the page share (webmaps_test.py, webmapsnear_test.py): the demo's server with Maps' own command in a
throwaway home, made-up map services on this machine in the real ones' place (Chromium is told where their names are), and a
headless Chromium driven through DevTools; MAPS_SHOTS=DIR keeps its pictures.
MAPS_SLOW=N slows it down, to find what goes by the clock: the page N times, and each change N/4 s on the computer.
"""
import io
import json
import os
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import mapsview
import server

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE, OPENSSL = shutil.which("node"), shutil.which("openssl")
SLOW = float(os.environ.get("MAPS_SLOW") or 0)
TILES, SEARCH, PLACES, CHARGING, WAYS = HOSTS = ("tiles.openfreemap.org", "photon.komoot.io", "nominatim.openstreetmap.org", "afir.digitraffic.fi", "valhalla1.openstreetmap.de")

FOUND = {"features": [{"geometry": {"coordinates": [24.94, 60.17]}, "properties": {
    "osm_type": "N", "osm_id": 7, "osm_key": "amenity", "osm_value": "cafe", "name": "Testikahvila", "street": "Test Street", "housenumber": "4",
    "city": "Testby", "postcode": "00100", "country": "Testland", "countrycode": "FI"}}]}
DETAILS = {"osm_type": "node", "osm_id": 7, "lat": "60.17", "lon": "24.94", "category": "amenity", "type": "cafe", "name": "Testikahvila",
           "address": {"road": "Test Street", "house_number": "4", "city": "Testby", "postcode": "00100", "country": "Testland", "country_code": "fi"},
           "extratags": {"opening_hours": "24/7", "phone": "+358 1 23", "website": "cafe.example/menu"},
           "boundingbox": ["60.1", "60.2", "24.9", "25.0"], "addresstype": "amenity"}


class Service(BaseHTTPRequestHandler):
    """OpenFreeMap (its tiles empty: a map with nothing on it), Photon and Nominatim, unless a test's `more` answers"""
    asked = []
    more = None             # (host, path) → (status, bytes), or None: as below

    def do_OPTIONS(self):
        # Fintraffic's whole files are a store that refuses the question
        self.send_response(403 if self.headers["Host"].startswith(CHARGING) and self.path.endswith("/all") else 204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "user-agent, digitraffic-user, x-client-id")
        self.end_headers()

    def do_GET(self):
        host = self.headers["Host"].split(":")[0]
        Service.asked.append((host, self.path, dict(self.headers)))
        status, body = Service.more and Service.more(host, self.path) or (200, None)
        if body is not None:
            pass
        elif host == TILES:
            body = b"" if self.path.endswith(".pbf") else json.dumps({
                "tilejson": "3.0.0", "minzoom": 0, "maxzoom": 14, "tiles": [f"https://{TILES}/planet/20260101_000000_pt/{{z}}/{{x}}/{{y}}.pbf"]}).encode()
        else:
            body = json.dumps(FOUND if host == SEARCH else [DETAILS] if self.path.startswith("/lookup") else DETAILS).encode()
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class App(server.Handler):
    """The page as the iOS app serves it: its files always, /api/ only while the computer is on (protocol.md)"""
    off = lose = False      # lose: the next change is done, but its answer never comes
    lost = False            # it has been

    def do_GET(self):
        if self.path == "/test/lost":
            return self._send(200, {"lost": App.lost})
        if self.path.startswith("/test/"):
            App.off, App.lose = self.path == "/test/off", self.path == "/test/lose"
            return self._send(200, {})
        if App.off and self.path.startswith("/api/"):
            return self._send(503, {"error": "testbox isn't on"})
        return super().do_GET()

    def do_POST(self):
        if App.off:
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            return self._send(503, {"error": "testbox isn't on"})
        time.sleep(SLOW / 4)
        if App.lose and self.path.startswith("/api/maps/"):
            App.lose, self.wfile, self.close_connection = False, io.BytesIO(), True
            super().do_POST()
            App.lost = True
            return None
        return super().do_POST()


# Before a test's own steps: DevTools and what the steps use. They fill `out`, which is printed at the end as one JSON object.
# argv: the page's port, DevTools' port, width, height, shots folder or ""
PRELUDE = r"""
import { writeFileSync } from "node:fs";
const [, , PORT, CDP, W, H, SHOTS, SLOW] = process.argv;
let list = [];
for (let i = 0; i < 100 && !list.some(t => t.type === "page"); i++) {
  try { const j = await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json(); if (Array.isArray(j)) list = j; } catch { }
  await new Promise(r => setTimeout(r, 100));
}
if (!list.some(t => t.type === "page")) { console.error("no page from DevTools"); process.exit(2); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map(), out = { errors: [], slow: [] };
process.on("SIGTERM", () => { console.error("too slow, so far: " + JSON.stringify(out)); process.exit(3); });
ws.onmessage = m => {
  const d = JSON.parse(m.data);
  if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); }
  if (d.method === "Runtime.exceptionThrown") out.errors.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
  if (d.method === "Log.entryAdded" && d.params.entry.source === "security") out.errors.push(d.params.entry.text);
};
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async e => (await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result?.result?.value;
const until = async (e, ms = 8000) => { const from = Date.now();
  for (let t = 0; t < ms; t += 100) { if (await ev(e)) { if (Date.now() - from > 1500) out.slow.push([e.slice(0, 90), Date.now() - from]); return true; } await sleep(100); }
  out.slow.push([e.slice(0, 90), "never"]); return false; };
const shot = async name => {
  if (!SHOTS) return;
  const r = await cmd("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${SHOTS}/${name}-${W}x${H}.png`, Buffer.from(r.result.data, "base64"));
};
// The test looks at the desktop's list, and says when it has
const told = step => new Promise(r => { process.stdin.once("data", r); console.log(JSON.stringify({ step })); });
const click = s => ev(`(() => { const e = document.querySelector(${JSON.stringify(s)}); e?.click(); return !!e; })()`);
const text = s => ev(`document.querySelector(${JSON.stringify(s)})?.textContent.replace(/\\s+/g, " ").trim() || ""`);
const type = words => ev(`(() => { const f = document.querySelector(".maps .af-find input"); f.focus(); f.value = ${JSON.stringify(words)};
  f.dispatchEvent(new Event("input", { bubbles: true })); })()`);
const marks = () => ev(`JSON.stringify([...document.querySelectorAll(".mv-map .mark")].map(m => m.textContent.trim()).sort())`);
const tapMap = async (dx, dy) => {
  const at = JSON.parse(await ev(`(() => { const r = document.querySelector(".mv-map").getBoundingClientRect(); return JSON.stringify([r.left + r.width / 2, r.top + r.height / 2]); })()`));
  for (const t of ["mousePressed", "mouseReleased"]) await cmd("Input.dispatchMouseEvent", { type: t, x: at[0] + dx, y: at[1] + dy, button: "left", clickCount: 1 });
};
const open = async () => {
  await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
  await until(`!!document.querySelector('[data-tile="maps"]')`);
};

for (const d of ["Runtime", "Log", "Page"]) await cmd(d + ".enable");
await cmd("Emulation.setFocusEmulationEnabled", { enabled: true });
if (+SLOW > 1) await cmd("Emulation.setCPUThrottlingRate", { rate: +SLOW });
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `localStorage.setItem("companion.side.here", "hidden");
  localStorage.setItem("companion.side.away", "hidden");` });
"""
END = """
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def serve(handler, tls=None):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    httpd.daemon_threads = True
    if tls:
        httpd.socket = tls.wrap_socket(httpd.socket, server_side=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


@unittest.skipUnless(CHROMIUM and NODE and OPENSSL, "needs Chromium, Node and openssl for a headless page")
class MapsPage(unittest.TestCase):
    steps = ""             # the test's own, in the page's driver
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = {"HOME": tmp.name, "XDG_DATA_HOME": str(self.home / "data"), "XDG_CACHE_HOME": str(self.home / "cache"), "NIGHTDRIVE_PLACES_WIFI": "", "MAPS_TRAFFIC": ""}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("XDG_CONFIG_HOME", None)
        self.desk("address", "home", given={"lat": 60.18, "lng": 24.95, "address": "Example Street 1, Testby"})
        self.desk("address", "work", given={"lat": 60.165, "lng": 24.93, "address": "Sample Street 2, Testby"})
        cert, key = self.home / "cert.pem", self.home / "key.pem"
        subprocess.run([OPENSSL, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", cert, "-days", "2", "-subj", "/CN=maps.test"],
                       check=True, capture_output=True)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        self.services = serve(Service, tls)
        Service.asked = []
        Service.more = None
        App.off = App.lose = App.lost = False
        App.state = server.State(True)
        App.state.maps = mapsview.Computer()        # the demo's page with the real command, in the home above
        self.httpd = serve(App)
        App.port = self.httpd.server_address[1]
        threading.Thread(target=App.state.loop, daemon=True).start()
        for s in (self.services, self.httpd):
            self.addCleanup(s.server_close)
            self.addCleanup(s.shutdown)

    def desk(self, *args, given=None):
        return mapsview.run(*args, given=given)

    def names(self):
        return [(p["name"], p["note"]) for p in self.desk("list", "--json")]

    def at(self, step):
        """The driver waits at a step (told): what the test does meanwhile"""

    def drive(self, width, height):
        shots = os.environ.get("MAPS_SHOTS", "")
        if shots:
            os.makedirs(shots, exist_ok=True)
        cdp, port = free_port(), self.services.server_address[1]
        steps = {}
        with tempfile.TemporaryDirectory() as prof:
            browser = subprocess.Popen(
                [CHROMIUM, "--headless=new", "--disable-gpu", "--enable-unsafe-swiftshader", "--no-first-run", "--no-default-browser-check",
                 f"--user-data-dir={prof}", f"--remote-debugging-port={cdp}", "--ignore-certificate-errors",
                 "--host-resolver-rules=" + ", ".join(f"MAP {h}:443 127.0.0.1:{port}" for h in HOSTS), "about:blank"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            driver = subprocess.Popen([NODE, "--input-type=module", "-e", PRELUDE + self.steps + END, "drive", str(App.port), str(cdp), str(width), str(height), shots, str(SLOW)],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
            stop = threading.Timer(90 + 15 * SLOW, driver.terminate)
            stop.start()
            last = {}
            try:
                for line in driver.stdout:
                    last = json.loads(line)
                    if "step" in last:
                        steps[last["step"]] = self.names()
                        self.at(last["step"])
                        driver.stdin.write("seen\n")
                err = driver.stderr.read()
                driver.wait(10)
            finally:
                stop.cancel()
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
            for pipe in (driver.stdin, driver.stdout, driver.stderr):
                pipe.close()
        self.assertEqual(driver.returncode, 0, err)
        if shots:
            (Path(shots) / f"seen-{width}x{height}.json").write_text(json.dumps([last, steps], indent=1, ensure_ascii=False))
        return last, steps
