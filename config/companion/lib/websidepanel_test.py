"""The side panel beside every page of an iPad (web/sidepanel.js, #4991): its button in the top bar in an app's view
too, the view narrowed to its left edge while it is open; open at the computer and closed away by default, the button's
choice kept for each of the two and brought back as Away turns, a reload too; Inbox's Back as the panel turns it to
one pane with a message open. A phone keeps its drawer, closed at first
and untouched by Away. The demo's server in a headless Chromium driven through its DevTools protocol.

    .github/ci/check.py --test config/companion/lib/websidepanel_test.py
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
const load = async () => {
  await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
  await until(`!!document.querySelector('[data-app="inbox"]') && !!document.querySelector('.presence')`);
  await sleep(300);
};
// what shows: the panel (its width), the button's state and whether it can be seen, the view's right edge
const look = `JSON.stringify({ side: document.querySelector('.side').getBoundingClientRect().width,
  over: document.body.classList.contains('side-over'),
  on: document.querySelector('.side-btn').getAttribute('aria-pressed'),
  btn: getComputedStyle(document.querySelector('.side-btn')).visibility,
  view: document.querySelector('body > .detail')?.getBoundingClientRect().right ?? null,
  onePane: document.body.classList.contains('one-pane') })`;
const seen = async () => JSON.parse(await ev(look));
const awayIs = v => until(`document.querySelector('.presence')?.getAttribute('aria-pressed') === '${v}'`);
const setAway = async v => { if (await ev(`document.querySelector('.presence').getAttribute('aria-pressed')`) !== String(v)) {
  await ev(`document.querySelector('.presence').click()`); await awayIs(v); await sleep(200); } };
const button = async () => { await ev(`document.querySelector('.side-btn').click()`); await sleep(200); };
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
// Where things stand, not how they get there: views open in place, without their slide (viewslide.js, #5480)
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await load();
await ev(`localStorage.clear()`);
await setAway(false);
await load();
out.here = await seen();
await ev(`document.querySelector('[data-app="inbox"]').click()`);
await until(`!!document.querySelector('body > .detail')`);
await sleep(300);
out.inView = await seen();
await setAway(true);
out.away = await seen();
await button();
out.awayOpened = await seen();
await setAway(false);
out.backHere = await seen();
await button();
out.hereClosed = await seen();
await setAway(true);
out.awayAgain = await seen();
await setAway(false);
await load();
out.reloaded = await seen();
// Inbox's Back after the panel turns the view to one pane with a message open (a landscape iPad, away: side by side)
await setAway(true);
if ((await seen()).side) await button();  // away's choice above was open
await ev(`document.querySelector('[data-app="inbox"]').click()`);
await until(`!!document.querySelector('.irow')`);
await ev(`document.querySelector('.irow').click()`);
await until(`!!document.querySelector('.inbox.reading')`);
await sleep(300);
await button();
await ev(`history.back()`); await sleep(400);
out.backToList = await ev(`!!document.querySelector('body > .inbox') && !document.querySelector('.inbox.reading')`);
await ev(`document.querySelector('.irow').click()`);
await until(`!!document.querySelector('.inbox.reading')`);
await sleep(300);
await button(); await sleep(300);       // side by side again: the message's step gone with it
out.stepGone = await ev(`!history.state?.msg && !!history.state?.inbox`);
await setAway(false);
await ev(`localStorage.clear()`);
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class SidePanelTest(unittest.TestCase):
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

    def check_ipad(self, width, height):
        s = self.drive(width, height)
        edge = width - 16 - 360            # the body's padding and the panel (the board's gap is the view's padding)
        self.assertEqual(s["here"]["side"], 360)           # at the computer: open
        self.assertEqual(s["here"]["on"], "true")
        self.assertEqual(s["inView"]["btn"], "visible")    # its button in a view's bar too
        self.assertEqual(s["inView"]["view"], edge)        # the view ends at the panel
        self.assertTrue(s["inView"]["onePane"])            # the Inbox's list and message one at a time beside it
        self.assertEqual(s["away"]["side"], 0)             # away: closed, the view the whole width
        self.assertEqual(s["away"]["view"], width)
        self.assertEqual(s["away"]["on"], "false")
        self.assertEqual(s["awayOpened"]["view"], edge)    # the button opens it away too
        self.assertEqual(s["backHere"]["side"], 360)       # here's default again
        self.assertEqual(s["hereClosed"]["side"], 0)
        self.assertEqual(s["awayAgain"]["side"], 360)      # away's choice kept
        self.assertEqual(s["reloaded"]["side"], 0)         # here's choice kept over a reload
        return s

    def test_ipad_landscape(self):
        s = self.check_ipad(1180, 820)
        self.assertFalse(s["away"]["onePane"])             # the whole width: the list and the message side by side
        self.assertTrue(s["backToList"])                   # Back to the list, not out of the Inbox
        self.assertTrue(s["stepGone"])

    def test_ipad_portrait(self):
        self.check_ipad(820, 1180)

    def test_phone(self):
        s = self.drive(390, 844)
        for k in ("here", "inView", "away"):               # the drawer closed at first, whatever Away says
            self.assertFalse(s[k]["over"], k)
            self.assertEqual(s[k]["on"], "false", k)
        self.assertTrue(s["awayOpened"]["over"])           # its button opens it
        self.assertTrue(s["backHere"]["over"])             # and Away turning leaves it as it is


if __name__ == "__main__":
    unittest.main()
