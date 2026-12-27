"""What the tests of the page's own Reload share (#6129; webreturn_test.py, webreturnipad_test.py, webreturnfloat_test.py):
the demo's server with a page whose files can be made newer (/test/newer), and a headless Chromium driven through DevTools.
The drive opens each view with something open in it and scrolled, presses the pill's Reload, and looks at the page and at
every step back from there, beside the same without the reload. ONLY=notes,deck and WIDTH=390 run a part of it, SHOTS=DIR
keeps the pictures and what was seen."""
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


class Newer(server.State):
    """The demo's state, its page's files newer each time /test/newer is asked"""
    stamp = 0

    def web(self):
        return "v%d" % self.stamp


class App(server.Handler):
    def do_GET(self):
        if self.path == "/test/newer":
            Newer.stamp += 1
            self.state.wake.set()
            return self._send(200, {})
        return super().do_GET()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


DRIVE = r"""
import { appendFileSync, writeFileSync } from "node:fs";
const [, , PORT, CDP, W, H, NAMES, SHOTS] = process.argv;
const sleep = ms => new Promise(r => setTimeout(r, ms));
let page = null;
for (let i = 0; i < 600 && !page; i++) {
  try { page = (await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json()).find(t => t.type === "page"); } catch { }
  if (!page) await sleep(100);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map(), out = { errors: [], views: {} };
ws.onmessage = m => {
  const d = JSON.parse(m.data);
  wait.get(d.id)?.(d); wait.delete(d.id);
  if (d.method === "Runtime.exceptionThrown") out.errors.push(d.params.exceptionDetails.exception?.description || "exception");
  if (d.method === "Runtime.consoleAPICalled" && d.params.type === "warning") out.errors.push(d.params.args.map(a => a.value || a.description).join(" "));
};
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params }));
  if (SHOTS) { const t = setTimeout(() => appendFileSync(`${SHOTS}/progress`, `SLOW ${method} ${JSON.stringify(params).slice(0, 300)}\n`), 4000); wait.set(i, x => { clearTimeout(t); r(x); }); } });
const ev = async e => {
  const r = await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true });
  if (r.result?.exceptionDetails) throw new Error(e.slice(0, 300) + ": " + r.result.exceptionDetails.exception?.description);
  return r.result?.result?.value;
};
const until = async (e, ms = 6000) => { for (let t = 0; t < ms; t += 40) { if (await ev(e)) return true; await sleep(40); } return false; };
const need = async e => { if (!await until(e)) { await shot("never"); throw new Error(`never: ${e} ${JSON.stringify(await look())}`); } };
const shot = async name => { if (SHOTS) writeFileSync(`${SHOTS}/${name}-${W}.png`, Buffer.from((await cmd("Page.captureScreenshot", { format: "png" })).result.data, "base64")); };

// What shows, in words: the views on one another, their names, the title of what is open, the row picked, the words written
// and how far the page is scrolled. "alone": the sheet's or the drawer's too
const LOOK = `(() => {
  const seen = e => !e.closest(".vs-ghost, .leaving") && e.checkVisibility({ visibilityProperty: true });
  const all = q => [...document.querySelectorAll(q)].filter(seen);
  const views = [...document.querySelectorAll("body > .detail:not(.leaving)")];
  const top = document.querySelector(".askview") || views.at(-1) || document.querySelector(".left");
  const words = q => [...top.querySelectorAll(q)].filter(seen).map(e => e.textContent.replace(/\\p{Co}/gu, "").replace(/\\s+/g, " ").trim());
  const boxes = [...top.querySelectorAll("*")].filter(e => e.scrollTop > 0 && seen(e) && e.localName !== "textarea");
  return JSON.stringify({ app: [...document.body.classList].filter(c => /^(app-|at-home)/.test(c)).join(), ask: !!document.querySelector(".askview"),
    views: views.map(v => v.className.replace(/ (swiping|narrow|off|has-bar)/g, "")),
    names: words(".af-name, .tp-title, .nhead b, .ihead b, .ra-page h1, .rc-head b, .pd-who h3, .pd-now h3, .pd-now b"),
    on: words(".af-row.on span, .tp-segs .on, .sc-pages [aria-pressed=true], .sc-pages .on"), back: words(".tp-back span"),
    fields: [...top.querySelectorAll("textarea, input[type=search]")].filter(e => seen(e) && e.value).map(e => e.value),
    scroll: boxes.map(e => [[...e.classList].filter(c => c !== "on").join("."), Math.round(e.scrollTop / 4)]) });
})()`;
const look = async () => JSON.parse(await ev(LOOK));
// ... once it has stood still for a while
const still = async () => {
  let was = "", n = 0;
  for (let t = 0; t < 3000 && n < 5; t += 60) { const now = await ev(LOOK); n = now === was ? n + 1 : 0; was = now; await sleep(60); }
  return JSON.parse(was);
};
const click = q => ev(`(e => { if (!e) throw new Error("no " + ${JSON.stringify(q)}); e.click(); })([...document.querySelectorAll(${JSON.stringify(q)})].find(e => e.checkVisibility()))`);
const use = (file, what) => ev(`import("/${file}.js").then(m => { ${what} })`);
const scroll = async (q, by = 120) => {
  if (+H > 600) return;          // a real device's height, for the pill's pictures: the demo's words end before it
  await need(`(e => e && e.scrollHeight > e.clientHeight + 20)([...document.querySelectorAll(${JSON.stringify(q)})].find(e => e.checkVisibility()))`);
  await ev(`(e => { e.scrollTop = Math.min(${by}, e.scrollHeight - e.clientHeight); })([...document.querySelectorAll(${JSON.stringify(q)})].find(e => e.checkVisibility()))`);
  await sleep(120);
};
const type = (q, words) => ev(`(e => { e.value = ${JSON.stringify(words)}; e.dispatchEvent(new Event("input", { bubbles: true })); })(document.querySelector(${JSON.stringify(q)}))`);
const has = q => need(`[...document.querySelectorAll(${JSON.stringify(q)})].some(e => !e.closest(".vs-ghost") && e.checkVisibility())`);
const PHONE = +W < 700, WIDE = +W >= 900;
const task = n => ev(`dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: ${n} }, cancelable: true })), 0`);
const session = () => use("detail", `return import("/api.js").then(a => { const s = a.store.state.sessions.find(s => !s.question && s.state !== "permission"); m.openDetail(s.id); })`);

const OPEN = {
  home: async () => { await scroll("section.home", 90); },
  sessions: async () => { await use("home", `m.openApp("sessions")`); await has("section.sessions .tile"); },
  session: async () => { await session(); await has(".detail .log .msg"); await sleep(200); await ev(`document.querySelector(".detail .log").scrollTop = 0`); await type(".detail .wrow textarea", "half a message"); },
  tasks: async () => { await use("home", `dispatchEvent(new CustomEvent("nightdrive:tasks-view"))`); await has(".tk-app .af-rows [data-view=nightdrive]");
    await click(".tk-app .af-rows [data-view=nightdrive]"); await has(".tk-app .af-list .tk-row"); await scroll(".tk-app .af-list", 80); },
  task: async () => { await OPEN.tasks(); await task(4103); await has(".tk-page .tp-title"); await task(4104); await sleep(200);
    if (PHONE) await scroll(".tk-page .tp-cols", 50); },
  thread: async () => { await OPEN.tasks(); await task(4103); await has(".tk-page .tp-title"); if (WIDE) await sleep(200); else await click('.tk-page [data-pane="1"]');
    await has(".tk-page .wrow textarea"); await type(".tk-page .wrow textarea", "for this task only"); await sleep(200); },
  pm: async () => { await OPEN.tasks(); await click(".tk-pmbtn"); await has(".tk-pm .wrow textarea"); await type(".tk-pm .wrow textarea", "to the manager"); },
  inbox: async () => { await use("inbox", "m.openInbox()"); await has(".irow"); await click(".irow:nth-child(2)"); await has(".ihead"); },
  archive: async () => { await use("inbox", "m.openInbox()"); await has(".irow"); await ev(`document.querySelector('.inbox [data-scope="archive"]').click()`); await sleep(500); },
  notes: async () => { await use("notes", "m.openNotes()"); await has(".nrow");
    const id = await ev(`import("/notedata.js").then(async m => { const was = m.data.notes.find(n => n.title === "Long"); if (was) return was.id;
      const n = await m.save({ folder: "", text: "# Long\\n\\n" + "A line of it.\\n\\n".repeat(40) }); await m.load(); return n.id; })`);
    await has(`.nrow[data-id="${id}"]`);
    await click(`.nrow[data-id="${id}"]`); await has(".nmd"); await scroll(".nbody", 60); },
  writing: async () => { await use("notes", "m.openNotes()"); await has(".nrow"); await click(".nrow"); await has(".nedit"); await click(".nedit"); await has(".ntext");
    await type(".ntext", "# Pulla\n\nwritten just before\n"); await need(`document.querySelector(".nstate")?.textContent === "Saved"`); },
  search: async () => { await use("notes", "m.openNotes()"); await has(".nrow"); await type(".nsearch", "a"); await sleep(900); },
  deck: async () => { await use("deck", "m.openDeck()"); await sleep(300); await ev(`document.querySelector('.deck [data-section="shelf"]').click()`); await has(".dk-rows [data-artist]");
    await click(".dk-rows [data-artist]"); await sleep(300); if (await ev(`!!document.querySelector(".dk-rows [data-album]")`)) await click(".dk-rows [data-album]"); await sleep(600); },
  podcasts: async () => { await use("podcasts", "m.openPodcasts()"); await has(".pd-list .pd-row, .pd-list [data-ep]");
    await ev(`document.querySelector('.podcasts [data-section="podcasts"]').click()`); await has(".pd-grid [data-pod]"); await click(".pd-grid [data-pod]"); await has(".pd-who h3"); await sleep(400); await scroll(".pd-list", 60); },
  reader: async () => { await use("reader", "m.openReader()"); await has(".rd-card"); if (PHONE) await scroll(".rd-list", 100);
    await click(".rd-card:nth-child(3)"); await has(".ra-text"); if (PHONE) await scroll(".ra-scroll", 80); },
  recorder: async () => { await use("recorder", "m.openRecorder()"); await has(".rc-row"); await click(".rc-row"); await has(".rc-text, .rc-page"); await sleep(400); },
  studio: async () => { await use("studio", "m.openStudio()"); await has(".srows > *"); },
  forge: async () => { await use("forge", "m.openForge()"); await has(".fg-page"); },
  today: async () => { await use("todayview", "m.openToday()"); await has(".tv-list > *"); await ev(`document.querySelector('.today [data-show]:not([data-show="all"])').click()`); await sleep(300); },
  todaytask: async () => { await use("todayview", "m.openToday()"); await has(".tv-list > *");
    await ev(`dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4103, from: "Today" }, cancelable: true })), 0`); await has(".tk-page .tp-title"); await sleep(400); },
  ask: async () => { await OPEN.notes(); await use("ask", "m.openAsk()"); await has(".askview .wrow textarea"); await type(".askview .wrow textarea", "play some"); },
  maps: async () => { await use("maps", "m.openMaps()"); await has(".maps .mv-body"); },
};

const load = async () => {
  await cmd("Page.navigate", { url: "about:blank" });
  await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
  await need(`!!document.querySelector("html.ready .tile[data-app=tasks] .tk-row")`);
};
const PILL = `(p => !!p && !p.hidden && p.checkVisibility())(document.querySelector(".update"))`;
// The files newer: once the page has its first state, as in a browser that one's version is the page's own (web/app.js)
const newer = async () => {
  await need(`import("/api.js").then(m => !!m.store.state?.web)`);
  await fetch(`http://127.0.0.1:${PORT}/test/newer`);
  await need(PILL);
};
const press = async () => {
  await newer();
  await ev(`window.before = true, document.querySelector(".update").click()`);
  await need(`!window.before && !!document.querySelector("html.ready .tile[data-app=tasks] .tk-row")`);
};
const back = async () => {
  const looks = [];
  // the browser's own Back: the page's history.back is the drawer's while one is up (web/drawerstep.js)
  const step = `new Promise(done => { addEventListener("popstate", () => setTimeout(done, 0), { once: true }); setTimeout(done, 3000); History.prototype.back.call(history); })`;
  for (let i = 0; i < 8 && await ev("history.state !== null"); i++) { await ev(step); await sleep(60); looks.push(await still()); }
  return looks;
};
await cmd("Runtime.enable"); await cmd("Page.enable");
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: SHOTS ? 2 : 1, mobile: +W < 1100 });
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await load();
await ev(`localStorage.setItem("companion.side.here", "hidden"), localStorage.setItem("companion.side.away", "hidden")`);
for (const name of NAMES.split(",").filter(n => OPEN[n])) {
  const v = out.views[name] = {}, t0 = Date.now();
  try {
    const mark = k => { if (SHOTS) appendFileSync(`${SHOTS}/progress`, `${name} ${k} ${Date.now() - t0}\n`); };
    await load(); mark("load"); await OPEN[name](); mark("open"); v.was = await still(); mark("still"); v.wasBack = await back(); mark("back");
    await load(); mark("load"); await OPEN[name](); await still(); mark("open"); await press(); mark("press");
    v.now = await still(); await shot(name); mark("now"); v.nowBack = await back(); mark("back");
    // An ordinary load after it: the home, however soon
    if (name !== NAMES.split(",")[0]) continue;
    await cmd("Page.reload"); await sleep(200); await need(`!!document.querySelector("html.ready .tile[data-app=tasks] .tk-row")`);
    v.once = await still();
  } catch (e) { v.failed = String(e.stack).slice(0, 900); }
  v.ms = Date.now() - t0;
}
//MORE
if (SHOTS) writeFileSync(`${SHOTS}/looks-${W}-${NAMES.split(",")[0]}.json`, JSON.stringify(out));
console.log(JSON.stringify(out));
process.exit(0);
"""


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class Return(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        App.state = Newer(True)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), App)
        cls.httpd.daemon_threads = True
        App.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        threading.Thread(target=App.state.loop, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def drive(self, width, height, names, more=""):
        if more and "ONLY" in os.environ or str(width) != os.environ.get("WIDTH", str(width)):
            self.skipTest("not in ONLY or WIDTH")
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-features=BackForwardCache",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(DRIVE.replace("//MORE", more))
                p = subprocess.run([NODE, script, str(App.port), str(cdp), str(width), str(height), ",".join(names),
                                    os.environ.get("SHOTS", "")], capture_output=True, text=True, timeout=300)
            finally:
                browser.terminate()
                browser.wait(10)
        self.assertEqual(p.returncode, 0, p.stderr)
        s = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(s["errors"], [])
        return s

    def same(self, width, height, names):
        names = [n for n in names if n in os.environ.get("ONLY", n).split(",")]
        for name, v in self.drive(width, height, names)["views"].items() if names else ():
            with self.subTest(name, width=width):
                self.assertNotIn("failed", v)
                self.assertEqual(v["now"], v["was"])
                self.assertEqual(v["nowBack"], v["wasBack"])
                if "once" in v:
                    self.assertEqual((v["once"]["app"], v["once"]["views"], v["once"]["ask"]), ("at-home", [], False))
