"""Done on a task's page in Companion's Tasks goes back to where the task was opened from, once it went through (#6198,
web/taskpage.js finish): the list, where the task shows struck through, or the page of the task it is inside. It waits for
the answer; an error or no to its question leaves the page open, and Open again and the marks of the tasks inside go
nowhere. Gone back or on to another page meanwhile, nothing goes back a second time. Undo in the message opens it again.
At a phone's and an iPad's size: the demo's server in a headless Chromium driven through DevTools, with Reduce motion.

    .github/ci/check.py --test config/companion/lib/webtaskdone_test.py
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
// Where it is: the page of a task by its title, "first", or the list's name; its steps; the task's row in the list
const LOOK = `(() => {
  const seen = q => [...document.querySelectorAll(q)].find(e => !e.closest(".vs-ghost") && e.checkVisibility());
  const name = document.querySelector(".tk-app .af-name").textContent.replace(/\\p{Co}/gu, "").trim();
  const at = seen(".tk-page") ? seen(".tk-page .tp-title").textContent : seen(".tk-first") ? "first" : name;
  return { at, steps: history.state?.at || 0, button: seen(".tk-page .tp-done")?.textContent.replace(/\\p{Co}/gu, "").trim() || "",
           top: document.querySelector(".tk-app .af-list").scrollTop,
           toast: document.querySelector(".toast")?.textContent || "", asks: !!document.querySelector(".scrim") };
})()`;
const look = () => ev(LOOK);
const until = async (e, what = e) => {
  for (let t = 0; t < 15000; t += 50) { if (await ev(e)) return; await sleep(50); }
  throw new Error(`never: ${what} ${JSON.stringify([await look(), out])}`);
};
const at = async w => { await until(`(${LOOK}).at === ${JSON.stringify(w)}`, w); await sleep(150); return look(); };
const click = q => ev(`(e => { if (!e) throw new Error("no " + ${JSON.stringify(q)}); e.click(); })(document.querySelector(${JSON.stringify(q)}))`);
const LIST = ".tk-app .af-list", PAGE = ".tk-page";
const row = (title, where = LIST) => `[...document.querySelectorAll("${where} .tk-row")].find(r => r.textContent.includes(${JSON.stringify(title)}))`;
const tap = (title, where = LIST, part = "") => ev(`(r => (${JSON.stringify(part)} ? r.querySelector(${JSON.stringify(part)}) : r).click())(${row(title, where)})`);
const isDone = title => ev(`import("/taskdata.js").then(m => m.data.tasks.find(t => t.title === ${JSON.stringify(title)}).done)`);
const inList = title => ev(`!!${row(title)}`);
// The change's answer held back till letGo(), or an error in its place
const hold = () => ev(`window.held = new Promise(r => window.letGo = r), 0`);
const refuse = on => ev(`window.refused = ${on}, 0`);
const done = () => click(PAGE + " .tp-done");
await cmd("Runtime.enable"); await cmd("Page.enable");
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: +W < 700 });
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector("html.ready .tile[data-app=tasks] .tk-row")`);
await ev(`(real => { window.fetch = async (url, o) => {
  if (!String(url).startsWith("/api/tasks/edit")) return real(url, o);
  window.edits = (window.edits || 0) + 1;
  if (window.refused) return new Response(JSON.stringify({ error: "Tasks said no" }), { status: 400 });
  await window.held;
  return real(url, o);
}; })(window.fetch), 0`);
await click('.tile[data-app="tasks"] .tile-title'); await at(+W < 700 ? "first" : "Needs you");
await click('.tk-app .af-rows [data-view="nightdrive"]'); out.list = await at("Nightdrive");

// It waits for the answer, a second tap meanwhile does nothing, then the list with the task struck through
const DECK = "Deck: the queue skips a song after a seek";
await ev(`document.querySelector("${LIST}").scrollTop = 60`); out.top = (await look()).top;
await tap(DECK); out.open = await at(DECK);
await hold(); await done(); await sleep(300); await done(); await sleep(300); out.waits = await look();
await ev("letGo()"); out.done = await at("Nightdrive"); out.doneRow = [await isDone(DECK), await inList(DECK)]; out.edits = await ev("edits");
// Undo in the message
await click(".toast .toast-act");
await until(`import("/taskdata.js").then(m => !m.data.tasks.find(t => t.title === ${JSON.stringify(DECK)}).done)`, "undone"); out.undone = await look();
// An error: the page stays, the task open
await tap(DECK); await at(DECK); await refuse(true); await done(); await until(`!!document.querySelector(".toast.bad")`); await sleep(300);
out.refused = await look(); out.refusedDone = await isDone(DECK); await refuse(false);
// Gone back meanwhile: no second step
await hold(); await done(); await sleep(100); await click(PAGE + " .tp-back"); await at("Nightdrive");
await ev("letGo()"); await until(`/is done/.test(document.querySelector(".toast")?.textContent)`); await sleep(400); out.back = await look();
// Open again stays on the page
await tap(DECK); await at(DECK); await done(); await sleep(500); out.again = await look(); out.againDone = await isDone(DECK);
await click(PAGE + " .tp-back"); await at("Nightdrive");
// No to its question (a step not ticked), then yes
const DOCS = "Docs: the Tasks view in Companion";
await tap(DOCS); await at(DOCS); await done(); await until(`!!document.querySelector(".sheet .no")`); await click(".sheet .no"); await sleep(300);
out.no = await look(); out.noDone = await isDone(DOCS);
await done(); await until(`!!document.querySelector(".sheet .yes")`); await click(".sheet .yes"); out.yes = await at("Nightdrive");
// A task inside another: its mark on that page goes nowhere, its own page's Done back to that page
const UP = "Companion: Tasks in the app", KID = "Tasks view on the page", KID2 = "The Hub's merge cases";
await tap(UP); await at(UP);
await tap(KID2, PAGE, ".tk-done, .tk-tick"); await sleep(400);
if ((await look()).asks) { await click(".sheet .yes"); await sleep(400); }
out.mark = await look(); out.markDone = await isDone(KID2);
await tap(KID, PAGE); out.kid = await at(KID); await done(); out.up = await at(UP); out.kidDone = await isDone(KID);
// Another page opened over it meanwhile stays
await hold(); await done(); await sleep(100); if ((await look()).asks) await click(".sheet .yes");
await ev(`dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4113 }, cancelable: true })), 0`);
await at("Idea: Tasks on the watch"); await ev("letGo()");
await until(`/is done/.test(document.querySelector(".toast")?.textContent)`); await sleep(400); out.other = await look();
await click(PAGE + " .tp-back"); await at(UP); await click(PAGE + " .tp-back"); await at("Nightdrive");
// The list's own mark stays in the list
await tap("Idea: Tasks on the watch", LIST, ".tk-done, .tk-tick"); await sleep(400); out.rowMark = await look();
out.errors = errors;
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class TaskDoneTest(unittest.TestCase):
    def setUp(self):
        # Its own demo for each size: the tasks are marked done in it
        server.Handler.state = server.State(True)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.httpd.daemon_threads = True
        server.Handler.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        threading.Thread(target=server.Handler.state.loop, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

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

    def check(self, s):
        deck, listed, page = "Deck: the queue skips a song after a seek", s["list"]["steps"], s["open"]["steps"]
        self.assertEqual(page, listed + 1)
        where = lambda k: (s[k]["at"], s[k]["steps"])
        self.assertEqual(where("waits"), (deck, page))                          # not before the answer
        self.assertEqual((where("done"), s["doneRow"], s["edits"]), (("Nightdrive", listed), [True, True], 1))
        self.assertEqual(s["done"]["top"], s["top"])
        self.assertIn("#4112 is done", s["done"]["toast"])
        self.assertEqual(where("undone"), ("Nightdrive", listed))
        self.assertEqual((where("refused"), s["refused"]["button"], s["refusedDone"]), ((deck, page), "Done", False))
        self.assertIn("Tasks said no", s["refused"]["toast"])
        self.assertEqual(where("back"), ("Nightdrive", listed))
        self.assertEqual((where("again"), s["again"]["button"], s["againDone"]), ((deck, page), "Done", False))
        self.assertEqual((where("no"), s["noDone"]), (("Docs: the Tasks view in Companion", page), False))
        self.assertEqual(where("yes"), ("Nightdrive", listed))
        self.assertEqual((where("mark"), s["markDone"]), (("Companion: Tasks in the app", page), True))
        self.assertEqual(where("kid"), ("Tasks view on the page", page + 1))
        self.assertEqual((where("up"), s["kidDone"]), (("Companion: Tasks in the app", page), True))
        self.assertEqual(where("other"), ("Idea: Tasks on the watch", page + 1))
        self.assertEqual(where("rowMark"), ("Nightdrive", listed))

    def test_phone(self):
        s = self.drive(390, 600)
        self.assertGreater(s["top"], 0)          # scrolled, so its place says something
        self.check(s)

    def test_ipad(self):
        self.check(self.drive(1180, 820))


if __name__ == "__main__":
    unittest.main()
