"""Claude's thread on a phone runs the screen's width (#5658): a session's view and a Tasks run's thread lay their
messages on the page's own ground, without the boxed panel (its border and card background) around them, so the text
is wider; the side padding stays, and an iPad keeps the panel as it was. On a phone the messages' words are a step
larger too, in Ask Claude's drawer as well (#5888). The demo's server in a headless Chromium,
at a phone's width (390) and an iPad's (820); THREAD_SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webthread_test.py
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
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return true; await sleep(100); } return false; };
const shot = async name => {
  if (!SHOTS) return;
  const r = await cmd("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${SHOTS}/${name}-${W}.png`, Buffer.from(r.result.data, "base64"));
};
// A thread's box and its widest message, against the screen: its frame, its ground and the text's edges; and the size
// of Claude's words and of yours
const look = sel => `(() => { const b = document.querySelector('${sel}'), s = getComputedStyle(b), r = b.getBoundingClientRect();
  const m = [...b.querySelectorAll('.msg:not(.you):not(.from):not(.tool)')].map(e => e.getBoundingClientRect()).sort((x, y) => y.width - x.width)[0];
  return JSON.stringify({ border: s.borderTopWidth, bg: s.backgroundColor, page: getComputedStyle(document.body).backgroundColor,
    sizes: [".claude", ".you"].map(k => b.querySelector(".msg" + k)).map(e => e && getComputedStyle(e).fontSize + "/" + getComputedStyle(e).lineHeight),
    left: m && Math.round(m.left), right: m && Math.round(innerWidth - m.right), text: m && Math.round(m.width), box: Math.round(r.width) }); })()`;
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `localStorage.setItem("companion.side.here", "hidden");
  localStorage.setItem("companion.side.away", "hidden");` });
await cmd("Page.enable");
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
// A session's view
await until(`!!document.querySelector('[data-act="open"][data-id]')`);
await ev(`(id => dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id }, cancelable: true })))(document.querySelector('[data-act="open"][data-id]').dataset.id)`);
await until(`!!document.querySelector('body > .detail .log .msg')`);
await sleep(600);
out.session = JSON.parse(await ev(look("body > .detail .log")));
await shot("session");
await ev(`document.querySelector('body > .detail').dispatchEvent(new CustomEvent("leave"))`);
await until(`!document.querySelector('body > .detail')`);
// A Tasks run's thread: its Claude pane (on a phone, the switch's Claude)
await ev(`dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4101 }, cancelable: true }))`);
await until(`!!document.querySelector('.tk-page .tp-segs [data-pane="1"]')`);
await ev(`document.querySelector('.tk-page .tp-segs [data-pane="1"]').click()`);
await until(`!!document.querySelector('.tk-page .tt-log .msg')`);
await sleep(600);
out.run = JSON.parse(await ev(look(".tk-page .tt-log")));
await shot("run");
// Ask Claude's drawer, a question asked and answered (the demo's)
await ev(`import("/ask.js").then(m => m.openAsk())`);
await until(`!!document.querySelector('.askview .log')`);
await sleep(600);
out.ask = JSON.parse(await ev(look(".askview .log")));
await shot("ask");
console.log(JSON.stringify(out));
process.exit(0);
"""

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class ThreadTest(unittest.TestCase):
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
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), str(width), str(height), os.environ.get("THREAD_SHOTS", "")],
                                   capture_output=True, text=True, timeout=90)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def check(self, seen, phone):
        for key in ("session", "run"):
            with self.subTest(key):
                s = seen[key]
                self.assertIsNotNone(s["text"], s)                  # a reply of Claude's to measure
                if phone:
                    self.assertEqual(s["border"], "0px", s)         # no frame
                    self.assertIn(s["bg"], ("rgba(0, 0, 0, 0)", s["page"]), s)   # on the page's ground
                    # the text the screen's width but for the side padding: off the edges, not far in
                    self.assertGreaterEqual(min(s["left"], s["right"]), 12, s)
                    self.assertLessEqual(max(s["left"], s["right"]), 24, s)
                else:
                    self.assertEqual(s["border"], "1px", s)         # the iPad's panel as it was
                    self.assertNotIn(s["bg"], ("rgba(0, 0, 0, 0)", s["page"]), s)

    def sizes(self, seen, size):
        """Every thread's words in one size, Claude's and yours (#5888)."""
        for key in ("session", "run", "ask"):
            with self.subTest(key):
                got = [s for s in seen[key]["sizes"] if s]
                self.assertTrue(got, seen[key])
                self.assertEqual(set(got), {size}, seen[key])

    def test_ipad(self):
        seen = self.drive(820, 1180)
        self.check(seen, False)
        self.sizes(seen, "14px/21.7px")

    def test_phone(self):
        seen = self.drive(390, 844)
        self.check(seen, True)
        self.sizes(seen, "15px/23.25px")


if __name__ == "__main__":
    unittest.main()
