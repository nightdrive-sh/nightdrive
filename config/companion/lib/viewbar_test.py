"""The top bar stays at the top of what shows when iOS moves the screen to a focused field (web/viewbar.css, #4994):
iOS moves the part that shows (the visual viewport) down to the field, with the keyboard and with a hardware keyboard's
floating shortcut bar alike. A session's view and Tasks' project manager follow it (keyboard.js's --vtop); the bar,
in the page, went up with the move, and in its place showed the page behind (the sessions' tiles). Chromium can't move
its visual viewport as iOS does, so a stand-in visualViewport reports the move, and the test asks what is at each
height of the part that shows: the bar's buttons at its top, the view's title under it, nothing of the page behind.
The demo's server, at an iPad's size and a phone's.

    .github/ci/check.py --test config/companion/lib/viewbar_test.py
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
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return true; await sleep(100); } return false; };
await cmd("Page.enable");
// iOS's visual viewport, moved by hand: __vv(top, height) as iOS reports a move to a field
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `(() => {
  const vv = new EventTarget(); let top = 0, h = null;
  for (const [k, f] of Object.entries({ offsetTop: () => top, pageTop: () => top, height: () => h ?? innerHeight,
      width: () => innerWidth, offsetLeft: () => 0, pageLeft: () => 0, scale: () => 1 }))
    Object.defineProperty(vv, k, { get: f });
  Object.defineProperty(window, "visualViewport", { get: () => vv });
  window.__vv = (t, height) => { top = t; h = height; vv.dispatchEvent(new Event("resize")); vv.dispatchEvent(new Event("scroll")); };
})()` });
// What shows at each height of the moved part (y in the page = its top + y on the screen): the bar, a view, the page
// behind ("behind": an element of the home, the sessions or the tasks' list outside the view; the page's own ground,
// its padding, is "ground")
const SEEN = `(top, view) => { const out = [];
  for (let y = 2; y < 200; y += 6) {
    const el = document.elementFromPoint(innerWidth / 2 + 40, top + y);
    out.push(!el ? "none" : el === document.body || el === document.documentElement ? "ground" : el.closest(".top") ? "bar" : el.closest(view) ? "view" : "behind");
  }
  return out.join(" "); }`;
const geo = view => `JSON.stringify({ bar: document.querySelector('.top').getBoundingClientRect().top,
  barShown: getComputedStyle(document.querySelector('.top')).display !== 'none',
  view: document.querySelector('${view}').getBoundingClientRect().top,
  barBottom: document.querySelector('.top').getBoundingClientRect().bottom })`;
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
// Where things stand, not how they get there: views open in place, without their slide (viewslide.js, #5480)
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('[data-act="open"][data-id]')`);
await sleep(300);
const home = JSON.parse(await ev(`JSON.stringify(document.querySelector('.board').getBoundingClientRect())`));

// A session's view: iOS moves the screen 70 down (a hardware keyboard's shortcut bar: no kb), then 300 with the keyboard
await ev(`(id => dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id }, cancelable: true })))(document.querySelector('[data-act="open"][data-id]').dataset.id)`);
await until(`!!document.querySelector('body > .detail')`);
await sleep(300);
for (const [name, t, h] of [["still", 0, null], ["shortcuts", 70, +H - 100], ["keyboard", 300, +H - 400]]) {
  await ev(`__vv(${t}, ${h})`); await sleep(200);
  out["session_" + name] = { seen: await ev(`(${SEEN})(${t}, 'body > .detail')`), geo: JSON.parse(await ev(geo("body > .detail"))), top: t };
}
await ev(`__vv(0, null)`); await sleep(200);
out.boardBack = JSON.parse(await ev(`JSON.stringify(document.querySelector('.board').getBoundingClientRect())`)).top === home.top;
await ev(`document.querySelector('body > .detail').dispatchEvent(new CustomEvent("leave"))`);
await until(`!document.querySelector('body > .detail')`);

// Tasks › a project's manager
await ev(`document.querySelector('[data-app="tasks"]').click()`);
const project = `document.querySelector('.af-sec:not(.af-more) ~ .tk-view')`;   // the first project's list
await until(`!!${project}`);
await ev(`${project}.click()`);
await until(`!!document.querySelector('.tk-pmbtn') && document.querySelector('.tk-pmbtn').style.display !== 'none' && document.querySelector('.tk-pmbtn').offsetParent`);
await ev(`document.querySelector('.tk-pmbtn').click()`);
await until(`!!document.querySelector('.tk-app.pmed .tk-pm .tt-log')`);
await sleep(400);
await ev(`document.querySelector('.tk-pm .wrow textarea').focus()`);      // the keyboard is its field's (keyboardpage.js)
const left = JSON.parse(await ev(`JSON.stringify(document.querySelector('.tk-pm').getBoundingClientRect())`)).left;
for (const [name, t, h] of [["shortcuts", 70, +H - 100], ["keyboard", 300, +H - 400]]) {
  await ev(`__vv(${t}, ${h})`); await sleep(200);
  out["pm_" + name] = { seen: await ev(`(${SEEN})(${t}, '.tk-pm')`), geo: JSON.parse(await ev(geo(".tk-pm"))), top: t,
    left: JSON.parse(await ev(`JSON.stringify(document.querySelector('.tk-pm').getBoundingClientRect())`)).left === left };
}
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class ViewBarTest(unittest.TestCase):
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

    def check(self, seen, wide):
        for key in ("session_still", "session_shortcuts", "session_keyboard", "pm_shortcuts", "pm_keyboard"):
            with self.subTest(key):
                s, g = seen[key], seen[key]["geo"]
                self.assertNotIn("behind", s["seen"], s)        # nothing of the page behind, anywhere at the top
                if wide:
                    # the bar's buttons at the top of what shows, the view right under them
                    self.assertTrue(s["seen"].startswith(("bar", "view")), s["seen"])
                    self.assertIn("bar", s["seen"], s)
                    self.assertLess(abs(g["bar"] - s["top"] - 16), 3, g)
                    self.assertEqual(round(g["barBottom"]), round(g["view"]), g)
                else:
                    self.assertLessEqual(g["view"], s["top"] + 1, g)   # a phone's view keeps the whole screen
                if key.startswith("pm_"):
                    self.assertTrue(s["left"])                 # where it was across
        self.assertTrue(seen["boardBack"])                    # the page under the view where it was

    def test_ipad(self):
        self.check(self.drive(1180, 820), True)

    def test_phone(self):
        self.check(self.drive(390, 844), False)


if __name__ == "__main__":
    unittest.main()
