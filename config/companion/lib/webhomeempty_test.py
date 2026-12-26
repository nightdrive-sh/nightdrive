"""The home's tall tiles with nothing in them (#5937): on a phone Tasks and Today are their head and one line, the same in
both, where each was a tall empty box; with rows they are as tall as those, and with only tomorrow's events Today has its
rows. On an iPad they still fill the row. The demo's server in a headless Chromium, driven through DevTools, its answers
emptied in the page. SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webhomeempty_test.py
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
await cmd("Page.enable");
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 2, mobile: true });
// The page's answers as the case has them: no tasks, no events, or tomorrow's alone. The rest is the demo's
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `(() => {
  const real = window.fetch;
  window.fetch = async (url, ...rest) => {
    const r = await real(url, ...rest), kind = sessionStorage.getItem("case"), path = String(url);
    const tasks = /^\\/api\\/tasks(\\?|$)/.test(path), today = path === "/api/calendar/today";
    const review = /^\\/api\\/today(\\?|$)/.test(path);       // what the day has besides events (#6026)
    if (!kind || kind === "full" || !(tasks || today || review) || !r.ok) return r;
    const a = await r.json();
    if (review) return new Response(JSON.stringify({ ...a, tasks: [], needs: [], quick: [], suggestions: [], sessions: [],
      mail: { total: 0, threads: [] }, inbox: { unread: 0, messages: [] } }), { status: 200, headers: { "Content-Type": "application/json" } });
    if (tasks && a.tasks) a.tasks = [];
    if (today) a.events = kind === "tomorrow" ? a.events.filter(e => e.start.slice(0, 10) > a.from) : [];
    return new Response(JSON.stringify(a), { status: 200, headers: { "Content-Type": "application/json" } });
  };
})()` });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('section.home .tile')`);
for (const kind of ["full", "empty", "tomorrow"]) {
  await ev(`localStorage.clear(); sessionStorage.setItem("case", "${kind}")`);
  await cmd("Page.reload");
  await sleep(300);
  await until(`!!document.querySelector('[data-tile="tasks"] .tile-body > *') && !!document.querySelector('[data-tile="today"] .tile-body > *')`);
  await sleep(700);
  out[kind] = await ev(`Object.fromEntries(["tasks", "today"].map(t => {
    const el = document.querySelector('[data-tile="' + t + '"]'), line = el.querySelector(".nt-empty, .td-none");
    const box = el.getBoundingClientRect(), range = document.createRange();
    if (line) range.selectNodeContents(line);
    const text = line && range.getBoundingClientRect();
    return [t, { height: Math.round(box.height), rows: el.querySelectorAll(".tk-row, .td-row").length,
      line: line ? line.textContent : "", left: text ? Math.round(text.left - box.left) : 0,
      under: text ? Math.round(box.bottom - text.bottom) : 0 }];
  }))`);
  await shot(kind);
}
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class HomeEmptyTest(unittest.TestCase):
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

    def test_phone(self):
        s = self.drive(440, 956)
        tasks, today = s["empty"]["tasks"], s["empty"]["today"]
        self.assertEqual((tasks["line"], today["line"]), ("Nothing needs you", "Nothing today"))
        for tile in (tasks, today):
            self.assertLess(tile["height"], 120)           # the head and a line
            self.assertLess(tile["under"], 30)             # no empty box below it
        self.assertEqual(tasks["left"], today["left"])
        for tile in s["full"].values():                    # with rows: as before
            self.assertGreater(tile["rows"], 0)
            self.assertGreaterEqual(tile["height"], 180)
        self.assertGreater(s["tomorrow"]["today"]["rows"], 0)
        self.assertGreaterEqual(s["tomorrow"]["today"]["height"], 180)

    def test_ipad_fills_the_row(self):
        s = self.drive(1180, 820)
        for tile in s["empty"].values():
            self.assertGreaterEqual(tile["height"], 280)


if __name__ == "__main__":
    unittest.main()
