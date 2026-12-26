"""Tasks on a phone opens on its first page, the views and the projects (#6030, web/tasks.js, web/taskstep.js): from the
home's tile, whatever the tile shows, whatever list was open last and with a task left open. A tap on a row slides its
list in over it; ←, the browser's Back (the iOS app's swipe) and the page's own swipe from the left edge go one page back
each time: a task, its project, the first page, the home. A task opened from the tile's row or by an event is over the
first page. A phone has no menu under the name nor a line under the head. With the sidebar beside the list (an iPad) the
tile opens the view it shows, as before, and a list in sight stays when the side panel makes the view narrow and wide
again. The demo's server in a headless Chromium with touch, driven through DevTools, with Reduce motion (the slides are
webviewslide_test.py's).

    .github/ci/check.py --test config/companion/lib/webtasksfirst_test.py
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

# Prints one JSON object: where the page was after each step. argv: the page's port, DevTools' port, width, height
DRIVE = r"""
const [, , PORT, CDP, W, H] = process.argv;
const sleep = ms => new Promise(r => setTimeout(r, ms));
let page = null;
for (let i = 0; i < 600 && !page; i++) {
  try { page = (await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json()).find(t => t.type === "page"); } catch { }
  if (!page) await sleep(100);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map(), errors = [], out = {};
ws.onmessage = m => {
  const d = JSON.parse(m.data);
  wait.get(d.id)?.(d); wait.delete(d.id);
  if (d.method === "Runtime.exceptionThrown") errors.push(d.params.exceptionDetails.exception?.description || "exception");
};
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async e => {
  const r = await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true });
  if (r.result?.exceptionDetails) throw new Error(e + ": " + r.result.exceptionDetails.exception?.description);
  return r.result?.result?.value;
};
const until = async e => { for (let t = 0; t < 20000; t += 50) { if (await ev(e)) return; await sleep(50); } throw new Error("never: " + e); };
// Which page shows: "home", "first", a view's name, "task" or "pm"; its steps in the history; what else is in sight
const LOOK = `(() => {
  const seen = q => [...document.querySelectorAll(q)].some(e => !e.closest(".vs-ghost") && e.checkVisibility({ visibilityProperty: true }));
  const app = document.querySelector(".tk-app");
  const name = app.querySelector(".af-name").textContent.replace(/\\p{Co}/gu, "").trim();       // without its icon's glyph
  const at = document.body.classList.contains("at-home") ? "home" : seen(".tk-page") ? "task" : seen(".tk-pm") ? "pm"
           : seen(".tk-first") ? "first" : name;
  return { at, steps: history.state?.at || 0, narrow: app.classList.contains("narrow"), list: seen(".tk-app .af-list"),
           rows: seen(".tk-app .af-rows"), on: seen(".tk-app .af-rows .on"), side: seen(".tk-app .af-side"),
           menu: seen(".tk-app .af-chev, .tk-app .af-menu"), name,
           backs: [...app.querySelectorAll(".af-head .af-back")].filter(b => b.checkVisibility()).length,
           w: Math.round(app.querySelector(seen(".tk-first") ? ".tk-first" : ".af-main").getBoundingClientRect().width) };
})()`;
const look = () => ev(LOOK);
const come = async at => {
  try { await until(`(${LOOK}).at === ${JSON.stringify(at)} && !document.querySelector(".swiping, .vs-ghost")`); }
  catch { throw new Error(`never came to ${at}: ${JSON.stringify([await look(), out])}`); }
  await sleep(120); return look();
};
const click = q => ev(`(e => { if (!e) throw new Error("no " + ${JSON.stringify(q)}); e.click(); })(document.querySelector(${JSON.stringify(q)}))`);
const tile = () => click('.tile[data-app="tasks"] .tile-title');
const pick = v => click(`.tk-app .af-rows [data-view="${v}"]`);
const task = () => click(".tk-app .af-list .tk-row");
const tp = (type, x) => cmd("Input.dispatchTouchEvent", { type, touchPoints: type === "touchEnd" ? [] : [{ x, y: Math.round(H * .8) }] });
const swipe = async () => {
  await tp("touchStart", 4);
  for (let x = 20; x <= W * .85; x += 30) { await tp("touchMove", x); await sleep(16); }
  await tp("touchEnd"); await sleep(300);
};
const load = async () => {
  await cmd("Page.navigate", { url: "about:blank" });
  await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
  await until(`!!document.querySelector("html.ready .tile[data-app=tasks] .tk-row")`);
};
await cmd("Runtime.enable"); await cmd("Page.enable");
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: +W < 700 });
await cmd("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await load();
if (+W < 700) {
  const ways = { arrow: async at => click({ task: ".tk-page .tp-back", project: ".tk-tofirst", first: ".tk-app .vh-home" }[at]),
                 back: () => ev("history.back()"), swipe };
  for (const [way, go] of Object.entries(ways)) {
    const r = out[way] = {};
    await tile(); r.first = await come("first");
    await pick("nightdrive"); r.project = await come("Nightdrive");
    await task(); r.task = await come("task");
    await go("task"); r.task1 = await come("Nightdrive");
    await go("project"); r.project1 = await come("first");
    await go("first"); r.first1 = await come("home");
  }
  // The project's manager is a page as a task's
  await tile(); await come("first"); await pick("nightdrive"); await come("Nightdrive");
  await click(".tk-pmbtn"); out.pm = await come("pm");
  await ev("history.back()"); out.pm1 = await come("Nightdrive");
  // Left for the home from two pages deep, with a project as the last view: the first page again, the task gone
  await task(); await come("task");
  await ev(`import("/home.js").then(m => m.goHome())`); out.left = await come("home"); await sleep(200);
  out.leftState = await ev("history.state");
  await tile(); out.again = await come("first");
  await click(".tk-app .vh-home"); await come("home");
  // After a reload with a project kept, and the tile on Today
  await ev(`localStorage.setItem("nightdrive.tasks.view", "nightdrive"), localStorage.setItem("nightdrive.home.tasks", "today")`);
  await load(); await tile(); out.reloaded = await come("first");
  await ev("history.back()"); await come("home"); await sleep(200);
  // A row in the tile, and a link: the task at once, the first page under it
  await load();
  await click('.tile[data-app="tasks"] .tk-row'); out.row = await come("task");
  out.label = await ev(`document.querySelector(".tk-page .tp-back span").textContent`);
  await swipe(); out.row1 = await come("first");
  await swipe(); out.row2 = await come("home"); await sleep(200);
  await ev(`dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4103 }, cancelable: true }))`);
  out.link = await come("task");
  // A task removed elsewhere under its open page: the page goes, its step too
  await ev(`import("/taskdata.js").then(m => { const t = m.data.tasks, i = t.findIndex(x => +x.number === 4103); t.splice(i, 1);
    return import("/api.js").then(a => a.store.listeners.forEach(f => f(a.store.state))); })`);
  out.gone = await come("first");
  // From a session's view, over the home and over a project: the view goes, the task shows, and Back is a page each
  const link = n => ev(`dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: ${n} }, cancelable: true })), 0`);
  const session = async () => {
    await ev(`Promise.all([import("/detail.js"), import("/api.js")]).then(([d, a]) => d.openDetail(a.store.state.sessions[0].id))`);
    await until(`!!document.querySelector(".detail")`);
  };
  const views = () => ev(`document.querySelectorAll(".detail").length`);
  await ev("history.back()"); await come("home"); await sleep(200);
  await session(); await link(4104); out.card = { ...await come("task"), views: await views() };
  await ev("history.back()"); out.card1 = await come("first");
  await pick("nightdrive"); await come("Nightdrive");
  await session(); await link(4104); out.cardOver = { ...await come("task"), views: await views() };
  await ev("history.back()"); out.cardOver1 = await come("Nightdrive");
  // A reload two pages deep: the home, with no step of Tasks' left behind it
  await task(); await come("task");
  await cmd("Page.reload"); await sleep(500);
  await until(`!!document.querySelector("html.ready .tile[data-app=tasks] .tk-row") && history.state === null`); await sleep(300);
  out.reload = await look();
  await tile(); await come("first"); await pick("nightdrive"); await come("Nightdrive");
  await ev("history.back()"); out.reload1 = await come("first");
  // No line under the head: none of the apps' menus has one
  await ev("history.back()"); await come("home"); await sleep(200);
  await click(".tile[data-app=notes]"); await until(`!!document.querySelector(".detail.notes .af-app.narrow")`);
  await click(".detail.notes .af-names");
  out.line = await ev(`getComputedStyle(document.querySelector(".detail.notes .af-side")).borderTopWidth`);
} else {
  // The panel away where the view would be narrow beside it
  if (+W < 1100) { await click(".side-btn"); await sleep(400); }
  await tile(); out.open = await come("Needs you");
  await pick("nightdrive"); out.project = await come("Nightdrive");
  await task(); out.task = await come("task");
  await ev("history.back()"); out.task1 = await come("Nightdrive");
  // Left with a task open and the same task opened again from the home: Back goes to its list
  const one = `dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4103 }, cancelable: true })), 0`;
  await ev(one); await come("task");
  await ev(`import("/home.js").then(m => m.goHome())`); await come("home"); await sleep(200);
  await ev(one); await come("task");
  await ev("history.back()"); out.same = await come("Nightdrive");
  // The side panel leaves the view less than its sidebar needs, then gives it back
  const panel = async n => { await click(".side-btn"); await until(`document.querySelector(".tk-app").classList.contains("narrow") === ${n}`); await sleep(200); return look(); };
  out.wide = await look();
  if (+W < 1100) {
    out.narrow = await panel(true);
    await click(".tk-tofirst"); out.narrowFirst = await come("first");
    await pick("home"); await come("Home");
    out.wideAgain = await panel(false);
    // Made narrow under a session's view: the task is still there once that has gone
    await task(); await come("task");
    await ev(`Promise.all([import("/detail.js"), import("/api.js")]).then(([d, a]) => d.openDetail(a.store.state.sessions[0].id))`);
    await panel(true);
    await ev("history.back()"); await until(`!document.querySelector(".detail")`); out.under = await come("task");
    await ev("history.back()"); out.under1 = await come("Home");
    await ev("history.back()"); await come("first");
  }
  await ev("history.back()"); out.out = await come("home");
}
out.errors = errors;
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class TasksFirstTest(unittest.TestCase):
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
                                   capture_output=True, text=True, timeout=240)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        s = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(s["errors"], [])
        return s

    def test_phone(self):
        s = self.drive(390, 844)
        for way in ("arrow", "back", "swipe"):
            with self.subTest(way):
                r = s[way]
                self.assertEqual([r[k]["steps"] for k in ("first", "project", "task", "task1", "project1")], [0, 1, 2, 1, 0])
        for name in ("again", "reloaded", "row1", "gone"):
            with self.subTest(name):
                self.assertEqual(s[name]["steps"], 0)
        for f in (s["arrow"]["first"], s["again"], s["reloaded"], s["row1"]):
            self.assertEqual((f["name"], f["rows"], f["list"], f["on"], f["side"], f["menu"], f["backs"]),
                             ("Tasks", True, False, False, False, False, 1))
            self.assertEqual(f["w"], 390 - 2 * 16)              # the whole width in the page's padding
        p = s["arrow"]["project"]
        self.assertEqual((p["rows"], p["list"], p["menu"], p["backs"]), (False, True, False, 1))
        self.assertEqual((s["pm"]["steps"], s["pm1"]["steps"]), (2, 1))
        self.assertIsNone(s["leftState"])                       # every step of Tasks' taken back
        self.assertEqual((s["row"]["steps"], s["link"]["steps"], s["label"]), (1, 1, "Tasks"))
        self.assertEqual((s["card"]["steps"], s["card"]["views"], s["card1"]["steps"]), (1, 0, 0))
        self.assertEqual((s["cardOver"]["steps"], s["cardOver"]["views"], s["cardOver1"]["steps"]), (2, 0, 1))
        self.assertEqual((s["reload"]["at"], s["reload1"]["steps"]), ("home", 0))
        self.assertEqual(s["line"], "0px")

    def test_ipad(self):
        s = self.drive(1180, 820)
        self.assertEqual((s["open"]["side"], s["open"]["rows"], s["open"]["list"], s["open"]["on"]), (True,) * 4)
        self.assertEqual((s["open"]["backs"], s["project"]["backs"], s["project"]["steps"]), (0, 0, 0))
        self.assertTrue(s["project"]["side"])

    def test_ipad_side_panel(self):
        s = self.drive(1000, 760)
        self.assertEqual((s["wide"]["at"], s["wide"]["side"]), ("Nightdrive", True))
        self.assertEqual((s["narrow"]["at"], s["narrow"]["side"], s["narrow"]["backs"], s["narrow"]["steps"]),
                         ("Nightdrive", False, 1, 1))
        self.assertEqual(s["narrowFirst"]["steps"], 0)
        self.assertEqual((s["wideAgain"]["at"], s["wideAgain"]["side"], s["wideAgain"]["steps"]), ("Home", True, 0))
        self.assertEqual((s["under"]["steps"], s["under1"]["steps"]), (2, 1))


if __name__ == "__main__":
    unittest.main()
