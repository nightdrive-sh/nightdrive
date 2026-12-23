"""The home's tiles reach the screen's bottom edge (#5838): over an iPhone's home indicator they were cut off at an empty
strip, the page's bottom padding. The last tile still scrolls up clear of the strip and of Ask Claude's button, and what
comes over the tiles (a view sliding in, the side drawer and its scrim) covers them to the edge too. The demo's server
in a headless Chromium with an iPhone's safe area, driven through DevTools. SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webhomefoot_test.py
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
const SHOTS = process.env.SHOTS;
const shot = async name => { if (SHOTS) (await import("node:fs")).writeFileSync(`${SHOTS}/${name}-${W}.png`,
  Buffer.from((await cmd("Page.captureScreenshot", { format: "png" })).result.data, "base64")); };
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 2, mobile: true });
await cmd("Emulation.setSafeAreaInsetsOverride", { insets: { top: 59, bottom: 34 } });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('section.home .tile') && !!document.querySelector('.askfab')`);
await ev(`localStorage.clear()`);
await cmd("Page.reload");
await until(`!!document.querySelector('section.home .tile') && !!document.querySelector('.askfab')`);
await sleep(800);
const bottom = s => `document.querySelector(${JSON.stringify(s)}).getBoundingClientRect().bottom`;
out.inset = await ev(`parseFloat(getComputedStyle(document.body).paddingBottom)`);
out.home = await ev(bottom("section.home"));
out.taller = await ev(`document.scrollingElement.scrollHeight - innerHeight`);
await shot("home");
await ev(`document.querySelector('section.home').scrollTop = 1e6`); await sleep(200);
out.last = await ev(`Math.max(...[...document.querySelectorAll('section.home > .tile')].map(t => t.getBoundingClientRect().bottom))`);
out.fab = await ev(`document.querySelector('.askfab').getBoundingClientRect().top`);
await shot("home-end");
await ev(`document.querySelector('section.home').scrollTop = 0`);
await ev(`document.querySelector('.askfab').click()`); await sleep(900);
out.ask = await ev(`!!document.querySelector('.askview')`);
await shot("ask");
await ev(`document.querySelector('.askview .af-back').click()`); await sleep(900);
if (+W <= 600) {
  await ev(`document.querySelector('.side-btn').click()`); await sleep(500);
  out.side = await ev(bottom(".side")); out.scrim = await ev(bottom(".side-scrim"));
  await shot("side");
  await ev(`document.querySelector('.side-btn').click()`); await sleep(500);
}
// Tasks held halfway in: its ground covers the tiles' foot under it
await ev(`document.querySelector('.tile[data-app="tasks"]').click()`);
await until(`document.querySelectorAll('.left > .swiping').length > 0`, 1000);
await ev(`document.getAnimations().forEach(a => { a.pause(); a.currentTime = 100; })`); await sleep(200);
out.under = await ev(bottom("section.home"));
out.view = await ev(`Math.max(...[...document.querySelectorAll('.left > .swiping')].map(v => v.getBoundingClientRect().bottom
  + parseFloat(getComputedStyle(v).boxShadow.match(/0px ([\\d.]+)px 0px 0px/)?.[1] || 0)))`);
await shot("slide");
await ev(`document.getAnimations().forEach(a => a.finish())`); await sleep(400);
await shot("tasks");
await ev(`localStorage.clear()`);
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class HomeFootTest(unittest.TestCase):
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

    def check_foot(self, s, height):
        self.assertEqual(s["inset"], 26)                   # the safe area is there: 34 less 8
        self.assertEqual(s["home"], height)                # the scroller to the screen's edge
        self.assertEqual(s["taller"], 0)                   # and the page itself no higher than the screen
        self.assertLessEqual(s["last"], height - 26)       # the last tile scrolls up clear of the foot
        self.assertTrue(s["ask"])
        self.assertEqual(s["under"], height)               # no jump as a view slides over it
        self.assertGreaterEqual(s["view"], height)

    def test_phone(self):
        s = self.drive(440, 956)
        self.check_foot(s, 956)
        self.assertLess(s["last"], s["fab"])
        self.assertEqual((s["side"], s["scrim"]), (956, 956))

    def test_ipad_portrait(self):
        self.check_foot(self.drive(820, 1180), 1180)


if __name__ == "__main__":
    unittest.main()
