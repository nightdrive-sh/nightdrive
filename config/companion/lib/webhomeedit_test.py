"""The home's tiles put in order by hand (#5945): a scroll and a tap don't start it, a hold makes them wiggle, Reader
dragged goes first with the others making room, Done ends it, and after a reload the order is the computer's, not the
browser's; a phone's and an iPad's are each their own. With Reduce motion nothing wiggles. The demo's server in a
headless Chromium with touch, driven through DevTools. SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webhomeedit_test.py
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
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height, "reduce" or "move"
DRIVE = r"""
const [, , PORT, CDP, W, H, MOTION] = process.argv;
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
const shot = async name => { if (SHOTS) (await import("node:fs")).writeFileSync(`${SHOTS}/${name}-${W}-${MOTION}.png`,
  Buffer.from((await cmd("Page.captureScreenshot", { format: "png" })).result.data, "base64")); };
const touch = (type, x, y) => cmd("Input.dispatchTouchEvent", { type, touchPoints: type === "touchEnd" ? [] : [{ x, y }] });
const glide = async (a, b, n = 20) => { for (let i = 1; i <= n; i++) { await touch("touchMove", a.x + (b.x - a.x) * i / n, a.y + (b.y - a.y) * i / n); await sleep(16); } };
// The tiles as they are seen: from the top, left to right, whatever the page's own order
const seen = `(() => [...document.querySelectorAll("section.home .tile")].map(e => ({ id: e.dataset.tile, x: e.offsetLeft, y: e.offsetTop }))
  .sort((a, b) => a.y - b.y || a.x - b.x).map(e => e.id))()`;
