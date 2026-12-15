"""The home page never pans sideways (#5231): a phone's closed side drawer (web/sidepanel.css) waited past the screen's
right edge, and though hidden it still widened the page, so a swipe to the left slid the tiles off and left them there.
A swipe now leaves the page in place, with the drawer closed or open, and the drawer still opens and closes. An iPad's
panel beside the tiles is checked too. The demo's server in a headless Chromium with touch, driven through DevTools.

    .github/ci/check.py --test config/companion/lib/webhomepan_test.py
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

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height
DRIVE = r"""
const [, , PORT, CDP, W, H] = process.argv;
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
// A finger from the right half of the screen to the left, at the tiles' height, as the user's swipe
const swipe = async () => {
  await cmd("Input.synthesizeScrollGesture", { x: Math.round(W * 0.8), y: Math.round(H * 0.6), xDistance: -Math.round(W * 0.7),
    yDistance: 0, gestureSourceType: "touch", speed: 1200 });
  await sleep(400);
  pans.push(await ev(`(window.scrollBy(400, 0), document.body.scrollLeft += 400, Math.round(window.scrollX + document.body.scrollLeft))`));
  await ev(`window.scrollTo(0, 0); document.body.scrollLeft = 0`);
};
const pans = [];
// Where the page is: how far it scrolled sideways, how much wider than the screen it is, the first tile's left edge
const look = `JSON.stringify({ scrollX: Math.round(window.scrollX + (document.scrollingElement?.scrollLeft || 0)),
  wider: document.scrollingElement.scrollWidth - document.scrollingElement.clientWidth,
  bodyWider: document.body.scrollWidth - document.body.clientWidth,
  tile: Math.round(document.querySelector('section.home .tile').getBoundingClientRect().left),
  over: document.body.classList.contains('side-over') })`;
const seen = async () => JSON.parse(await ev(look));
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
await cmd("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('section.home .tile') && !!document.querySelector('.presence')`);
await ev(`localStorage.clear()`);
await cmd("Page.reload");
await until(`!!document.querySelector('section.home .tile') && !!document.querySelector('.presence')`);
await sleep(500);
out.before = await seen();
await swipe();
out.swiped = await seen();
await ev(`document.querySelector('.side-btn').click()`); await sleep(400);
out.opened = await seen();
await swipe();
out.openSwiped = await seen();
await ev(`document.querySelector('.side-btn').click()`); await sleep(400);
out.closed = await seen();
await swipe();
out.closedSwiped = await seen();
await ev(`localStorage.clear()`);
out.pans = pans;
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class HomePanTest(unittest.TestCase):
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

    def check_still(self, s):
        left = s["before"]["tile"]
        for k in ("before", "swiped", "opened", "openSwiped", "closed", "closedSwiped"):
            self.assertEqual(s[k]["wider"], 0, k)          # nothing wider than the screen: nowhere to pan to
            self.assertEqual(s[k]["bodyWider"], 0, k)
            self.assertEqual(s[k]["scrollX"], 0, k)
            self.assertEqual(s[k]["tile"], left, k)        # the tiles where they were
        self.assertEqual(s["pans"], [0, 0, 0])             # nor does a scroll sideways move it (Chromium's touch doesn't)

    def test_phone(self):
        s = self.drive(390, 844)
        self.check_still(s)
        self.assertFalse(s["before"]["over"])              # the drawer still opens and closes with its button
        self.assertTrue(s["opened"]["over"])
        self.assertFalse(s["closed"]["over"])

    def test_ipad_portrait(self):
        self.check_still(self.drive(820, 1180))


if __name__ == "__main__":
    unittest.main()
