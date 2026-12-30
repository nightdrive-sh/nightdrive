"""The search floating at a list's foot (web/floatsearch.js, #4995) in Inbox, Notes and Deck's Search: a capsule about
80 % of the list's width in its middle, near its bottom, inside the view (never over the side panel beside it), the
list's end padded clear of it; on the keyboard while it is up (a stand-in visualViewport, as iOS reports it); and the
search working as before: Inbox and Notes as you type, Deck on Enter or the magnifier, × and Escape emptying it, the
view left open. The demo's server in a headless Chromium driven through its DevTools protocol, at a phone's size and
an iPad's both ways.

    .github/ci/check.py --test config/companion/lib/floatsearch_test.py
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
KB = 300    # the stand-in keyboard's height

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height
DRIVE = r"""
const [, , PORT, CDP, W, H, KB] = process.argv;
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
await cmd("Page.enable");
// iOS's visual viewport, made smaller by hand as the keyboard does: __vv(height)
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `(() => {
  const vv = new EventTarget(); let h = null;
  for (const [k, f] of Object.entries({ offsetTop: () => 0, pageTop: () => 0, height: () => h ?? innerHeight,
      width: () => innerWidth, offsetLeft: () => 0, pageLeft: () => 0, scale: () => 1 }))
    Object.defineProperty(vv, k, { get: f });
  Object.defineProperty(window, "visualViewport", { get: () => vv });
  window.__vv = height => { h = height; vv.dispatchEvent(new Event("resize")); };
})()` });
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
const home = async () => {
  await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
  await until(`!!document.querySelector('[data-app="inbox"]')`);
  await sleep(300);
};
// Where the field is, against what it floats in, the view and its list
const geo = `JSON.stringify((() => { const f = document.querySelector('.af-find'), r = f.getBoundingClientRect();
  const box = f.closest('.af-float').getBoundingClientRect(), view = document.querySelector('body > .detail').getBoundingClientRect();
  const l = f.closest('.af-float').querySelector('.af-list');
  return { left: r.left, right: r.right, bottom: r.bottom, top: r.top, boxLeft: box.left, boxRight: box.right, boxBottom: box.bottom,
           viewRight: view.right, pad: parseFloat(getComputedStyle(l).paddingBottom),
           go: !!f.querySelector('.fs-go .g'), clear: getComputedStyle(f.querySelector('.fs-clear')).display,
           atGo: document.elementFromPoint(r.left + 25, (r.top + r.bottom) / 2)?.closest('.fs-go') != null }; })())`;
const type = async words => ev(`(() => { const i = document.querySelector('.af-find input'); i.focus(); i.value = ${JSON.stringify(words)};
  i.dispatchEvent(new Event('input', { bubbles: true })); })()`);
