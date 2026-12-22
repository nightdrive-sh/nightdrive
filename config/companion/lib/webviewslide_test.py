"""Views come and go as an iPhone app's pages do (#5480, web/viewslide.js, web/pageslide.js): an app's view opened from
the home slides in from the right while the home moves a third to the left behind it, ← slides it off again (its view
still there till it has gone), a view over the whole screen (Inbox) the same over the page, and a message over Inbox's
list on a phone too, over a picture of the list. The swipe back on that message goes back to the list: before, it slid
the whole Inbox off and left it there, out of sight. On an iPad a view sliding in stays clear of the side panel beside
it, and with Reduce motion nothing moves. After review: a message open while the panes change (side by side, then
one pane as the side panel opens) is still a page the swipe takes back one step, not the whole view left off the
screen; a column view opened again while it slides off comes in whole; and a note closed with its ← slides off as
the note, not an empty page. The browser's own swipe back (WKWebView's in the app, #5517) is followed by no slide of
the page's own, and a view slow to paint its first frame slides in from the edge. The demo's server in a headless
Chromium with touch, driven through DevTools; each slide is held a moment into it to be
measured, by the page itself as it begins (a DevTools call later it could be over: a busy machine takes longer for one
than the slide's 500 ms, #5750), and a step waits for what moves to end, not for a time.

    .github/ci/check.py --test config/companion/lib/webviewslide_test.py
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

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height, "reduce", "edges" or ""
DRIVE = r"""
const [, , PORT, CDP, W, H, REDUCE] = process.argv;
let list = [];
for (let i = 0; i < 600 && !list.some(t => t.type === "page"); i++) {
  try { const j = await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json(); if (Array.isArray(j)) list = j; } catch { }
  await new Promise(r => setTimeout(r, 100));
}
if (!list.some(t => t.type === "page")) { console.error("no page from DevTools"); process.exit(2); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map(); const errors = [];
ws.onmessage = m => {
  const d = JSON.parse(m.data);
  if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); }
  if (d.method === "Runtime.exceptionThrown") errors.push(d.params.exceptionDetails.exception?.description || "exception");
};
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async e => {
  const r = await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true });
  if (r.result?.exceptionDetails) errors.push(r.result.exceptionDetails.exception?.description || e);
  return r.result?.result?.value;
};
const until = async (e, ms = 30000) => { for (let t = 0; t < ms; t += 50) { if (await ev(e)) return true; await sleep(50); }
  errors.push(`never came: ${e}`); return false; };
// The slides (Web Animations; not CSS transitions such as Deck's bar). While __hold is set, one that begins is held that
// many ms into it (viewslide.js's painted() plays only those still at their start); go lets them on, to their end
const sliding = `document.getAnimations().filter(a => a instanceof CSSTransition === false && a instanceof CSSAnimation === false)`;
const HOLD = `{ const animate = Element.prototype.animate;
  Element.prototype.animate = function (...args) {
    const a = animate.apply(this, args);
    if (window.__hold) { a.pause(); a.currentTime = window.__hold; }
    return a;
  }; }`;
const held = async (click, there) => { await ev(`window.__hold = 120, ${click}`); if (there) await until(there); return ev(`${sliding}.length`); };
const play = `window.__hold = 0, ${sliding}.forEach(a => a.play())`;
// Nothing moves any more, and what a slide leaves behind is gone; ms: what may begin only a moment after the click
const settle = async (ms = 200) => {
  await sleep(ms);
  await until(`!${sliding}.length && !document.querySelector(".swiping, .leaving, .vs-ghost") && !document.querySelector(".detail.inbox")?.style.transform`);
};
const go = async () => { await ev(`${play}, true`); await settle(); };
const box = s => `(() => { const e = document.querySelector(${JSON.stringify(s)}); if (!e || !e.getClientRects().length) return null;
  const r = e.getBoundingClientRect(); return { x: Math.round(r.left), w: Math.round(r.width) }; })()`;
