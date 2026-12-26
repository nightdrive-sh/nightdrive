"""The views you write in with the keyboard up, in every shape iOS gives its measures (#6041): in the app upright innerHeight is
as low as the part that shows, turned meanwhile it is the page's, and Safari's is the page's always. html.kb comes in each,
so Deck's player, a task's head and Ask Claude's button make way and the field stands on the keyboard; on its side, where some
110 px are left, the whole field is in them. A page the browser made lower itself, a toolbar and a zoom with two fingers are
no keyboard.

    .github/ci/check.py --test config/companion/lib/webkeyboardviews_test.py
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from floatsearch_test import CHROMIUM, DRIVE as FLOAT, NODE, free_port  # noqa: E402

UP, SIDE = (402, 874), (874, 402)       # an iPhone 18 Pro
SHOWS = {"up": 478, "side": 110}        # measured in the app (iOS 27): what shows over the keyboard
# innerHeight with the keyboard up, by who asks: the part that shows, the page's, and one on its way (after a turn)
INNER = {"app": "h", "safari": "whole()", "turned": "(h + whole()) / 2"}

# DevTools' connection is floatsearch_test.py's
DRIVE = FLOAT[:FLOAT.index("const until =")] + r"""
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return true; await sleep(100); } console.error("never came: " + e); process.exit(3); };
await cmd("Page.enable");
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `(() => {
  const vv = new EventTarget(), whole = () => document.documentElement.clientHeight;
  let h = null, zoom = 1, inner = whole;
  for (const [k, f] of Object.entries({ offsetTop: () => 0, height: () => h ?? whole(), width: () => innerWidth, scale: () => zoom }))
    Object.defineProperty(vv, k, { get: f });
  Object.defineProperty(window, "visualViewport", { get: () => vv });
  Object.defineProperty(window, "innerHeight", { get: () => h === null ? whole() : inner() });
  const say = () => vv.dispatchEvent(new Event("resize"));
  window.keys = { app: height => { h = height; inner = () => ${INNER.app}; say(); }, safari: height => { h = height; inner = () => ${INNER.safari}; say(); },
                  turned: height => { h = height; inner = () => ${INNER.turned}; say(); }, down: () => { h = null; zoom = 1; say(); },
                  zoom: z => { zoom = z; h = whole() / z; say(); } };
  window.seen = q => { const e = [...document.querySelectorAll(q)].find(x => x.getClientRects().length); if (!e) return null;
    const r = e.getBoundingClientRect(); const x = r.left + r.width / 2;
    return { top: r.top, bottom: r.bottom, left: r.left, width: r.width, over: [r.top + 3, r.bottom - 3].every(y => e.contains(document.elementFromPoint(x, y))) }; };
})()` });
const size = ([width, height]) => cmd("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: true });
const VIEWS = {
  ask: [`document.querySelector(".askfab").click()`, ".askview .wr-field", ".askfab"],
  session: [`dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id: "SESSION" }, cancelable: true }))`, ".detail .wr-field", ".askfab"],
  deck: [`document.querySelector('[data-app="deck"]').click(), document.querySelector('.deck [data-section="search"]').click()`, ".deck .af-find input", ".deck .dv-player"],
  task: [`dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4102 }, cancelable: true }))`, ".tk-page .wr-field", ".tk-page .tp-title"] };
const out = {};
for (const [name, [open, field, gives]] of Object.entries(VIEWS)) {
  const o = out[name] = {};
  await size(UP);
  await cmd("Page.navigate", { url: "about:blank" });
  await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
  await until(`!!window.keys && !!document.querySelector('[data-app="deck"]') && !!document.querySelector('[data-act="open"][data-id]') && document.body.classList.contains("has-askfab")`);
  await ev(open);
  if (name === "task") { await until(`!!seen(".tk-page .tp-segs [data-pane='1']")`); await ev(`document.querySelector(".tk-page .tp-segs [data-pane='1']").click()`); }
  await until(`!!seen(${JSON.stringify(field)})`);
  const input = `[...document.querySelectorAll(${JSON.stringify(field)})].map(e => e.matches("input") ? e : e.querySelector("textarea")).find(e => e.getClientRects().length)`;
  const look = async () => { await sleep(120); return JSON.parse(await ev(`JSON.stringify({ kb: document.documentElement.classList.contains("kb"),
    field: seen(${JSON.stringify(field)}), gives: seen(${JSON.stringify(gives)}) })`)); };
  o.before = await look();
  await ev(`${input}.focus()`);
  if (name !== "deck") await ev(`(e => { e.value = "a\\nb\\nc\\nd\\ne\\nf\\ng\\nh\\ni\\nj"; e.dispatchEvent(new Event("input", { bubbles: true })); })(${input})`);
  for (const way of Object.keys(INNER)) for (const [turn, screen] of [["up", UP], ["side", SIDE], ["back", UP]]) {
    await size(screen);
    await ev(`keys.${way}(${SHOWS[turn] || SHOWS.up})`);
    o[`${way}-${turn}`] = await look();
  }
  await ev(`keys.down()`);
  o.down = await look();
}
await ev(`keys.zoom(2)`);
out.zoomed = await ev(`document.documentElement.classList.contains("kb")`);
await ev(`keys.safari(document.documentElement.clientHeight - 90)`);
out.toolbar = await ev(`document.documentElement.classList.contains("kb")`);
await ev(`keys.down()`);
await size([402, 478]);
await ev(`keys.down()`);
out.lower = await ev(`document.documentElement.classList.contains("kb")`);
console.log(JSON.stringify(out));
process.exit(0);
"""


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class KeyboardViewsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state = server.State(True)
        handler = type("Bound", (server.Handler,), {"state": state})
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        handler.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()
        cdp = free_port()
        names = f"const UP = {list(UP)}, SIDE = {list(SIDE)}, SHOWS = {json.dumps(SHOWS)}, INNER = {json.dumps(INNER)};"
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp}",
                                        f"--remote-debugging-port={cdp}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(names + DRIVE.replace("SESSION", "demo-deck"))
                p = subprocess.run([NODE, script, str(handler.port), str(cdp)], capture_output=True, text=True, timeout=120)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
                httpd.shutdown()
                httpd.server_close()
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.seen = json.loads(p.stdout.strip().splitlines()[-1])

    def each(self):
        for name in ("ask", "session", "deck", "task"):
            for way in INNER:
                for turn in ("up", "side", "back"):
                    with self.subTest(view=name, inner=way, turn=turn):
                        yield name, turn, self.seen[name][f"{way}-{turn}"]

    def test_the_keyboard_is_known_and_what_gives_way_is_away(self):
        for name, _, s in self.each():
            self.assertTrue(s["kb"], s)
            self.assertIsNone(s["gives"], s)
        for name in ("ask", "session", "deck", "task"):
            self.assertFalse(self.seen[name]["before"]["kb"])
            self.assertFalse(self.seen[name]["down"]["kb"])
        for name in ("deck", "task"):
            self.assertIsNotNone(self.seen[name]["before"]["gives"], name)
            self.assertIsNotNone(self.seen[name]["down"]["gives"], name)

    def test_the_whole_field_is_over_the_keyboard(self):
        for _, turn, s in self.each():
            shows = SHOWS["side" if turn == "side" else "up"]
            self.assertGreaterEqual(s["field"]["top"], 0, s)
            self.assertLessEqual(s["field"]["bottom"], shows, s)
            self.assertGreater(s["field"]["bottom"], shows - 30, s)
            self.assertTrue(s["field"]["over"], s)
            self.assertLess(s["field"]["bottom"] - s["field"]["top"], 215, s)       # six lines at most, not eight

    def test_turned_the_field_is_as_wide_as_the_screen_lets(self):
        for name in ("session", "task"):
            for way in INNER:
                self.assertGreater(self.seen[name][f"{way}-side"]["field"]["width"], 700, name)
                self.assertEqual(self.seen[name][f"{way}-back"]["field"]["width"], self.seen[name]["before"]["field"]["width"], name)

    def test_what_is_no_keyboard(self):
        self.assertFalse(self.seen["zoomed"])
        self.assertFalse(self.seen["toolbar"])
        self.assertFalse(self.seen["lower"])


if __name__ == "__main__":
    unittest.main()