const count = sel => ev(`document.querySelectorAll('${sel}').length`);
const out = {};
for (const app of ["inbox", "notes", "deck"]) {
  await home();
  await ev(`document.querySelector('[data-app="${app}"]').click()`);
  await until(`!!document.querySelector('body > .detail')`);
  await sleep(600);
  if (app === "deck") { await ev(`document.querySelector('[data-section="search"]').click()`); await sleep(300); }
  // The view has come to its place, which takes a slow machine longer: its magnifier is there, with nothing over it
  await until(`(() => { const g = JSON.parse(${geo}); return g.go && g.atGo; })()`);
  const o = out[app] = {};
  o.geo = JSON.parse(await ev(geo));
  await ev(`__vv(innerHeight - ${KB})`); await sleep(200);
  o.kb = JSON.parse(await ev(geo));
  await ev(`__vv(null)`); await sleep(200);
  if (app === "inbox") {
    o.before = await count('.irow');
    await type("deck"); await until(`document.querySelectorAll('.irow').length < ${o.before}`);
    o.found = await count('.irow');
    o.typed = JSON.parse(await ev(geo)).clear;
    await ev(`document.querySelector('.fs-clear').click()`); await until(`document.querySelectorAll('.irow').length >= ${o.before}`);
    o.cleared = await count('.irow');
    await type("deck"); await until(`document.querySelectorAll('.irow').length < ${o.before}`);
    await ev(`document.querySelector('.af-find input').dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))`);
    await until(`document.querySelectorAll('.irow').length >= ${o.before}`);
    o.escaped = await count('.irow');
    o.open = await ev(`!!document.querySelector('body > .inbox')`);
    // words typed, the view closed and opened again before their delay: the new one isn't searched for them
    await type("deck");
    await ev(`document.querySelector('body > .inbox').dispatchEvent(new Event('leave'))`);
    await until(`!document.querySelector('body > .inbox')`, 2000);
    await ev(`document.querySelector('[data-app="inbox"]').click()`);
    await until(`!!document.querySelector('body > .inbox .irow')`);
    await sleep(800);
    o.reopened = await count('.irow');
  } else if (app === "notes") {
    o.before = await count('.nrow');
    await type("pulla"); await until(`document.querySelectorAll('.nrow').length < ${o.before}`);
    o.found = await count('.nrow');
    await ev(`document.querySelector('.fs-clear').click()`); await until(`document.querySelectorAll('.nrow').length >= ${o.before}`);
    o.cleared = await count('.nrow');
  } else {
    await type("the"); await sleep(600);
    o.typing = await count('[data-artist]');           // not as you type: Spotify's search is asked on Enter
    await ev(`document.querySelector('.fs-go').click()`);
    await until(`document.querySelectorAll('[data-artist]').length > 0`, 4000);
    o.found = await count('[data-artist]');
    o.title = await ev(`document.querySelector('body > .deck .af-name').textContent`);   // still Search (#4983), not Shelf
    o.kept = await ev(`document.querySelector('.af-find input').value`);
    await ev(`document.querySelector('.fs-clear').click()`); await sleep(300);
    o.cleared = await count('[data-artist]');           // × empties the page too, not only the field
  }
}
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class FloatSearchTest(unittest.TestCase):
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
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), str(width), str(height), str(KB)],
                                   capture_output=True, text=True, timeout=120)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def check(self, width, height):
        s = self.drive(width, height)
        for app in ("inbox", "notes", "deck"):
            g, kb = s[app]["geo"], s[app]["kb"]
            box = g["boxRight"] - g["boxLeft"]
            self.assertAlmostEqual(g["right"] - g["left"], box * 0.8, delta=2, msg=app)       # ~80 % wide
            self.assertAlmostEqual(g["left"] - g["boxLeft"], g["boxRight"] - g["right"], delta=2, msg=app)  # centred
            self.assertTrue(0 < g["boxBottom"] - g["bottom"] < 40, app)                       # at the list's foot
            self.assertLessEqual(g["right"], g["viewRight"], app)                              # not over the side panel
            self.assertGreaterEqual(g["pad"], g["bottom"] - g["top"] + (g["boxBottom"] - g["bottom"]), app)  # last row clear
            self.assertTrue(g["go"] and g["atGo"], app)                                        # the magnifier shows, on top
            self.assertEqual(g["clear"], "none", app)                                          # no × while empty
            self.assertLessEqual(kb["bottom"], height - KB, app)                               # on the keyboard
            self.assertGreater(kb["bottom"], height - KB - 60, app)
        i, n, d = s["inbox"], s["notes"], s["deck"]
        self.assertLess(i["found"], i["before"])            # Inbox searches as you type
        self.assertNotEqual(i["typed"], "none")             # its × once there are words
        self.assertEqual(i["cleared"], i["before"])         # × brings the whole list back
        self.assertEqual(i["escaped"], i["before"])         # Escape too, the view left open
        self.assertTrue(i["open"])
        self.assertEqual(i["reopened"], i["before"])
        self.assertLess(n["found"], n["before"])
        self.assertEqual(n["cleared"], n["before"])
        self.assertEqual(d["typing"], 0)                    # Deck: on Enter or the magnifier only
        self.assertGreater(d["found"], 0)
        self.assertEqual(d["title"], "Search")
        self.assertEqual(d["kept"], "the")
        self.assertEqual(d["cleared"], 0)

    def test_phone(self):
        self.check(390, 844)

    def test_ipad_landscape(self):
        self.check(1180, 820)

    def test_ipad_portrait(self):
        self.check(820, 1180)


if __name__ == "__main__":
    unittest.main()
