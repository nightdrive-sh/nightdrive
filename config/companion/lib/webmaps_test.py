"""Maps on the page (#6020): a place found by search opens its card, with the right links for directions; one saved there is
in the desktop's Maps and the other way round; the map and the places open with the computer off, and what was changed
then reaches it once it is on again. And what the map services see: no address of the page, and nothing before Maps opens.

The demo's server with Maps' own command in a throwaway home, made-up map services on this machine in the real ones' place
(Chromium is told where their names are), in a headless Chromium driven through DevTools; MAPS_SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webmaps_test.py
"""
import io
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mapsview  # noqa: E402
import server  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE, OPENSSL = shutil.which("node"), shutil.which("openssl")
HOSTS = ("tiles.openfreemap.org", "photon.komoot.io", "nominatim.openstreetmap.org")

FOUND = {"features": [{"geometry": {"coordinates": [24.94, 60.17]}, "properties": {
    "osm_type": "N", "osm_id": 7, "osm_key": "amenity", "osm_value": "cafe", "name": "Testikahvila", "street": "Test Street", "housenumber": "4",
    "city": "Testby", "postcode": "00100", "country": "Testland", "countrycode": "FI"}}]}
DETAILS = {"osm_type": "node", "osm_id": 7, "lat": "60.17", "lon": "24.94", "category": "amenity", "type": "cafe", "name": "Testikahvila",
           "address": {"road": "Test Street", "house_number": "4", "city": "Testby", "postcode": "00100", "country": "Testland", "country_code": "fi"},
           "extratags": {"opening_hours": "24/7", "phone": "+358 1 23", "website": "cafe.example/menu"},
           "boundingbox": ["60.1", "60.2", "24.9", "25.0"], "addresstype": "amenity"}
HARBOUR = {"id": "N9", "name": "Test Harbour", "kind": "Ferry terminal", "glyph": "ship", "lat": 60.16, "lng": 24.96, "address": ["Quay 1"],
           "full": ["Quay 1"], "brief": "Quay 1", "cc": "fi", "zoom": 16.5, "box": None}


class Service(BaseHTTPRequestHandler):
    """OpenFreeMap (its tiles empty: a map with nothing on it), Photon and Nominatim"""
    asked = []

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "user-agent")
        self.end_headers()

    def do_GET(self):
        host = self.headers["Host"].split(":")[0]
        Service.asked.append((host, self.path, dict(self.headers)))
        if host == HOSTS[0]:
            body = b"" if self.path.endswith(".pbf") else json.dumps({
                "tilejson": "3.0.0", "minzoom": 0, "maxzoom": 14, "tiles": [f"https://{HOSTS[0]}/planet/20260101_000000_pt/{{z}}/{{x}}/{{y}}.pbf"]}).encode()
        else:
            body = json.dumps(FOUND if host == HOSTS[1] else [DETAILS] if self.path.startswith("/lookup") else DETAILS).encode()
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class App(server.Handler):
    """The page as the iOS app serves it: its files always, /api/ only while the computer is on (protocol.md)"""
    off = lose = False      # lose: the next change is done, but its answer never comes

    def do_GET(self):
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
        if App.lose and self.path.startswith("/api/maps/"):
            App.lose, self.wfile, self.close_connection = False, io.BytesIO(), True
        return super().do_POST()


# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height, shots folder or ""
DRIVE = r"""
import { writeFileSync } from "node:fs";
const [, , PORT, CDP, W, H, SHOTS] = process.argv;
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
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `localStorage.setItem("companion.side.here", "hidden");
  localStorage.setItem("companion.side.away", "hidden");` });
await open();
out.tile = await until(`/2 places/.test(document.querySelector('[data-tile="maps"] .tile-state')?.textContent || "")`);
out.early = await ev(`performance.getEntriesByType("resource").filter(r => /\\/maps\\/|openfreemap|photon|nominatim/.test(r.name)).length + document.querySelectorAll("iframe").length`);
await click('[data-tile="maps"]');
out.map = await until(`document.querySelectorAll(".mv-map .mark").length === 2`, 20000);
out.marks = await marks();
out.side = await ev(`JSON.stringify([...document.querySelectorAll(".maps .af-rows .af-row")].map(r => r.querySelector("span:last-child").textContent))`);

// Found by search, its card and the ways there
await type("testik");
out.found = await until(`document.querySelectorAll(".mv-found [data-found]").length === 1`);
await shot("found");
await ev(`document.querySelector(".maps .af-find").requestSubmit()`);       // Enter: the first one
out.card = await until(`/cafe\\.example/.test(document.querySelector(".mv-card")?.textContent || "")`);
await sleep(500);       // past the typing's pause: no search of its own comes over the card
out.open = await ev(`!document.querySelector(".mv-card").hidden && document.querySelector(".mv-found").hidden`);
out.words = await text(".mv-card");
out.reads = await ev(`["h3", ".mv-top p", "div.mv-fact > span"].map(s => document.querySelector(".mv-card " + s)).every(e => !e || getComputedStyle(e).userSelect === "text")`);
out.phone = await ev(`document.querySelector('.mv-card a[href^="tel:"]')?.getAttribute("href")`);
out.site = await ev(`document.querySelector('.mv-card a[target="_blank"][href*="cafe"]')?.href`);
await sleep(500);
await shot("card");
await click('[data-do="directions"]');
out.apps = await ev(`JSON.stringify([...document.querySelectorAll(".mv-app")].map(a => a.href))`);
await ev(`addEventListener("click", e => { if (e.target.closest("a")) e.preventDefault(); }, true); document.querySelector('.mv-app[data-app-key="google"]').click()`);
out.chosen = await until(`/google/.test(document.querySelector(".mv-acts a.main")?.href || "")`);

// Saved here
const save = async (name, note = "") => {
  await click('.mv-card [data-do="edit"]');
  await until(`!!document.querySelector(".mv-edit")`);
  await ev(`(() => { const f = document.querySelector(".mv-edit"); f.elements.name.value = ${JSON.stringify(name)}; f.elements.note.value = ${JSON.stringify(note)}; f.requestSubmit(); })()`);
  await until(`!document.querySelector(".mv-edit")`);
};
await save("Morning coffee", "By the window");
out.saved = await until(`/Favourite/.test(document.querySelector(".mv-card")?.textContent || "")`);
await until(`!JSON.parse(localStorage.getItem("nightdrive.maps")).queue.length`);
await told("saved");
// … and one saved at the desk meanwhile comes here by itself
out.theirs = await until(`[...document.querySelectorAll(".maps .af-rows .af-row")].some(r => /Test Harbour/.test(r.textContent))`, 20000);

// Home's new address asked for, but another place opened instead: the next search is an ordinary one
await click('.maps .af-row[data-own="0"]');
await click('[data-do="address"]');
await type("testik");
await until(`document.querySelectorAll(".mv-found [data-found]").length > 0`);
await click('.maps .af-row[data-own="1"]');
out.hint = await ev(`document.querySelector(".maps .af-find input").placeholder`);
await type("testik");
await until(`document.querySelectorAll(".mv-found [data-found]").length > 0`);
await click(".mv-found [data-found]");
out.asked = await until(`document.querySelector(".mv-card h3")?.textContent === "Morning coffee"`);
await told("asked");

// A tap on the map beside it closes the card, the next one asks what is there
await tapMap(60, -140);
out.closed = await until(`document.querySelector(".mv-card").hidden`);
await sleep(700);       // not a double tap
await tapMap(60, -140);
out.tapped = await until(`!document.querySelector(".mv-card").hidden && /Morning coffee/.test(document.querySelector(".mv-card h3").textContent)`);
out.tappedWords = await text(".mv-card");

// The computer off: the page from the app's own copy, the map and the places from the page's, a change waits
await ev(`fetch("/test/off")`);
await open();
await click('[data-tile="maps"]');
out.away = await until(`document.querySelectorAll(".mv-map .mark").length === 4`, 20000);
out.awayMarks = await marks();
await until(`!!document.querySelector('.maps .af-row[data-own]')`);
await ev(`[...document.querySelectorAll(".maps .af-row[data-own]")].find(r => /Morning coffee/.test(r.textContent)).click()`);
out.awayCard = await until(`/cafe\\.example/.test(document.querySelector(".mv-card")?.textContent || "")`);
await save("Evening tea");
out.renamed = await until(`document.querySelector(".mv-card h3")?.textContent === "Evening tea"`);
out.waiting = await ev(`JSON.parse(localStorage.getItem("nightdrive.maps")).queue.length`);
await sleep(300);
await shot("away");
await click(".mv-light");
await sleep(500);
await shot("light");
out.trouble = await ev(`document.querySelector(".mv-say").hidden ? "" : document.querySelector(".mv-say").textContent`);
await ev(`fetch("/test/on")`);
out.sent = await until(`!JSON.parse(localStorage.getItem("nightdrive.maps")).queue.length`, 40000);
await told("sent");

// Removed, and brought back
await click('.mv-card [data-do="edit"]');
await until(`!!document.querySelector(".mv-edit [data-remove]")`);
await click(".mv-edit [data-remove]");
out.removed = await until(`document.querySelectorAll(".mv-map .mark").length === 3`);
await until(`!JSON.parse(localStorage.getItem("nightdrive.maps")).queue.length`);
await told("removed");
await ev(`[...document.querySelectorAll(".toast button")].at(-1).click()`);
out.back = await until(`document.querySelectorAll(".mv-map .mark").length === 4 && !JSON.parse(localStorage.getItem("nightdrive.maps")).queue.length`);

// Removed again, but the answer is lost on the way, and undone before it is known whether it was done
await ev(`fetch("/test/lose")`);
await ev(`[...document.querySelectorAll(".maps .af-row[data-own]")].find(r => /Evening tea/.test(r.textContent)).click()`);
await click('.mv-card [data-do="edit"]');
await until(`!!document.querySelector(".mv-edit [data-remove]")`);
await click(".mv-edit [data-remove]");
out.unsure = await until(`JSON.parse(localStorage.getItem("nightdrive.maps")).queue[0]?.unsure`);
await told("lost");
await ev(`[...document.querySelectorAll(".toast button")].at(-1).click()`);
out.shown = await until(`document.querySelectorAll(".mv-map .mark").length === 4`);
await ev(`import("/mapsdata.js").then(m => m.load())`);
out.settled = await until(`!JSON.parse(localStorage.getItem("nightdrive.maps")).queue.length`);

// Closed, and opened again before the old map is put away
await ev(`history.back()`);
out.left = await until(`!document.querySelector(".detail.maps")`);
await click('[data-tile="maps"]');
await sleep(1200);
out.again = await until(`document.querySelectorAll(".mv-map .mark").length === 4 && !!document.querySelector(".mv-map canvas")`);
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
class MapsPageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = {"HOME": tmp.name, "XDG_DATA_HOME": str(self.home / "data"), "XDG_CACHE_HOME": str(self.home / "cache"), "NIGHTDRIVE_PLACES_WIFI": ""}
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
        App.off = False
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
            driver = subprocess.Popen([NODE, "--input-type=module", "-e", DRIVE, "drive", str(App.port), str(cdp), str(width), str(height), shots],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
            stop = threading.Timer(90, driver.terminate)
            stop.start()
            last = {}
            try:
                for line in driver.stdout:
                    last = json.loads(line)
                    if "step" in last:
                        steps[last["step"]] = self.names()
                    if last.get("step") == "saved":
                        self.desk("save", given=HARBOUR)
                    if "step" in last:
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

    def check(self, s, steps, wide):
        self.assertEqual([], s["errors"])
        self.assertTrue(s["tile"])
        self.assertEqual(0, s["early"], "Maps' files or services asked for before Maps was opened")
        self.assertTrue(s["map"])
        self.assertEqual(["Home", "Work"], json.loads(s["marks"]))
        self.assertEqual(["Home", "Work"], json.loads(s["side"]))
        self.assertTrue(s["found"])
        self.assertTrue(s["card"])
        self.assertTrue(s["open"], "the search came over the card Enter opened")
        for words in ("Testikahvila", "Café", "Open 24 hours", "Test Street 4", "00100 Testby", "+358 1 23"):
            self.assertIn(words, s["words"])
        self.assertEqual("tel:+358123", s["phone"])
        self.assertEqual("https://cafe.example/menu", s["site"])
        self.assertEqual(["https://maps.apple.com/?daddr=60.170000,24.940000",
                          "https://www.google.com/maps/dir/?api=1&destination=60.170000%2C24.940000"], json.loads(s["apps"]))
        self.assertTrue(s["chosen"], "the app for directions wasn't remembered")
        self.assertTrue(s["saved"])
        usual = [("Home", ""), ("Work", "")]
        self.assertEqual([*usual, ("Morning coffee", "By the window")], steps["saved"], "the desktop's list after a save on the page")
        self.assertTrue(s["theirs"], "one saved at the desk isn't on the page")
        self.assertEqual("Search for a place or address", s["hint"])
        self.assertTrue(s["asked"])
        self.assertEqual(steps["saved"], [n for n in steps["asked"] if n[0] != "Test Harbour"])
        self.assertEqual("Example Street 1, Testby", self.desk("list", "--json")[0]["brief"], "Home was moved by an ordinary search")
        self.assertTrue(s["closed"])
        self.assertTrue(s["tapped"])
        self.assertTrue(s["away"], s["awayMarks"])
        self.assertTrue(s["awayCard"])
        self.assertTrue(s["renamed"])
        self.assertEqual(1, s["waiting"])
        self.assertEqual("", s["trouble"])
        self.assertTrue(s["sent"], "the change made with the computer off never reached it")
        self.assertEqual([*usual, ("Evening tea", ""), ("Test Harbour", "")], steps["sent"])
        self.assertTrue(s["reads"], "a place's words can be selected (#6031)")
        self.assertTrue(s["removed"])
        self.assertEqual([*usual, ("Test Harbour", "")], steps["removed"])
        self.assertTrue(s["back"])
        self.assertEqual([*usual, ("Evening tea", ""), ("Test Harbour", "")], self.names())
        self.assertTrue(s["unsure"])
        self.assertEqual([*usual, ("Test Harbour", "")], steps["lost"], "done, though the page didn't hear so")
        self.assertTrue(s["shown"] and s["settled"])
        self.assertTrue(s["left"])
        self.assertTrue(s["again"], "opened again at once, the map is gone")
        # What the services saw. The app's name for Nominatim isn't among it here: WebKit, the iOS app's, sends the User-Agent a page
        # gives, Chromium its own
        self.assertEqual(set(HOSTS), {h for h, _, _ in Service.asked})
        for host, path, heads in Service.asked:
            self.assertEqual("null", heads.get("Origin"), path)
            self.assertNotIn("Referer", heads)
            self.assertNotIn("Cookie", heads)
        self.assertEqual(1, sum(p.startswith("/lookup") for _, p, _ in Service.asked), "a place's details are kept")
        self.assertEqual(3, sum(h == HOSTS[1] for h, _, _ in Service.asked), "one search for each of the three times typed")
        tiles = [p for _, p, _ in Service.asked if p.endswith(".pbf")]
        self.assertEqual(len(tiles), len(set(tiles)), "a tile was fetched again")

    def test_ipad_landscape(self):
        self.check(*self.drive(1180, 820), True)

    def test_phone(self):
        self.check(*self.drive(390, 844), False)


if __name__ == "__main__":
    unittest.main()
