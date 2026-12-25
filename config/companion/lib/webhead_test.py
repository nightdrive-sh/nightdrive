"""A phone's view heads (web/viewhead.js, appframe.js, #5842, #5879): no mark of the connection while it is there, in Ask
Claude's drawer and every app's view (the green dot is in the home's Nightdrive badge alone); with it lost, one mark right
after the view's name, never among the head's buttons, and those buttons of one shape and height. A sync that needs a look
has the mark too and says why by a tap on it, which is not the name's own (its menu stays shut). No head opens the app's
settings: the badge does. The demo's server in a headless Chromium at an iPhone's size, driven through DevTools.

    .github/ci/check.py --test config/companion/lib/webhead_test.py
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

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")

# Prints one JSON object: each view's head as it was measured. argv: the page's port, DevTools' port
DRIVE = r"""
const [, , PORT, CDP] = process.argv;
const sleep = ms => new Promise(r => setTimeout(r, ms));
let page = null;
for (let i = 0; i < 100 && !page; i++) {
  try { page = (await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json()).find(t => t.type === "page"); } catch { }
  if (!page) await sleep(100);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map();
ws.onmessage = m => { const d = JSON.parse(m.data); wait.get(d.id)?.(d); wait.delete(d.id); };
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async e => {
  const r = await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true });
  if (r.result?.exceptionDetails) throw new Error(e + ": " + r.result.exceptionDetails.exception?.description);
  return r.result?.result?.value;
};
const until = async e => { for (let t = 0; t < 10000; t += 50) { if (await ev(e)) return; await sleep(50); } throw new Error("never: " + e); };
await cmd("Page.enable");
await cmd("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
// No slides: what is measured is where a head comes to rest (webviewslide_test.py has the slides)
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
const load = async () => {
  await cmd("Page.navigate", { url: "about:blank" });
  await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
  // .ready (boot.js): every module has run. Tasks' tile only sends an event that tasks.js listens for: a tap on it
  // before that is lost
  await until(`!!document.querySelector("html.ready .tile[data-app=notes]")`);
};
// A head whose layout stands still: a view's name has its text before the view has its place (its slide in, and the
// frame's sidebar still beside the head until appframe.js's first measure makes it a phone's drawer), and measured
// then the name was cut short, its words ending past the dot (#5867). Still: shown, nothing it is in or holds moves
// (what pulses for ever aside), and the same boxes for some frames in a row
const settled = async (sel, name) => {
  const r = await ev(`new Promise(done => {
    const FRAMES = 6, MOST_MS = 10000, began = performance.now();
    let last = "", same = 0;
    const look = () => {
      const h = document.querySelector(${JSON.stringify(sel)}), n = h?.querySelector(${JSON.stringify(name)});
      const moves = !h || !!document.querySelector(".swiping, .leaving") || document.getAnimations().some(a => {
        const t = a.effect?.target;
        return t && (t.contains(h) || h.contains(t)) && a.effect.getComputedTiming().endTime !== Infinity;
      });
      const now = n?.textContent && h.getBoundingClientRect().width ? JSON.stringify([h, ...h.querySelectorAll("*")].map(x => {
        const b = x.getBoundingClientRect(); return [b.left, b.top, b.width, b.height]; })) : "";
      same = now && !moves && now === last ? same + 1 : 0;
      last = now;
      if (same >= FRAMES) done("");
      else if (performance.now() - began > MOST_MS) done(!n?.textContent ? "no name" : !now ? "not shown" : moves ? "still moving" : "its layout still changes");
      else requestAnimationFrame(look);
    };
    look();
  })`);
  if (r) throw new Error(`${sel}: ${r}`);
};
// The head's parts, left to right: the name's end (its words', not its box), the mark, the buttons after the name
const head = async (sel, name) => {
  await settled(sel, name);
  // connected first: no mark; then as app.js has the page with the computer gone
  const calm = await ev(`[...document.querySelectorAll(".link, .vh-link")].filter(x => {
    const r = x.getBoundingClientRect();        // seen: the home's bar is still there under a view over the whole screen
    return r.width && x.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); }).length`);
  await ev(`document.body.classList.add("offline")`);
  await settled(sel, name);
  const seen = await measured(sel, name);
  await ev(`document.body.classList.remove("offline")`);
  return { calm, ...seen };
};
const measured = async (sel, name) => {
  return JSON.parse(await ev(`JSON.stringify((() => {
    const h = document.querySelector(${JSON.stringify(sel)}), n = h.querySelector(${JSON.stringify(name)});
    const words = document.createRange(); words.selectNodeContents(n);
    const chev = h.querySelector(".af-chev")?.getBoundingClientRect(), end = words.getBoundingClientRect().right;
    const dot = h.querySelector(".vh-link").getBoundingClientRect();
    const buttons = [...h.querySelectorAll("button")].map(b => ({ r: b.getBoundingClientRect(), s: getComputedStyle(b), b }))
      .filter(x => x.r.width && x.r.left > end && !x.b.closest(".dk-switch"));
    return { gap: dot.left - Math.max(end, chev?.width ? chev.right : 0), dots: h.querySelectorAll(".vh-link").length, dot: dot.width,
             before: buttons.filter(x => x.r.left < dot.right).length, count: buttons.length,
             // a session's End is a pill with its word, as a run's Done (#5752, #6027)
             shapes: [...new Set(buttons.filter(x => !x.b.matches('.pill[data-act="close"]')).map(x => x.r.width + "x" + x.r.height + " " + x.s.borderRadius))] };
  })())`));
};
// The home's tiles don't all come at once, nor does the state
const tap = async a => { await until(`!!document.querySelector(".tile[data-app=${a}]")`); await ev(`document.querySelector(".tile[data-app=${a}]").click()`); };
// The home's badge: its dot, and a tap on it the app's settings
const badge = async () => JSON.parse(await ev(`(() => {
  let opened = 0;
  window.nightdrive = { settings: () => opened++ };
  const b = document.querySelector(".top .brand"), dot = b.querySelector(".link").getBoundingClientRect().width;
  b.click();
  delete window.nightdrive;
  return JSON.stringify({ dot, opened });
})()`));
const out = {};
await load();
out.badge = await badge();
await ev(`import("/ask.js").then(m => m.openAsk())`);
out.ask = await head(".askview .dhead", ".af-name");
for (const a of ["deck", "notes", "inbox", "reader", "recorder", "podcasts", "studio"]) {
  await load(); await tap(a);
  out[a] = await head(".detail .af-head", ".af-name");
}
await load(); await tap("sessions");
out.sessions = await head(".vhead", "h2");
await until(`import("/api.js").then(a => !!a.store.state?.sessions?.length)`);
await ev(`Promise.all([import("/detail.js"), import("/api.js")]).then(([d, a]) => d.openDetail(a.store.state.sessions[0].id))`);
out.session = await head(".detail .dhead", ".af-name");
await load(); await tap("tasks");
out.tasks = await head("section.tasks .af-head", ".af-name");
await until(`!!document.querySelector("section.tasks .af-list [data-id], section.tasks .af-list [data-uid]")`);
await ev(`document.querySelector("section.tasks .af-list [data-id], section.tasks .af-list [data-uid]").click()`);
out.task = await head(".tk-app.paged .tk-page .tp-bar", ".tp-back span");
// A project's list, and its project manager's page
await load(); await tap("tasks");
await until(`!!document.querySelector("section.tasks .af-rows [data-view=nightdrive]")`);
await ev(`document.querySelector("section.tasks .af-rows [data-view=nightdrive]").click()`);
out.project = await head("section.tasks .af-head", ".af-name");
await until(`!!document.querySelector(".tk-pmbtn")`);
await ev(`document.querySelector(".tk-pmbtn").click()`);
out.manager = await head(".tk-app.pmed .tk-pm .tp-bar", ".tp-back span");
// The mark's why, by a tap where the mark is
await load(); await tap("inbox");
await head(".detail .af-head", ".af-name");
out.why = JSON.parse(await ev(`import("/viewhead.js").then(m => { const v = document.querySelector(".detail");
  m.linkTrouble(v, "Inbox: Offline", true); const r = v.querySelector(".vh-link").getBoundingClientRect();
  document.elementFromPoint(r.left + 4, r.top + 4).click();
  return JSON.stringify({ menu: v.querySelector(".af-app").classList.contains("drawer"), said: document.body.innerText.includes("Inbox: Offline") }); })`));
// The computer gone too: both are said. And a task's page has its view's trouble as the list's head has
out.both = await ev(`(() => { document.body.classList.add("offline"); document.querySelector(".detail .vh-link").click();
  document.body.classList.remove("offline"); return document.querySelector(".toast").textContent; })()`);
out.marks = await ev(`import("/viewhead.js").then(m => { const v = document.querySelector("section.tasks"); m.linkTrouble(v, "Tasks: No Hub set");
  return [...v.querySelectorAll(".af-head, .tk-page .tp-bar, .tk-pm .tp-bar")].map(h => h.querySelector(".vh-link").dataset.why); })`);
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and node")
class HeadTest(unittest.TestCase):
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

    def test_heads(self):
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            # Without the back/forward cache: a page left for the next view's load stayed in it with its event stream
            # open, and at the seventh load Chromium's six connections to a server were all taken: it hung ~50 s (#5867)
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                        "--disable-features=BackForwardCache",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(DRIVE)
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp)],
                                   capture_output=True, text=True, timeout=240)
            finally:
                browser.terminate()
                browser.wait(10)
        self.assertEqual(p.returncode, 0, p.stderr)
        seen = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(seen.pop("why"), {"menu": False, "said": True})
        self.assertRegex(seen.pop("both"), r"^No connection to .+\. Inbox: Offline$")
        self.assertEqual(seen.pop("marks"), ["Tasks: No Hub set"] * 3)
        self.assertEqual(seen.pop("badge"), {"dot": 8, "opened": 1})
        for name, h in seen.items():
            with self.subTest(view=name):
                self.assertEqual((h["dots"], h["dot"]), (1, 20), h)
                self.assertEqual(h["calm"], 0, h)
                self.assertTrue(0 < h["gap"] <= 20, h)          # right after the name (and its chevron)
                self.assertEqual(h["before"], 0, h)             # no button between them
                self.assertLessEqual(len(h["shapes"]), 1, h)
                if h["shapes"]:
                    self.assertEqual(h["shapes"], ["44x44 10px"], h)
        self.assertEqual(seen["ask"]["count"], 2)
        self.assertGreaterEqual(seen["project"]["count"], 2)


if __name__ == "__main__":
    unittest.main()