const look = async () => JSON.parse(await ev(`JSON.stringify({
  tasks: ${box("section.tasks")}, home: ${box("section.home")}, top: ${box(".top")}, left: ${box(".left")},
  inbox: ${box(".detail.inbox")}, page: ${box(".detail.inbox .af-main:not(.vs-ghost)")}, ghost: ${box(".vs-ghost")},
  leaving: !!document.querySelector(".detail.leaving"), details: document.querySelectorAll(".detail").length,
  reading: !!document.querySelector(".detail.inbox.reading"), swiping: document.querySelectorAll(".swiping").length,
  appTasks: document.body.classList.contains("app-tasks"), atHome: document.body.classList.contains("at-home"),
  inboxTf: document.querySelector(".detail.inbox")?.style.transform || "",
  sideHit: (() => { const s = document.querySelector(".side"); if (!s || !s.getClientRects().length) return null;
    const r = s.getBoundingClientRect(); return !!document.elementFromPoint(r.left + 30, r.top + r.height / 2)?.closest(".side"); })(),
  slides: ${sliding}.length })`));
// ← in Inbox is a step back in the history: it leaves a moment after the click
const inboxLeft = `!document.querySelector('.detail.inbox:not(.leaving)')`;
const back = `[...document.querySelectorAll('.detail:not(.leaving) [data-back], .vh-home, .top .home-btn')]
  .filter(b => b.offsetParent && getComputedStyle(b).visibility !== 'hidden').at(-1).click()`;
