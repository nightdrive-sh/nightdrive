"""Ask Claude's floating button and its drawer in Companion (web/askfab.js, ask.js, sheetdrag.js, askpull.js, #5789): the
button on the home and on no view opened from it (#5866); the drawer over a page that stays as it was, closed by a pull,
Back and Escape; a tap opens no microphone and a hold sends what was said; hidden with the keyboard up, dimmed with the
computer off. The demo's server in a headless Chromium driven through its DevTools protocol, a phone's size and an iPad's.

    .github/ci/check.py --test config/companion/lib/askfab_test.py
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")

PULL = r"""
const { goes } = await import(process.argv[1] + "/askpull.js");
console.log(JSON.stringify({
  third: goes(400, 0, 780), little: goes(200, 0, 780), flick: goes(60, 1, 780), twitch: goes(20, 1, 780), up: goes(200, -1, 780),
}));
"""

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
const ev = async e => {
  const r = await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true });
  if (r.result?.exceptionDetails) throw new Error(e + ": " + r.result.exceptionDetails.exception?.description);
  return r.result?.result?.value;
};
const until = async (e, ms = 6000) => { for (let t = 0; t < ms; t += 50) { if (await ev(e)) return true; await sleep(50); } return false; };
const SHOTS = process.env.ASKFAB_SHOTS;      // a folder: pictures of the steps, to look at
const shot = async n => { if (!SHOTS) return;
  const p = await cmd("Page.captureScreenshot", { format: "png" });
  (await import("node:fs")).writeFileSync(`${SHOTS}/${W}-${n}.png`, Buffer.from(p.result.data, "base64")); };
await cmd("Page.enable");
// A made-up recognizer, counted, that hears "play some jazz"; and a visual viewport a keyboard can shrink: __vv(height)
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `(() => {
  window.__recs = 0; window.__pops = 0;
  window.SpeechRecognition = class {
    start() { window.__recs++; setTimeout(() => this.onresult?.({ results: [[{ transcript: "play some jazz" }]] }), 100); }
    stop() { setTimeout(() => this.onend?.(), 20); }
    abort() {} };
  const vv = new EventTarget(); let h = null;
  for (const [k, f] of Object.entries({ offsetTop: () => 0, height: () => h ?? innerHeight, width: () => innerWidth }))
    Object.defineProperty(vv, k, { get: f });
  Object.defineProperty(window, "visualViewport", { get: () => vv });
  window.__vv = height => { h = height; vv.dispatchEvent(new Event("resize")); };
})()` });
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
await cmd("Emulation.setTouchEmulationEnabled", { enabled: true });
const touch = (type, x, y) => cmd("Input.dispatchTouchEvent", { type, touchPoints: type === "touchEnd" ? [] : [{ x, y }] });
const at = async sel => JSON.parse(await ev(`JSON.stringify((() => { const r = document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect();
  return { x: (r.left + r.right) / 2, y: (r.top + r.bottom) / 2, top: r.top, bottom: r.bottom, left: r.left, right: r.right }; })())`));
const press = async (sel, ms = 40) => { const p = await at(sel); await touch("touchStart", p.x, p.y); await sleep(ms); await touch("touchEnd"); };
const pull = async (sel, dy, { end = true, step = 25 } = {}) => {
  const p = await at(sel);
  await touch("touchStart", p.x, p.y);
  for (let i = 1; i <= 10; i++) { await touch("touchMove", p.x, p.y + dy * i / 10); await sleep(step); }
  if (end) await touch("touchEnd");
};
const click = sel => ev(`document.querySelector(${JSON.stringify(sel)}).click()`);
const key = k => ev(`document.dispatchEvent(new KeyboardEvent("keydown", { key: ${JSON.stringify(k)}, bubbles: true }))`);
const back = () => ev(`History.prototype.back.call(history)`);      // the browser's own
const shown = `!!document.querySelector(".askview")`;
const still = `!document.querySelector(".askview")?.getAnimations().length && !document.querySelector(".askfab").getAnimations().length`;
const opened = async () => await until(shown) && await until(still);
const closed = () => until(`!${shown}`, 3000);
const fabShows = `document.querySelector(".askfab").getClientRects().length > 0`;
const out = {};

await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('[data-app="tasks"]') && !!document.querySelector(".askfab")`);
await sleep(700);
out.home = await at(".askfab");
await shot("home");

// Claude at work: a light goes round it (#6203), gone at rest, while it listens, with the computer off and with reduced motion
{
  const lit = async (now, ...cls) => {     // [the light's opacity once settled, its layers that move]
    await ev(`(() => { const b = document.querySelector(".askfab"); b.classList.remove("busy", "on"); b.classList.add(...${JSON.stringify(cls)}); })()`);
    if (now) await sleep(900);
    return JSON.parse(await ev(`JSON.stringify((() => { const g = document.querySelector(".askglow");
      return [getComputedStyle(g).display === "none" ? 0 : +getComputedStyle(g).opacity,
              g.getAnimations({ subtree: true }).filter(a => a.animationName && a.playState === "running").length]; })())`));
  };
  out.glow = { rest: await lit(true), work: await lit(true, "busy"), listen: await lit(true, "busy", "on") };
  await lit(true, "busy");
  await shot("working");
  out.glow.fades = (await lit(false))[0] > 0;      // it ends softly
  await lit(true, "busy");
  // (read at once: the next state says the computer is on)
  out.glow.off = await ev(`(() => { const l = document.body.classList; l.add("machine-off");
    const d = getComputedStyle(document.querySelector(".askglow")).display; l.remove("machine-off"); return d; })()`);
  await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  out.glow.reduced = await lit(true, "busy");
  await cmd("Emulation.setEmulatedMedia", { features: [] });
  await lit(true);
}

// A tap opens it, with no microphone; the home under it stays, whichever way it closes
await ev(`addEventListener("popstate", () => { window.__pops++; })`);     // as the views' own, made after ask.js's
const depth = await ev("history.length");
await press(".askfab");
out.tapped = await opened();
out.recs = await ev("window.__recs");
await shot("drawer");
const top = (await at(".askview")).top;
out.under = await ev(`document.body.classList.contains("at-home") && !!document.querySelector("section.home .tile").offsetHeight`);
const H3 = (+H - top) / 3;
await pull(".askview .dhead", H3 * 0.8, { end: false });
await sleep(150);                    // still before let go: no flick
await shot("half");
out.pulled = Math.round((await at(".askview")).top - top);
await touch("touchEnd");
await sleep(400);
out.stayed = await ev(shown) && Math.abs((await at(".askview")).top - top) < 1;
await pull(".askview .dhead", H3 * 1.6);
out.pulledAway = await closed();
await shot("closed");
await press(".askfab"); await opened();
await back(); out.back = await closed();
await press(".askfab"); await opened();
await key("Escape"); out.escape = await closed();
await press(".askfab"); await opened();
await click(".ask-shade"); out.shade = await closed();
await sleep(100);
out.pops = await ev("window.__pops");              // the views under heard none of the drawer's steps
out.homeStill = await ev(`document.body.classList.contains("at-home") && !history.state?.ask`);
out.deeper = await ev("history.length") - depth;    // each time the same one step

// Words being written are there when it opens again
await press(".askfab"); await opened();
out.field = await ev(`!!document.querySelector(".askview .wrow").getClientRects().length && document.activeElement !== document.querySelector(".askview textarea")`);
{   // a pull that starts on the field leaves the drawer where it is
  const was = (await at(".askview")).top;
  await pull(".askview .wrow textarea", 300, { end: false });
  out.fieldPull = Math.round((await at(".askview")).top - was);
  await touch("touchEnd"); await sleep(400);
  out.fieldPull = [out.fieldPull, await ev(shown)];
}
await ev(`(() => { const a = document.querySelector(".askview textarea"); a.value = "half a request"; a.dispatchEvent(new Event("input", { bubbles: true })); })()`);
await back(); await closed();
await press(".askfab"); await opened();
out.draft = await ev(`document.querySelector(".askview textarea").value`);
await ev(`(() => { const a = document.querySelector(".askview textarea"); a.value = ""; a.dispatchEvent(new Event("input", { bubbles: true })); })()`);
await back(); await closed();

// Held: it listens, and what was said goes to Claude with the drawer open
{
  const p = await at(".askfab");
  await touch("touchStart", p.x, p.y);
  out.heard = await until(`!document.querySelector(".askheard").hidden && document.querySelector(".askheard").textContent.includes("play some jazz")`, 3000);
  await shot("held");
  await touch("touchEnd");
  out.said = await until(`[...document.querySelectorAll(".askview .msg.you")].some(m => m.textContent.includes("play some jazz"))`);
  out.listened = await ev("window.__recs");
  out.quiet = await ev(`document.querySelector(".askheard").hidden`);
}
await opened();
// Held again while Claude works: the words go after a draft in the field, not over it
{
  await until(`import("/askdata.js").then(m => !m.conv.busy)`);
  await ev(`import("/askdata.js").then(m => { m.conv.busy = true; })`);
  const area = `document.querySelector(".askview textarea")`;
  await ev(`${area}.value = "Remind me to"`);
  await ev(`import("/ask.js").then(m => m.say("buy milk"))`);
  out.after1 = await ev(`${area}.value`);
  // ... and those that don't get there come back into it
  await ev(`import("/askdata.js").then(m => { m.conv.busy = false; })`);
  await ev(`${area}.value = ""`);
  await ev(`(() => { const f = fetch; window.fetch = (u, o) => o?.method === "POST" ? Promise.reject(new Error("gone")) : f(u, o); window.__f = f; })()`);
  await ev(`import("/ask.js").then(m => m.say("call Ada"))`);
  await sleep(300);
  out.lost = await ev(`${area}.value`);
  await ev(`window.fetch = window.__f; ${area}.value = ""`);
}
await back(); await closed();

// Over the home alone: not on a view opened from it, from its first frame till it has slid off again
const answered = () => ev(`dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id: "ask" }, cancelable: true }))`);
const atHome = `document.body.classList.contains("at-home") && !document.querySelector("body > .detail, .left > .swiping")`;
out.views = {};
const apps = JSON.parse(await ev(`JSON.stringify([...document.querySelectorAll("section.home > .tile[data-app]")].map(t => t.dataset.app))`));
for (const a of apps.filter(a => a !== "ask")) {
  await click(`section.home > .tile[data-app="${a}"]`);
  const first = await ev(fabShows);
  await sleep(900);
  out.views[a] = [await ev(`!(${atHome})`), first, await ev(fabShows)];
  await shot("view-" + a);
  if (a === "tasks") {
    await click("section.tasks .af-rows [data-view=nightdrive]");      // a project's manager: a conversation with its field
    await until(`document.querySelector(".tk-pmbtn")?.offsetParent`);
    await click(".tk-pmbtn");
    const there = await until(`!!document.querySelector(".tk-app.pmed .tk-pm .tt-log")`); await sleep(700);
    out.views.manager = [there, false, await ev(fabShows)];
    await shot("manager");
    await back(); await sleep(300);
  }
  // (the manager's page may have been a step of its own)
  for (let i = 0; i < 3 && await ev(`!document.body.classList.contains("at-home") || !!document.querySelector("body > .detail:not(.leaving)")`); i++) {
    await back(); await sleep(300);
  }
  out.views[a].push(await until(atHome, 3000) && await until(fabShows, 1000));
}

// The view under the drawer (a tapped notification opens it over any) moves meanwhile: its steps go under the drawer's, which stays, and each closes its own
{
  const state = async () => JSON.parse(await ev("JSON.stringify(history.state)"));
  await click('[data-app="tasks"]'); await until(`!!document.querySelector(".tk-row")`); await sleep(700);
  await answered(); await opened();
  await ev(`history.pushState({ app: "tasks", page: 1 }, "")`);
  await sleep(100);
  const s1 = await state(), open1 = await ev(shown);
  await ev(`history.back()`); await sleep(300);           // the view's own step back
  const s2 = await state(), open2 = await ev(shown);
  await key("Escape"); await closed(); await sleep(100);
  const s3 = await state();
  out.moves = [s1, open1, s2, open2, s3];
}

// Away with the keyboard up. A session's view hasn't it; Escape closes the drawer over that alone
await back(); await until(atHome); await sleep(300);
await ev(`__vv(innerHeight - 300)`); await sleep(200);
out.keyboard = await ev(fabShows);
await ev(`__vv(null)`); await sleep(200);
out.after = await ev(fabShows);
await click('[data-app="sessions"]'); await sleep(700);
await click('.sessions .tile.done [data-act="open"]');
await until(`!!document.querySelector("body > .detail .wrow button")`); await sleep(1300);
out.session = await ev(fabShows);
await shot("session");
await answered(); await opened();
await key("Escape"); await closed(); await sleep(100);
out.sessionStill = await ev(`!!document.querySelector("body > .detail:not(.leaving)")`);

// Another notification while it is open, a picture of its conversation over it: its view, both gone
await answered(); await opened();
await ev(`import("/lightbox.js").then(m => m.openPictures([{ url: "/icon.png", name: "icon" }]))`);
await ev(`(() => { const id = document.querySelector('.sessions .tile.ask [data-act="open"]').dataset.id;
  dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id }, cancelable: true })); })()`);
out.notified = await closed() && await until(`document.querySelector("body > .detail:not(.leaving) .dfoot .qs")`) && await ev(`!!document.querySelector("body > .detail:not(.leaving)") && !!history.state?.detail && !history.state.ask && !document.querySelector(".lbox")`);
await sleep(1300);
await shot("question");
out.onQuestion = await ev(fabShows);

// The computer off: dimmed, and a tap only says so; with the Hub's Ask Claude there (askdata.js) it isn't
await back();
await until(`!document.querySelector("body > .detail")`);
await back(); await until(atHome); await sleep(300);
// (the next state would say it is on again: off.js)
await ev(`(() => { const l = document.body.classList; l.add("machine-off");
  l.toggle = (c, on) => c === "machine-off" ? true : DOMTokenList.prototype.toggle.call(l, c, on); })()`);
const dim = `+getComputedStyle(document.querySelector(".askfab svg")).opacity`;
out.dim = await ev(dim);
await press(".askfab", 600); await sleep(300);
out.offOpened = await ev(shown);
out.offRecs = await ev("window.__recs") - out.listened;
out.offSaid = await ev(`document.querySelector(".toast")?.textContent || ""`);
await shot("off");
await ev(`document.body.classList.add("hub-ask")`);
out.hub = await ev(dim);
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(NODE, "needs Node for the page's modules")
class PullTest(unittest.TestCase):
    def test_pull(self):
        p = subprocess.run([NODE, "--input-type=module", "-e", PULL, os.path.abspath(WEB)],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), {
            "third": True, "little": False, "flick": True, "twitch": False, "up": False})


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class AskFabTest(unittest.TestCase):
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
                                   capture_output=True, text=True, timeout=120)
            finally:
                browser.terminate()
                browser.wait(10)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def check(self, width, height):
        s = self.drive(width, height)
        self.assertLess(height - s["home"]["bottom"], 40)
        glow = s["glow"]
        self.assertEqual(glow["work"], [0.8, 2])
        self.assertTrue(glow["fades"])
        self.assertEqual(glow["off"], "none")
        for still in ("rest", "listen", "reduced"):
            self.assertEqual(glow[still][0], 0, still)
        for paused in ("rest", "reduced"):
            self.assertEqual(glow[paused][1], 0, paused)
        self.assertTrue(s["tapped"] and s["under"])
        self.assertEqual(s["recs"], 0)                          # a tap opens no microphone
        self.assertGreater(s["pulled"], 50)                     # it follows the finger
        for way in ("stayed", "pulledAway", "back", "escape", "shade", "homeStill"):
            self.assertTrue(s[way], way)
        self.assertEqual(s["pops"], 0)
        self.assertEqual(s["deeper"], 1)
        self.assertTrue(s["field"])                             # there at once, no keyboard by itself
        self.assertEqual(s["fieldPull"], [0, True])
        self.assertEqual(s["draft"], "half a request")
        self.assertTrue(s["heard"] and s["said"] and s["quiet"])
        self.assertEqual(s["listened"], 1)
        self.assertEqual(s["after1"], "Remind me to buy milk")
        self.assertEqual(s["lost"], "call Ada")
        self.assertEqual(s["moves"], [{"app": "tasks", "page": 1, "ask": True}, True,
                                      {"app": "tasks", "ask": True}, True, {"app": "tasks"}])
        self.assertLessEqual({"tasks", "manager", "sessions", "inbox", "notes"}, set(s["views"]))
        for name, (opened, first, there, *home) in s["views"].items():
            with self.subTest(view=name):
                self.assertTrue(opened)
                self.assertFalse(first or there)
                self.assertTrue(all(home))                      # and back with the home
        self.assertFalse(s["session"] or s["onQuestion"])
        self.assertFalse(s["keyboard"])
        self.assertTrue(s["after"] and s["sessionStill"] and s["notified"])
        self.assertLess(s["dim"], 0.5)
        self.assertFalse(s["offOpened"])
        self.assertEqual(s["offRecs"], 0)
        self.assertIn("is off", s["offSaid"])
        self.assertEqual(s["hub"], 1)

    def test_phone(self):
        self.check(390, 844)

    def test_ipad(self):
        self.check(1180, 820)


if __name__ == "__main__":
    unittest.main()
