"""The New task sheet (web/tasknew.js, #5387): Cancel and Add on its head, the title, and the due, the project, the type
and Picture as chips in one row under it, even on a phone with a long due and a type picked; the due's and the type's
choices open under them, one at a time, a quick day folding its panel. An add that takes its time shows it on Add
(a spinner, "Adding…") with the sheet taking nothing more, then a toast says where the task went, and the task has
what the chips said. From a task's page the project's chip is the task it goes in. The demo's server in a headless
Chromium driven through its DevTools protocol, its add slowed in the page.

    .github/ci/check.py --test config/companion/lib/webnewtask_test.py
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
TITLE = "Fix the Wi-Fi reset after sleep"

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height, the title to add
DRIVE = r"""
const [, , PORT, CDP, W, H, TITLE] = process.argv;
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
  if (r.result?.exceptionDetails) { console.error(JSON.stringify(r.result.exceptionDetails)); process.exit(3); }
  return r.result?.result?.value;
};
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return true; await sleep(100); } return false; };
const q = s => `document.querySelector(${JSON.stringify(s)})`;
const click = async s => { await ev(`${q(s)}.click()`); await sleep(150); };
// The chips: their words, whether they share one row, and which panel shows
const look = `JSON.stringify({
  chips: [...document.querySelectorAll('.tk-chips > .tk-chip')].map(c => (c.querySelector('.tk-c-face > span') || c.querySelector('span'))?.textContent.trim()),
  oneRow: new Set([...document.querySelectorAll('.tk-chips > .tk-chip')].map(c => Math.round(c.getBoundingClientRect().top))).size === 1,
  project: !!document.querySelector('.tk-c-list select'), inside: document.querySelector('.tk-c-in span')?.textContent.trim() ?? null,
  due: !document.querySelector('.tk-p-due').hidden, kind: !document.querySelector('.tk-p-kind').hidden,
  head: [...document.querySelectorAll('.tk-new-head > *')].map(x => x.textContent.trim()) })`;
const seen = async () => JSON.parse(await ev(look));
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('[data-app="tasks"]')`);
await ev(`localStorage.setItem('nightdrive.tasks.view', 'home')`);
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('[data-app="tasks"]')`);
await click('[data-app="tasks"]');
await until(`!!document.querySelector('.tk-add') && !!document.querySelector('.tk-row')`);
await click(".tk-add");
await until(`!!document.querySelector('.tk-new')`);
out.opened = await seen();
out.focused = await ev(`document.activeElement === ${q(".tk-new-title")}`);
await ev(`(() => { const t = ${q(".tk-new-title")}; t.value = ${JSON.stringify("  " + TITLE + "  ")}; t.dispatchEvent(new Event('input')); })()`);
await click(".tk-c-due");
out.dueOpen = await seen();
await click(".tk-c-kind");
out.kindOpen = await seen();           // one panel at a time
await click(".tk-c-due");
await click('.tk-p-due [data-day]:nth-child(3)');     // Tomorrow
out.dayPicked = await seen();
await click(".tk-c-kind");
await click('.tk-p-kind [data-kind="bug"]');
out.kindPicked = await seen();
// The add slowed, as the computer's lock or the app's sync makes it
await ev(`(() => { const f = window.fetch; window.fetch = async (u, o) => {
  if (String(u).includes('/api/tasks/add')) await new Promise(r => setTimeout(r, 1500)); return f(u, o); }; })()`);
await click(".tk-new .yes");
out.busy = JSON.parse(await ev(`JSON.stringify({ yes: ${q(".tk-new .yes")}.textContent.trim(), spin: !!document.querySelector('.tk-new .yes .spin'),
  inert: ${q(".tk-new")}.inert })`));
await click(".tk-new .yes");          // a second tap meanwhile adds nothing more
// …nor does a tap beside the sheet close it: a failed add needs it back
await ev(`(() => { const s = document.querySelector('.scrim'); const o = { bubbles: true, clientX: 2, clientY: 2 };
  s.dispatchEvent(new PointerEvent('pointerdown', o)); s.dispatchEvent(new MouseEvent('click', o)); })()`);
out.heldOpen = await ev(`!!document.querySelector('.tk-new')`);
await until(`!document.querySelector('.tk-new')`);
out.toast = await ev(`document.querySelector('.toast')?.textContent ?? ''`);
const tasks = await ev(`fetch('/api/tasks').then(r => r.json()).then(j => j.tasks)`);
const made = tasks.filter(t => t.title === TITLE);
out.made = made.map(t => ({ kind: t.kind, due: t.due, list: t.list }));
out.today = await ev(`fetch('/api/tasks').then(r => r.json()).then(j => j.today)`);
// From a task's page: Add a task inside
await click(".tk-row");
await until(`!!document.querySelector('.tp-addin')`);
await click(".tp-addin");
await until(`!!document.querySelector('.tk-new')`);
out.inside = await seen();
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class NewTaskSheetTest(unittest.TestCase):
    def setUp(self):
        # A demo of its own each time: its tasks in a folder of their own, the added one not seen by the next
        server.Handler.state = server.State(True)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.httpd.daemon_threads = True
        server.Handler.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        threading.Thread(target=server.Handler.state.loop, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def drive(self, width, height, source=DRIVE, title=TITLE):
        """source's JSON, run on the demo in Chromium of width × height (webedittask_test.py's too)"""
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(source)
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), str(width), str(height), title],
                                   capture_output=True, text=True, timeout=90)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def check(self, width, height):
        s = self.drive(width, height)
        o = s["opened"]
        self.assertEqual(o["head"], ["Cancel", "New task", "Add"])
        self.assertTrue(s["focused"])
        self.assertTrue(o["project"])
        self.assertIn("Home", o["chips"])                  # the view's project
        self.assertTrue(o["oneRow"], o["chips"])
        self.assertFalse(o["due"] or o["kind"])            # no panel until a chip opens one
        self.assertTrue(s["dueOpen"]["due"])
        self.assertTrue(s["kindOpen"]["kind"])
        self.assertFalse(s["kindOpen"]["due"])             # one panel at a time
        self.assertFalse(s["dayPicked"]["due"])            # a quick day folds its panel
        self.assertEqual(s["dayPicked"]["chips"][0], "Tomorrow")
        self.assertFalse(s["kindPicked"]["kind"])
        self.assertIn("Bug", s["kindPicked"]["chips"])
        self.assertTrue(s["kindPicked"]["oneRow"], s["kindPicked"]["chips"])
        self.assertEqual(s["busy"], {"yes": "Adding…", "spin": True, "inert": True})
        self.assertTrue(s["heldOpen"])                    # a tap beside it while adding leaves it open
        self.assertEqual(s["toast"], "Added to Home")
        self.assertEqual(len(s["made"]), 1, s["made"])     # once, the second tap ignored; the title trimmed
        made = s["made"][0]
        self.assertEqual(made["kind"], "bug")
        self.assertEqual(made["list"], "home")
        self.assertGreater(made["due"][:10], s["today"])   # tomorrow
        self.assertFalse(s["inside"]["project"])           # inside a task: that task, no project to pick
        self.assertIsNotNone(s["inside"]["inside"])
        self.assertEqual(s["inside"]["head"][1], "Task inside")

    def test_phone(self):
        self.check(390, 844)

    def test_ipad(self):
        self.check(1180, 820)


if __name__ == "__main__":
    unittest.main()
