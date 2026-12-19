"""Forge on the page (#5499): with a print under way the home has a Forge card after Now playing, its percent and time
left on it; a tap opens the print's page with the camera ("live" while stills come), the progress, the time left and
ready time, the layers, the nozzle and the bed, and Pause and Stop. Pause turns into Go on; Stop asks first, Cancel
keeps it printing; once stopped the page says nothing prints and the card is gone from the home. Without a print there
is no card at all. The demo's server with its made-up print (forgeview.Demo: nothing reaches a printer) in a headless
Chromium driven through DevTools; FORGE_SHOTS=DIR keeps its pictures, FORGE_CAMERA=FILE gives the camera's still.

    .github/ci/check.py --test config/companion/lib/webforge_test.py
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forgeview  # noqa: E402
import server  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")
FFMPEG = shutil.which("ffmpeg")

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
let id = 0; const wait = new Map();
ws.onmessage = m => { const d = JSON.parse(m.data); if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); } };
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async e => (await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result?.result?.value;
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return true; await sleep(100); } return false; };
const shot = async name => {
  if (!SHOTS) return;
  const r = await cmd("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${SHOTS}/forge-${name}-${W}x${H}.png`, Buffer.from(r.result.data, "base64"));
};
const text = sel => ev(`document.querySelector(${JSON.stringify(sel)})?.textContent.trim() || ""`);
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 2, mobile: true });
await cmd("Page.enable");
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
out.card = await until(`!!document.querySelector('section.home [data-tile="forge"]') && !!document.querySelector('.presence')`);
await sleep(500);
out.order = await ev(`[...document.querySelectorAll('section.home .tile.low')].map(t => t.dataset.tile).slice(0, 2)`);
out.cardLine = await text('[data-tile="forge"] .tile-state');
await shot("home");
await ev(`document.querySelector('[data-tile="forge"]').click()`);
out.page = await until(`!!document.querySelector('.detail.forge .fg-num')`);
out.camera = await until(`document.querySelector('.forge .fg-cam')?.classList.contains('photo')`, 5000);
await sleep(600);
out.name = await text('.forge .af-name');
out.sub = await text('.forge .af-count');
out.live = await text('.forge .fg-live');
out.nums = await ev(`[...document.querySelectorAll('.forge .fg-num')].map(n => [n.querySelector('b').textContent, n.querySelector('span').textContent])`);
out.pct = await text('.forge .fg-pct');
out.buttons = await ev(`[...document.querySelectorAll('.forge .fg-acts [data-do]')].map(b => b.dataset.do)`);
await shot("page");
await ev(`document.querySelector('.forge [data-do="pause"]').click()`);
out.paused = await until(`/^Paused/.test(document.querySelector('.forge .af-count').textContent) && !!document.querySelector('.forge [data-do="resume"]')`);
await sleep(300);
await shot("paused");
await ev(`document.querySelector('.forge [data-do="stop"]').click()`);
out.asked = await until(`/Stop printing Pipe hook/.test(document.querySelector('.sheet')?.textContent || "")`, 3000);
await sleep(300);
await shot("stop");
await ev(`document.querySelector('.sheet .no').click()`);
await sleep(1500);
out.afterCancel = await text('.forge .af-count');
await ev(`document.querySelector('.forge [data-do="stop"]').click()`);
await until(`!!document.querySelector('.sheet .yes')`, 3000);
await ev(`document.querySelector('.sheet .yes').click()`);
out.stopped = await until(`/Nothing is printing/.test(document.querySelector('.forge .fg-info')?.textContent || "")`);
await ev(`history.back()`);
out.home = await until(`!document.querySelector('.detail.forge')`, 3000);
out.gone = await until(`!document.querySelector('section.home [data-tile="forge"]')`);
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE and FFMPEG, "needs Chromium, Node and ffmpeg for a headless page")
class ForgePageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        still = os.environ.get("FORGE_CAMERA")
        if not still:
            still = os.path.join(self.tmp.name, "still.jpg")
            subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=c=0x303438:s=640x360",
                            "-frames:v", "1", still], check=True)
        with open(still, "rb") as f:
            self.still = f.read()

    def tearDown(self):
        self.tmp.cleanup()

    def serve(self, printing):
        state = server.State(True)
        state.forge = forgeview.Demo(on=printing)
        state.forge.camera = lambda: self.still
        server.Handler.state = state
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        httpd.daemon_threads = True
        server.Handler.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)

    def drive(self, width, height):
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(DRIVE)
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), str(width), str(height),
                                    os.environ.get("FORGE_SHOTS", "")], capture_output=True, text=True, timeout=120)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def check(self, s):
        self.assertTrue(s["card"])
        self.assertEqual(["deck", "forge"], s["order"])                 # first of the low cards after Now playing
        self.assertRegex(s["cardLine"], r"^\d+ % · \d+ h( \d+ min)?$")  # "20 % · 1 h 35 min"
        self.assertTrue(s["page"] and s["camera"])
        self.assertEqual("Pipe hook", s["name"])
        self.assertEqual("Printing · 1 copy · PLA", s["sub"])
        self.assertEqual("live", s["live"])
        self.assertRegex(s["pct"], r"^\d+ %$")
        what = [n[1] for n in s["nums"]]
        self.assertRegex(what[0], r"^left · ready \d\d:\d\d$")
        self.assertEqual(["layers", "nozzle", "bed"], what[1:])
        self.assertEqual(["205 °C", "60 °C"], [n[0] for n in s["nums"][2:]])
        self.assertRegex(s["nums"][1][0], r"^\d+ / 90$")
        self.assertEqual(["pause", "stop"], s["buttons"])
        self.assertTrue(s["paused"])
        self.assertTrue(s["asked"])                                     # Stop asks first …
        self.assertTrue(s["afterCancel"].startswith("Paused"))          # … and Cancel leaves it as it was
        self.assertTrue(s["stopped"] and s["home"] and s["gone"])

    def test_phone(self):
        self.serve(True)
        self.check(self.drive(390, 844))

    def test_ipad(self):
        self.serve(True)
        self.check(self.drive(1180, 820))

    def test_no_print_no_card(self):
        self.serve(False)
        cdp_out = self.drive_home_only()
        self.assertFalse(cdp_out)

    def drive_home_only(self):
        """Whether the home drew a Forge card once its other cards are there"""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            cdp = free_port()
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "home.mjs")
                head = DRIVE.split("const out = {};")[0]
                with open(script, "w") as f:
                    f.write(head + r"""
await cmd("Page.enable");
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('section.home [data-tile="sessions"]') && !!document.querySelector('.presence')`);
await sleep(1500);
console.log(JSON.stringify(await ev(`!!document.querySelector('section.home [data-tile="forge"]')`)));
process.exit(0);
""")
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), "390", "844", ""],
                                   capture_output=True, text=True, timeout=60)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
