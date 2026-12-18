"""Deck's Queue on the page (#5434): a tap on a queued track plays it now, as Enter on it in the desktop's Deck
(plugins/deck/app/Player.qml playQueued): the tracks before it leave the queue, the tapped one is Now playing (its row
lit, the player's bar its title) and the queue left is what came after it. The demo's server in a headless Chromium
driven through DevTools, on a phone (the sections in the drawer) and an iPad; DECK_SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webdeckqueue_test.py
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
  writeFileSync(`${SHOTS}/${name}-${W}x${H}.png`, Buffer.from(r.result.data, "base64"));
};
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
await cmd("Page.enable");
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('section.home [data-tile="deck"]') && !!document.querySelector('.presence')`);
await sleep(300);
await ev(`document.querySelector('[data-tile="deck"] .tile-state, [data-tile="deck"]').click()`);
out.opened = await until(`!!document.querySelector('.deck [data-section="queue"]')`);
await ev(`document.querySelector('.deck [data-section="queue"]').click()`);
out.listed = await until(`document.querySelectorAll('.deck .dv-qrow').length === 2`);
await sleep(300);
const seen = `JSON.stringify({ now: document.querySelector('.deck .dk-row.on b')?.textContent || "",
  queue: [...document.querySelectorAll('.deck .dv-qrow b')].map(b => b.textContent),
  bar: document.querySelector('.deck .dv-player')?.textContent || "",
  tap: (r => r ? Math.round(r.height) : 0)(document.querySelector('.deck .dv-qrow [data-jump]')?.getBoundingClientRect()) })`;
out.before = await ev(seen);
await shot("queue");
const want = await ev(`document.querySelectorAll('.deck .dv-qrow b')[1]?.textContent || ""`);
await ev(`document.querySelectorAll('.deck .dv-qrow')[1]?.querySelector('[data-jump]')?.click()`);
out.jumped = await until(`document.querySelector('.deck .dk-row.on b')?.textContent === ${JSON.stringify(want)}
  && !document.querySelector('.deck .dv-qrow')`, 6000);
// The player's bar is the state's deck, pushed once the computer's state is asked again
out.barCaught = await until(`(document.querySelector('.deck .dv-player')?.textContent || "").includes(${JSON.stringify(want)})`, 6000);
out.after = await ev(seen);
await shot("jumped");
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class DeckQueuePageTest(unittest.TestCase):
    def setUp(self):
        # A fresh demo each time: the jump empties its queue
        server.Handler.state = server.State(True)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.httpd.daemon_threads = True
        server.Handler.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        threading.Thread(target=server.Handler.state.loop, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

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
                                    os.environ.get("DECK_SHOTS", "")], capture_output=True, text=True, timeout=90)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def check(self, s):
        self.assertTrue(s["opened"] and s["listed"])
        before, after = json.loads(s["before"]), json.loads(s["after"])
        self.assertEqual(2, len(before["queue"]))
        self.assertGreaterEqual(before["tap"], 44)                  # a finger's target
        self.assertTrue(s["jumped"])
        # The tapped track plays, lit as Now playing and in the bar; the one before it left the queue unplayed
        self.assertEqual(before["queue"][1], after["now"])
        self.assertNotEqual(before["now"], after["now"])
        self.assertIn(after["now"], after["bar"])
        self.assertEqual([], after["queue"])

    def test_phone(self):
        self.check(self.drive(390, 844))

    def test_ipad(self):
        self.check(self.drive(1180, 820))


if __name__ == "__main__":
    unittest.main()