const mid = id => ev(`(() => { const e = document.querySelector('[data-tile="${id}"]'); e.scrollIntoView({ block: "center" });
  const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
const now = id => ev(`(() => { const r = document.querySelector('[data-tile="${id}"]').getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
const arranging = `document.body.classList.contains("arranging")`;
const ready = `document.querySelectorAll("section.home .tile").length > 8 && !!document.querySelector(".presence")`;
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, screenWidth: +W, screenHeight: +H, deviceScaleFactor: 1, mobile: true });
await cmd("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: MOTION === "reduce" ? "reduce" : "no-preference" }] });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(ready); await sleep(800);
out.before = await ev(seen);
await shot("before");

// A finger that moves at once and then rests scrolls, or does nothing: no wiggling
let p = await now("deck");
await touch("touchStart", p.x, p.y); await glide(p, { x: p.x, y: p.y - 60 }, 6); await sleep(700);
out.scrolling = await ev(arranging);
await touch("touchEnd"); await sleep(300);

// Held: up under the finger, the others wiggling
p = await mid("reader"); await sleep(200);
await touch("touchStart", p.x, p.y); await sleep(300);
out.early = await ev(arranging);
await sleep(400);
out.held = await ev(`({ on: ${arranging}, lifted: document.querySelector(".tile.lifted")?.dataset.tile,
  wiggle: getComputedStyle(document.querySelector('[data-tile="notes"]')).animationName,
  outline: getComputedStyle(document.querySelector('[data-tile="notes"]')).outlineStyle, done: !!document.querySelector(".top .arrange-done") })`);
// ... to the first low place, under Today. On a phone that is off the screen: held at the home's top edge it scrolls there
const top = await ev(`document.querySelector("section.home").getBoundingClientRect().top + 20`);
const under = `document.querySelector('[data-tile="today"]').getBoundingClientRect().bottom + 40`;
let at = p;
if (await ev(`${under} < ${top} + 80`)) {
  await glide(at, at = { x: 60, y: top }); await until(`${under} > ${top} + 120`);
}
await glide(at, at = { x: 60, y: await ev(under) }); await sleep(500);
out.dragged = await ev(seen);                    // the room made before it is let go
const tile = await ev(`(() => { const r = document.querySelector('[data-tile="reader"]').getBoundingClientRect(); return { l: r.left, r: r.right, t: r.top, b: r.bottom }; })()`);
out.under = at.x > tile.l && at.x < tile.r && at.y > tile.t && at.y < tile.b;
await shot("dragging");
await touch("touchEnd"); await sleep(500);
out.dropped = await ev(seen);
out.still = await ev(arranging);
out.clean = await ev(`[...document.querySelectorAll("section.home .tile")].every(e => !e.style.order && !e.style.translate && !e.matches(".lifted, .landing"))`);
// A tap on a tile opens nothing while they wiggle
p = await mid("notes");
await touch("touchStart", p.x, p.y); await touch("touchEnd"); await sleep(400);
out.opened = await ev(`!!document.querySelector("body > .detail")`);
await shot("arranging");
p = await ev(`(() => { const r = document.querySelector(".arrange-done").getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
await touch("touchStart", p.x, p.y); await touch("touchEnd"); await sleep(400);
out.ended = await ev(`!${arranging} && !document.querySelector(".arrange-done") && !!document.querySelector(".presence")`);
// The computer has it: the browser's own storage emptied, as after the app is installed again
await ev(`localStorage.clear()`);
await cmd("Page.reload"); await sleep(300);
await until(ready); await sleep(800);
out.reloaded = await ev(seen);
await shot("after");
// Held again and let go in place: a tap beside the tiles (the bar) ends it, the order as it was
p = await mid("notes");
await touch("touchStart", p.x, p.y); await sleep(700); await touch("touchEnd"); await sleep(500);
out.again = await ev(arranging);
p = await ev(`(() => { const r = document.querySelector(".top").getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + 8 }; })()`);
await touch("touchStart", p.x, p.y); await touch("touchEnd"); await sleep(400);
out.beside = await ev(arranging);
out.last = await ev(seen);
// and a tap opens again
p = await mid("notes");
await touch("touchStart", p.x, p.y); await touch("touchEnd"); await sleep(700);
out.opens = await ev(`!!document.querySelector("body > .detail")`);
// Put in order with the computer out of reach: kept here over a reload, and sent once it answers
await cmd("Network.enable");
await cmd("Network.setBlockedURLs", { urls: ["*/api/home/*"] });
const away = ["tasks", "today", "studio", "deck"];
await ev(`import("/homeorder.js").then(m => m.setOrder(${JSON.stringify(away)}))`); await sleep(300);
out.kept = await ev(`localStorage.getItem("nightdrive.home.order")`);
await cmd("Network.setBlockedURLs", { urls: [] });
await cmd("Page.reload"); await sleep(300);
await until(ready); await until(`!localStorage.getItem("nightdrive.home.order")`);
out.sent = await ev(seen);
// A tile that isn't on the page now keeps its place in the order, and one never placed is last
out.moved = await ev(`import("/homeorder.js").then(m => [m.moved(["a", "gone", "b", "c"], ["c", "a", "b", "new"], "c"),
  m.moved(["a", "b", "gone"], ["a", "new", "b"], "b"), m.moved([], ["b", "a"], "b"),
  m.moved(["tasks", "reader", "deck"], ["today", "tasks", "reader", "deck"], "tasks")])`);
// With the side panel beside it: a tap on an action ends it and runs nothing
if (+W > 600) {
  p = await mid("notes");
  await touch("touchStart", p.x, p.y); await sleep(700); await touch("touchEnd"); await sleep(500);
  p = await ev(`(() => { const r = document.querySelector(".actions .slots").getBoundingClientRect(); return { x: r.left + 60, y: r.top + 30 }; })()`);
  await touch("touchStart", p.x, p.y); await touch("touchEnd"); await sleep(400);
  out.action = await ev(`${arranging} || !!document.querySelector(".scrim")`);
}
// The computer's order not known yet: a hold does nothing
await ev(`import("/api.js").then(m => { m.store.state = { ...m.store.state, home: undefined }; })`);
p = await mid("notes");
await touch("touchStart", p.x, p.y); await sleep(700);
out.unknown = await ev(arranging);
await touch("touchEnd");
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class HomeEditTest(unittest.TestCase):
    # Each size with a browser and a server of its own, all at once: one after another they took most of a minute
    SIZES = {"phone": (390, 844, "move"), "ipad": (1180, 820, "move"), "upright": (820, 1180, "move"),
             "reduced": (390, 844, "reduce")}

    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor(len(cls.SIZES)) as pool:
            cls.runs = {name: pool.submit(cls.drive, *size) for name, size in cls.SIZES.items()}

    @staticmethod
    def drive(width, height, motion, drive=DRIVE):
        """What the page did (drive: webhomesize_test.py has its own), and the orders its computer has after it"""
        state = server.State(True)
        handler = type("Handler", (server.Handler,), {"state": state})
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        handler.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(drive)
                p = subprocess.run([NODE, script, str(handler.port), str(cdp), str(width), str(height), motion],
                                   capture_output=True, text=True, timeout=90)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
                httpd.shutdown()
                httpd.server_close()
        if p.returncode:
            raise AssertionError(p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1]), state.home.orders

    def check(self, name, kind):
        s, orders = self.runs[name].result()
        self.assertFalse(s["scrolling"])
        self.assertFalse(s["early"])
        self.assertTrue(s["held"]["on"] and s["held"]["done"])
        self.assertEqual(s["held"]["lifted"], "reader")
        self.assertEqual(s["before"][:3], ["tasks", "today", "deck"])
        self.assertTrue(s["under"])                                 # the tile is where the finger is
        self.assertIn("reader", s["dropped"][2:3])                  # first of the low ones, under Tasks and Today
        self.assertEqual(s["dragged"], s["dropped"])
        self.assertTrue(s["still"] and s["clean"])                  # let go: they still wiggle, till Done
        self.assertFalse(s["opened"])
        self.assertTrue(s["ended"])
        self.assertEqual(s["reloaded"], s["dropped"])
        self.assertTrue(s["again"])
        self.assertFalse(s["beside"])
        self.assertEqual(s["last"], s["dropped"])
        self.assertTrue(s["opens"])
        self.assertIn("studio", s["kept"])
        self.assertEqual(orders, {kind: ["tasks", "today", "studio", "deck"]})      # the other kind's left alone
        self.assertEqual(s["sent"][2], "studio")
        self.assertEqual(s["moved"], [["c", "a", "gone", "b", "new"], ["a", "gone", "new", "b"], ["b", "a"],
                                      ["today", "tasks", "reader", "deck"]])
        self.assertFalse(s.get("action"))
        self.assertFalse(s["unknown"])
        return s

    def test_phone(self):
        self.assertEqual(self.check("phone", "phone")["held"]["wiggle"], "arrange-wiggle")

    def test_ipad(self):
        self.check("ipad", "pad")

    def test_ipad_upright(self):
        self.check("upright", "pad")

    def test_reduced_motion(self):
        held = self.check("reduced", "phone")["held"]
        self.assertEqual((held["wiggle"], held["outline"]), ("none", "dashed"))


if __name__ == "__main__":
    unittest.main()
