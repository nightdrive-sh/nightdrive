"""An Inbox message's pictures over the whole screen (web/lightbox.js, #4993): a tap opens one, a pinch zooms, one
finger then moves it, a double tap fits it again, a sideways swipe goes to the next, and a swipe down, ×, Back or Esc
closes it with the message where it was. The demo's server and its first message (two pictures), driven with touch
through Chromium's DevTools protocol at an iPad's size and a phone's.

    .github/ci/check.py --test config/companion/lib/weblightbox_test.py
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
import server  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")
MSG = "20261120-101500-a3f1"

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height
DRIVE = r"""
const [, , PORT, CDP, W, H] = process.argv;
let list = [], last = null;
for (let i = 0; i < 100 && !list.some(t => t.type === "page"); i++) {
  try { const j = await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json(); if (Array.isArray(j)) list = j; else last = j; } catch (e) { last = String(e.cause || e); }
  await new Promise(r => setTimeout(r, 100));
}
if (!list.some(t => t.type === "page")) { console.error("no page from DevTools:", JSON.stringify(last)); process.exit(2); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map();
ws.onmessage = m => { const d = JSON.parse(m.data); if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); } };
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async e => (await cmd("Runtime.evaluate", { expression: e, returnByValue: true })).result?.result?.value;
const touch = (type, pts) => cmd("Input.dispatchTouchEvent", { type, touchPoints: pts.map(([x, y], i) => ({ x, y, id: i })) });
const drag = async (pts) => { await touch("touchStart", [pts[0]]); for (const p of pts.slice(1)) { await touch("touchMove", [p]); await sleep(16); } await touch("touchEnd", []); await sleep(400); };
const line = (x0, y0, dx, dy, n = 10) => Array.from({ length: n + 1 }, (_, k) => [x0 + dx * k / n, y0 + dy * k / n]);
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return true; await sleep(100); } return false; };
const open = `!!document.querySelector('.lbox')`, place = `document.querySelector('.lb-n').textContent`;
const zoomed = `document.querySelector('.lbox').classList.contains('zoomed')`;
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
await cmd("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('[data-app="inbox"]')`);
await ev(`document.querySelector('[data-app="inbox"]').click()`);
await until(`!!document.querySelector('.irow[data-id="MSG"]')`);
await ev(`document.querySelector('.irow[data-id="MSG"]').click()`);
await until(`!!document.querySelector('.ipic img')?.complete`);
await sleep(300);
await ev(`(b => b.scrollTop = b.scrollHeight)(document.querySelector('.ibody'))`);
await sleep(200);
out.scroll = await ev(`document.querySelector('.ibody').scrollTop`);
out.state = await ev(`JSON.stringify(history.state)`);
// Where the picture shows: at an iPad's size the message's end is reached with the picture's top under the header, and a
// tap a fixed way from that top hit the header (#5808). Read at each tap, as the page may have moved since the last
const spot = `(() => { const p = document.querySelector('.ipic'), r = p.getBoundingClientRect(), v = document.querySelector('.ibody').getBoundingClientRect();
  const x = r.x + r.width / 2, y = (Math.max(r.top, v.top) + Math.min(r.bottom, v.bottom)) / 2;
  return JSON.stringify({ x, y, hit: p.contains(document.elementFromPoint(x, y)) }); })()`;
const tap = async () => {
  const s = JSON.parse(await ev(spot));
  if (!s.hit) { console.error("the picture isn't where the tap goes:", JSON.stringify(s)); process.exit(3); }
  await touch("touchStart", [[s.x, s.y]]); await touch("touchEnd", []); await sleep(400);
};
await tap();
out.opened = await ev(open) && await ev(place);
const mx = W / 2, my = H / 2;
await touch("touchStart", [[mx - 30, my], [mx + 30, my]]);
for (let k = 1; k <= 10; k++) { await touch("touchMove", [[mx - 30 - k * 10, my], [mx + 30 + k * 10, my]]); await sleep(16); }
await touch("touchEnd", []); await sleep(400);
out.pinched = await ev(zoomed);
const t0 = await ev(`document.querySelector('.lb-slide img').style.transform`);
await drag(line(mx, my, 60, 30));
out.panned = await ev(`document.querySelector('.lb-slide img').style.transform`) !== t0;
for (let k = 0; k < 2; k++) { await touch("touchStart", [[mx, my]]); await touch("touchEnd", []); await sleep(100); }
await sleep(400);
out.fitted = !(await ev(zoomed));
await drag(line(mx + W / 3, my, -W / 2, 0));
out.swiped = await ev(place);
await drag(line(mx, my, 0, 250));
out.dropped = !(await ev(open));
out.scrollAfter = await ev(`document.querySelector('.ibody').scrollTop`);
out.stateAfter = await ev(`JSON.stringify(history.state)`);
await tap(); await ev(`document.querySelector('.lb-close').click()`); await sleep(400);
out.closeButton = !(await ev(open)) && await ev(`JSON.stringify(history.state)`) === out.state;
await tap(); await ev(`history.back()`); await sleep(400);
out.back = !(await ev(open)) && await ev(`!!document.querySelector('.ibody')`);
await tap(); await cmd("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 }); await sleep(400);
out.esc = !(await ev(open)) && await ev(`!!document.querySelector('.ibody')`);
// a second finger in a sideways swipe: the track back in place once they let go
await tap();
await touch("touchStart", [[mx + 100, my]]);
for (let k = 1; k <= 5; k++) { await touch("touchMove", [[mx + 100 - k * 20, my]]); await sleep(16); }
await touch("touchStart", [[mx, my], [mx + 60, my + 40]]);
await touch("touchEnd", []); await sleep(500);
out.settled = await ev(`document.querySelector('.lb-track').style.transform`);
await ev(`document.querySelector('.lb-close').click()`); await sleep(400);
// a view opening from a tapped notification: the viewer goes, its step with it
await tap();
await ev(`dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id: "card" }, cancelable: true }))`);
await sleep(300);
out.otherView = !(await ev(open)) && await ev(`JSON.stringify(history.state)`) === out.state;
// turned (an iPad upright) while it is open: closing it leaves the message open
await tap();
await cmd("Emulation.setDeviceMetricsOverride", { width: +H, height: +W, deviceScaleFactor: 1, mobile: true });
await sleep(400);
await ev(`document.querySelector('.lb-close').click()`); await sleep(500);
out.turned = !(await ev(open)) && await ev(`!!document.querySelector(".reading")`);
console.log(JSON.stringify(out));
process.exit(0);
""".replace("MSG", MSG)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page driven by touch")
class LightboxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.Handler.state = server.State(True)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.httpd.daemon_threads = True
        server.Handler.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        threading.Thread(target=server.Handler.state.loop, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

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
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), str(width), str(height)],
                                   capture_output=True, text=True, timeout=90)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def check(self, seen):
        self.assertEqual(seen["opened"], "1 / 2")
        self.assertTrue(seen["pinched"])
        self.assertTrue(seen["panned"])
        self.assertTrue(seen["fitted"])
        self.assertEqual(seen["swiped"], "2 / 2")
        self.assertTrue(seen["dropped"])
        self.assertEqual(seen["scrollAfter"], seen["scroll"])     # the message where it was
        self.assertEqual(seen["stateAfter"], seen["state"])       # the viewer's history step gone with it
        self.assertTrue(seen["closeButton"])
        self.assertTrue(seen["back"])
        self.assertTrue(seen["esc"])
        self.assertEqual(seen["settled"], "translateX(0px)")
        self.assertTrue(seen["otherView"])
        self.assertTrue(seen["turned"])

    def test_ipad(self):
        self.check(self.drive(1180, 820))

    def test_phone(self):
        self.check(self.drive(390, 844))


if __name__ == "__main__":
    unittest.main()