const out = {};
await cmd("Runtime.enable");
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: +W < 700 });
await cmd("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
if (REDUCE === "reduce") await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
// The browser's own swipe back (WKWebView's, Safari's), as WebKit tells it: the real popstate replaced by one that says
// the browser has slid the page already
await cmd("Page.enable");
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: HOLD });
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `addEventListener("popstate", e => {
  if (!window.__ua || e.__re) return;
  e.stopImmediatePropagation();
  const f = new PopStateEvent("popstate", { state: e.state });
  Object.defineProperty(f, "hasUAVisualTransition", { value: true });
  f.__re = true; window.__ua = false; dispatchEvent(f);
}, true);` });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('section.home .tile') && !!document.querySelector('.presence')`);
await sleep(600);
out.rest = await look();

const tp = (type, x) => cmd("Input.dispatchTouchEvent", { type, touchPoints: /End|Cancel/.test(type) ? [] : [{ x, y: Math.round(H / 2) }] });
const swipeBack = async () => {
  await tp("touchStart", 4);
  for (let x = 20; x <= Math.round(W * 0.85); x += 30) { await tp("touchMove", x); await sleep(16); }
  await tp("touchEnd"); await settle(600);
};
// The view's x (its transform's) at each painted frame for ms after run, and to the end of a slide still going then; gone: until
// it is no longer there
const frames = (sel, ms, run, gone = false) => ev(`new Promise(res => { const out = [], t0 = performance.now();
  const x = () => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null;
    const m = getComputedStyle(e).transform; return Math.round(m === "none" ? 0 : new DOMMatrix(m).m41); };
  const tick = () => { const t = performance.now() - t0; out.push([Math.round(t), x()]);
    if (t < ${ms} || t < 20000 && (${sliding}.length || ${gone} && x() !== null)) requestAnimationFrame(tick); else res(JSON.stringify(out)); };
  ${run}; tick(); })`).then(JSON.parse);
if (REDUCE === "ua") {
  const inbox = `document.querySelector('.tile[data-app=inbox]').click()`;
  // Tasks in the page's column on a phone: its slide's keyframes, and where it stands once in
  out.columnKf = await ev(`document.querySelector('.tile[data-app=tasks]').click(),
    document.querySelector('section.tasks').getAnimations().map(a => a.effect.getKeyframes().map(k => [k.transform, k.clipPath || ""]))`);
  await settle();
  out.columnLeft = await ev(`document.querySelector('section.tasks').getBoundingClientRect().left`);
  await ev(back); await settle();
  // Inbox opened with a heavy first frame, as a phone's new view has (its rows laid out, pictures decoded)
  // A busy machine drops frames of its own, the slide's first ones too: then once more, where a wrong start is wrong again
  for (let n = 0; n < 5; n++) {
    if (n) { await ev(back); await until(inboxLeft); await settle(); }
    out.heavy = await frames(".detail.inbox", 700,
      `${inbox}; requestAnimationFrame(() => { const e = performance.now() + 200; while (performance.now() < e); })`);
    if (out.heavy.find(([, x]) => x !== null && x < W)?.[1] > W * 0.85) break;
  }
  // the browser's swipe back has taken it off: what its popstate does
  out.uaBack = await frames(".detail.inbox", 400, `window.__ua = true; history.back()`, true);
  out.uaGone = await look();
  // the same where WebKit doesn't say so: a touch from the left edge the browser took, then its step back
  await ev(inbox); await settle();
  await tp("touchStart", 4); await tp("touchCancel", 4);
  out.edgeBack = await frames(".detail.inbox", 400, `history.back()`, true);
  out.edgeGone = await look();
  // a message over Inbox's list on a phone: the browser's swipe back from it shows the list with no slide of its own
  await ev(inbox); await settle();
  await until(`!!document.querySelector('.irows [data-id]')`);
  await ev(`document.querySelector('.irows [data-id]').click()`);
  await until(`!!document.querySelector('.detail.inbox.reading')`); await settle();
  await ev(`window.__ua = true; history.back()`); await sleep(60);
  await until(`!document.querySelector('.detail.inbox.reading')`);
  out.msgBack = await look();
  // and ← a moment later still slides
  await sleep(200);
  out.arrowSlides = await held(back, inboxLeft);
  out.errors = errors;
  console.log(JSON.stringify(out));
  process.exit(0);
}
if (REDUCE === "edges") {
  // Tasks opened again while it slides off home
  await ev(`document.querySelector('.tile[data-app=tasks]').click()`); await settle();
  await held(back);
  await ev(`${play}, document.querySelector('.tile[data-app=tasks]').click()`); await settle();
  out.reopened = await look();
  out.reopenedInert = await ev(`document.querySelector('section.tasks').inert`);
  await ev(back); await settle();
  // Inbox side by side (the side panel closed), a message, then one pane (the panel opened), and the swipe back
  if (W > 700) {
    await ev(`document.querySelector('.tile[data-app=inbox]').click()`); await settle();
    await ev(`document.body.classList.contains('side-beside') && document.querySelector('.side-btn').click()`); await settle();
    out.wideBefore = await ev(`!document.body.classList.contains('one-pane')`);
    await until(`!!document.querySelector('.irows [data-id]')`);
    await ev(`document.querySelector('.irows [data-id]').click()`);
    await until(`!!document.querySelector('.detail.inbox.reading')`); await settle();
    await ev(`document.querySelector('.side-btn').click()`); await settle();
    out.onePane = await ev(`document.body.classList.contains('one-pane')`);
    await swipeBack();
    out.panesSwiped = await look();
    await ev(`document.querySelector('.detail.inbox').dispatchEvent(new CustomEvent("leave"))`); await settle();
  } else {
    // Notes on a phone: a note, then its ←: the picture sliding off is the note's
    await ev(`document.querySelector('.tile[data-app=notes]').click()`); await settle();
    await until(`!!document.querySelector('.nrow[data-id]')`);
    await ev(`document.querySelector('.nrow[data-id]').click()`);
    await until(`!!document.querySelector('.detail.notes.reading')`); await settle();
    out.noteText = await ev(`document.querySelector('.detail.notes .af-pane').innerText.trim().slice(0, 40)`);
    await held(`document.querySelector('.detail.notes .nback').click()`, `!!document.querySelector('.vs-ghost')`);
    out.noteGhost = await ev(`document.querySelector('.vs-ghost')?.innerText || ""`);
  }
  out.errors = errors;
  console.log(JSON.stringify(out));
  process.exit(0);
}

// Tasks in the column, and home again
out.tasksSlides = await held(`document.querySelector('.tile[data-app=tasks]').click()`); out.tasksIn = await look(); await go(); out.tasksOpen = await look();
out.homeSlides = await held(back); out.homeIn = await look(); await go(); out.homeBack = await look();

// Inbox over the whole screen, a message over its list, the swipe back from it, and out
out.inboxSlides = await held(`document.querySelector('.tile[data-app=inbox]').click()`); out.inboxIn = await look(); await go(); out.inboxOpen = await look();
await until(`!!document.querySelector('.irows [data-id]')`);
out.msgSlides = await held(`document.querySelector('.irows [data-id]').click()`, `!!document.querySelector('.detail.inbox.reading')`); out.msgIn = await look(); await go(); out.msgOpen = await look();
await swipeBack();
out.swiped = await look();
out.outSlides = await held(back, inboxLeft); out.inboxOut = await look(); await go(); out.inboxGone = await look();
out.errors = errors;
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class ViewSlideTest(unittest.TestCase):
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

    def drive(self, width, height, mode=""):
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
                                    mode], capture_output=True, text=True, timeout=180)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        s = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(s["errors"], [])
        return s

    def check_after(self, s):
        """However it moved, each step ends where it did before: nothing left moving, nothing left behind"""
        self.assertTrue(s["tasksOpen"]["appTasks"])
        self.assertEqual(s["tasksOpen"]["home"], None)                 # the home hidden under Tasks once it is in
        self.assertEqual(s["tasksOpen"]["tasks"]["x"], s["rest"]["home"]["x"])
        self.assertTrue(s["homeBack"]["atHome"])
        self.assertFalse(s["homeBack"]["appTasks"])
        self.assertEqual(s["homeBack"]["tasks"], None)
        self.assertEqual(s["homeBack"]["home"], s["rest"]["home"])     # the tiles where they were
        self.assertEqual(s["inboxOpen"]["details"], 1)
        self.assertEqual(s["inboxGone"]["details"], 0)
        for k in ("tasksOpen", "homeBack", "inboxOpen", "msgOpen", "swiped", "inboxGone"):
            self.assertEqual(s[k]["swiping"], 0, k)
            self.assertEqual(s[k]["slides"], 0, k)
            self.assertEqual(s[k]["ghost"], None, k)                   # the list's picture is out of the page

    def test_phone(self):
        s = self.drive(390, 844)
        self.check_after(s)
        w = 390
        # Tasks in: part way across, the home and its top bar behind it, moved left
        t = s["tasksIn"]
        self.assertGreater(s["tasksSlides"], 0)
        self.assertTrue(0 < t["tasks"]["x"] < w, t)
        self.assertLess(t["home"]["x"], s["rest"]["home"]["x"])
        self.assertLess(t["top"]["x"], s["rest"]["top"]["x"])
        # ← home: Tasks still there, sliding off, the home coming back from the left
        h = s["homeIn"]
        self.assertTrue(h["appTasks"] and h["atHome"], h)
        self.assertTrue(0 < h["tasks"]["x"] < w, h)
        self.assertLess(h["home"]["x"], s["rest"]["home"]["x"])
        # Inbox over the whole page, the page moved left behind it
        i = s["inboxIn"]
        self.assertTrue(0 < i["inbox"]["x"] < w, i)
        self.assertEqual(s["inboxOpen"]["inbox"]["x"], 0)
        # a message: the page slides in over the list's picture, which moves left
        m = s["msgIn"]
        self.assertGreater(s["msgSlides"], 0)
        self.assertTrue(m["reading"])
        self.assertTrue(0 < m["page"]["x"] < w, m)
        self.assertIsNotNone(m["ghost"])
        self.assertLess(m["ghost"]["x"], 0)
        self.assertEqual(s["msgOpen"]["page"]["x"], s["inboxOpen"]["page"]["x"])     # in the list's place
        # the swipe back from the message: the list, in the Inbox still in sight (it was left off the screen)
        sw = s["swiped"]
        self.assertFalse(sw["reading"])
        self.assertEqual(sw["details"], 1)
        self.assertEqual(sw["inboxTf"], "")
        self.assertEqual(sw["inbox"]["x"], 0)
        # ← out of Inbox: it slides off, marked leaving, then it is gone
        o = s["inboxOut"]
        self.assertTrue(o["leaving"])
        self.assertTrue(0 < o["inbox"]["x"] < w, o)

    def test_ipad(self):
        s = self.drive(1180, 820)
        self.check_after(s)
        # the side panel beside the view: never under it while it slides in or out
        for k in ("tasksIn", "homeIn", "inboxIn", "inboxOut"):
            self.assertTrue(s[k]["sideHit"], k)
        self.assertLess(s["inboxIn"]["left"]["x"], s["rest"]["left"]["x"])     # the column behind Inbox moves left

    def test_reduced_motion(self):
        s = self.drive(390, 844, "reduce")
        self.check_after(s)
        for k in ("tasksSlides", "homeSlides", "inboxSlides", "msgSlides", "outSlides"):
            self.assertEqual(s[k], 0, k)
        self.assertFalse(s["inboxOut"]["leaving"])
        self.assertEqual(s["inboxOut"]["details"], 0)

    def test_reopened_while_leaving(self):
        s = self.drive(390, 844, "edges")
        r = s["reopened"]
        self.assertTrue(r["appTasks"])
        self.assertEqual(r["swiping"], 0)
        self.assertEqual(r["slides"], 0)
        self.assertEqual(r["home"], None)
        self.assertIsNotNone(r["tasks"])
        self.assertFalse(s["reopenedInert"])
        # the note's ←: what slides off is the note, not the emptied page
        self.assertTrue(s["noteText"])
        self.assertIn(s["noteText"][:20], s["noteGhost"])

    def test_browser_swipe_back_slides_once(self):
        """The app's back swipe is WKWebView's own (#5517): it slides the view off with the finger, and its step back
        closed the view with a slide of its own, the same slide a second time. Now the view goes at once, the popstate
        saying the browser slid it (hasUAVisualTransition) or the edge touch the browser took (touchcancel) before it.
        And a view whose first frame is slow to paint slides in from the right edge, not from part way across. Fails
        before #5517 (the view slid off again after the browser's swipe)"""
        s = self.drive(390, 844, "ua")
        w = 390
        # the column's view on a phone (Tasks, Sessions) slides uncut from just past the screen's edge: cut at the
        # page's padding, WebKit's clip lagged its transform and a dark strip of it slid the other way
        (kf,) = s["columnKf"]
        self.assertEqual([c for _, c in kf], ["", ""], kf)
        self.assertEqual(float(kf[0][0][len("translateX("):-len("px)")]) + s["columnLeft"], w, kf)
        for k in ("uaBack", "edgeBack"):
            moved = [x for _, x in s[k][1:] if x is not None and 0 < x < w]
            self.assertEqual(moved, [], (k, s[k]))                  # no frame of it sliding off
            self.assertEqual(s[k][-1][1], None, k)                  # gone
        for k in ("uaGone", "edgeGone"):
            self.assertEqual(s[k]["details"], 0, k)
            self.assertEqual(s[k]["slides"], 0, k)
        m = s["msgBack"]
        self.assertFalse(m["reading"])                              # back to the list
        self.assertEqual(m["details"], 1)
        self.assertEqual(m["slides"], 0)
        self.assertEqual(m["ghost"], None)
        self.assertGreater(s["arrowSlides"], 0)                     # ← slides as before
        # the slow first frame: the first frame after it is the start (at the right edge), and it slides from there.
        # Chromium starts an animation's clock after such a frame anyway, so this holds there before #5517 too: the
        # failing case is WebKit's (Playwright WebKit's frames on the task, first seen at 31 of 390 px)
        xs = [x for _, x in s["heavy"] if x is not None]
        seen = next(i for i, x in enumerate(xs) if x < w)
        self.assertGreater(xs[seen], w * 0.85, s["heavy"])
        self.assertEqual(xs[-1], 0)

    def test_panes_changed_with_a_message_open(self):
        s = self.drive(1180, 820, "edges")
        self.assertTrue(s["wideBefore"])
        self.assertTrue(s["onePane"])
        p = s["panesSwiped"]
        self.assertFalse(p["reading"])                 # back one step, to the list
        self.assertEqual(p["details"], 1)              # Inbox still open
        self.assertEqual(p["inboxTf"], "")             # and in sight, not left off the screen
        self.assertGreaterEqual(p["inbox"]["x"], 0)
        self.assertEqual(p["ghost"], None)


if __name__ == "__main__":
    unittest.main()
