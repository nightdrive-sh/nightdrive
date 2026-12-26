"""Text one reads can be selected and copied in every view of Companion, and a command has a copy button (#6031): the page
turns selection off, and a view left out of select.css couldn't be copied from (a task's conversation, on an iPhone).
Goes through the views of the demo in a headless Chromium at a phone's width: what is read is selectable, what is tapped
isn't. Then what a selection must live through: a thread drawn anew while words of it are selected, a drag over a task's
title, which a tap edits. SELECT_SHOTS=DIR keeps pictures. A long press and iOS's own menu only a real phone shows.

    .github/ci/check.py --test config/companion/lib/webselect_test.py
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

DRIVE = r"""
import { writeFileSync } from "node:fs";
const [, , PORT, CDP, W, H, SHOTS] = process.argv;
let list = [], last = null;
for (let i = 0; i < 100 && !list.some(t => t.type === "page"); i++) {
  try { const j = await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json(); if (Array.isArray(j)) list = j; else last = j; } catch (e) { last = String(e.cause || e); }
  await new Promise(r => setTimeout(r, 100));
}
if (!list.some(t => t.type === "page")) { console.error("no page from DevTools:", JSON.stringify(last)); process.exit(2); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map();
ws.onmessage = m => { const d = JSON.parse(m.data); if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); } };
const APPS = [
  ["a story", "reader", ".rd-list [data-id]", ".ra-page h1", [".ra-page h1", ".ra-text"], [".ra-bar"]],
  ["an episode", "podcasts", ".pd-row .af-t", ".pd-ep", [".pd-who h3", ".pd-about"], [".af-head"]],
  ["a transcript", "recorder", ".rc-row:has(.rc-snip)", ".rc-page", [".rc-head .who", ".rc-text"], []],
];
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async e => {
  const r = (await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result;
  if (r?.exceptionDetails) { console.error(e, r.exceptionDetails.exception?.description); process.exit(3); }
  return r?.result?.value;
};
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return; await sleep(100); }
  console.error("never came: " + e); await shot("missing"); process.exit(4); };
const shot = async name => {
  if (!SHOTS) return;
  const r = await cmd("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${SHOTS}/${name}-${W}.png`, Buffer.from(r.result.data, "base64"));
};
const show = v => ev(`document.querySelector('[data-app="${v}"]').click()`);
// Each view: [selector, whether its words are selectable, some of its words], from the element's innermost text
const out = { views: {} };
const look = async (view, yes, no = []) => {
  out.views[view] = JSON.parse(await ev(`(() => { const one = (sel, want) => {
    const all = [...document.querySelectorAll(sel)].filter(e => e.getClientRects().length && e.textContent.trim());
    if (!all.length) return [sel, want, null];
    const bad = all.find(e => { const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
      while (w.nextNode()) { if (!w.currentNode.data.trim()) continue;
        const p = w.currentNode.parentElement; if (want && p.closest("button, .from-head, .ad-row, .msg.from:not(.open)")) continue;
        if ((getComputedStyle(p).userSelect === "none") === want) return true; } });
    return [sel, want, !bad]; };
    return JSON.stringify([...${JSON.stringify(yes)}.map(s => one(s, true)), ...${JSON.stringify(no)}.map(s => one(s, false))]); })()`));
};
const mouse = (type, x, y, more = {}) => cmd("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons: 1, clickCount: 1, ...more });
const words = () => ev("String(getSelection())");
const back = () => ev("history.back()").then(() => sleep(400));
const openTask = n => ev(`dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: ${n} }, cancelable: true }))`);
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 2, mobile: true });
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `localStorage.setItem("companion.side.here", "hidden");
  localStorage.setItem("companion.side.away", "hidden"); window.copied = [];
  Object.defineProperty(navigator, "clipboard", { value: { writeText: async t => { copied.push(t); } } });` });
await cmd("Page.enable"); await cmd("Runtime.enable");
ws.addEventListener("message", m => { const d = JSON.parse(m.data); if (d.method === "Runtime.exceptionThrown") console.error("page:", d.params.exceptionDetails.exception?.description); });
const home = async () => {
  await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/?${Math.random()}` });
  await until("!!document.querySelector('section.home .tk-row') && !!document.querySelector('section.home .td-row')");
  await sleep(300);
};
await home();
await look("home", [], ["section.home .tk-row", "section.home .td-title"]);

// A task: its note's side, then Claude's
await openTask(4111);
await until(`!!document.querySelector('.tk-page .tp-steps')`);
await sleep(300);
await look("task", [".tk-page .tp-title", ".tp-steps"], [".tk-page .tp-bar", ".tp-segs", ".tp-addin"]);
out.step = await ev(`(async () => { document.querySelector(".tp-steps .pre.cmd > .copy").click(); await 0; return copied.at(-1); })()`);
await shot("task-step");
// a drag over the title selects it, and doesn't open its sheet
const t = JSON.parse(await ev(`(() => { const r = document.querySelector(".tk-page .tp-title").getBoundingClientRect(); return JSON.stringify([r.left, r.top + 14]); })()`));
await mouse("mousePressed", t[0] + 2, t[1]);
for (const dx of [20, 60, 120]) await mouse("mouseMoved", t[0] + dx, t[1]);
await mouse("mouseReleased", t[0] + 120, t[1]);
await sleep(200);
out.title = { words: await words(), sheet: await ev(`!!document.querySelector(".sheet")`) };
// a drag that ends on the line under the title keeps what it selected
await mouse("mousePressed", t[0] + 2, t[1]);
const under = JSON.parse(await ev(`(() => { const r = document.querySelector(".tp-meta").getBoundingClientRect(); return JSON.stringify([r.right - 4, r.bottom - 2]); })()`));
await mouse("mouseMoved", t[0] + 60, t[1]); await mouse("mouseMoved", ...under); await mouse("mouseReleased", ...under);
await sleep(200);
out.past = await words();
const seg = JSON.parse(await ev(`(() => { const r = document.querySelector('.tk-page .tp-segs [data-pane="1"]').getBoundingClientRect(); return JSON.stringify([r.left + 20, r.top + 15]); })()`));
await mouse("mousePressed", ...seg); await mouse("mouseReleased", ...seg);
out.released = await words();
await until(`!!document.querySelector('.tk-page .tt-log .pre.cmd')`);
await sleep(400);
await look("task thread", [".tt-log .msg.claude", ".tt-log .pre.cmd pre"]);
out.command = await ev(`(async () => { document.querySelector(".tt-log .pre.cmd > .copy").click(); await 0; return copied.at(-1); })()`);
await shot("task-command");
// Drawn anew while words of it are selected: they stay, the new lines come once they are let go
out.kept = JSON.parse(await ev(`(async () => { const { rewrite } = await import("/keepplace.js"), log = document.querySelector(".tt-log");
  const r = [], html = log.innerHTML, p = log.querySelector(".msg.claude p");
  getSelection().selectAllChildren(p);
  const was = String(getSelection());
  rewrite(log, html + '<div class="msg claude" id="n1">one</div>'); rewrite(log, html + '<div class="msg claude" id="n2">two</div>');
  r.push(p.isConnected && String(getSelection()) === was && !!was, !!log.querySelector("#n2"));
  getSelection().removeAllRanges();
  await new Promise(done => setTimeout(done, 600));
  r.push(!!log.querySelector("#n2"), !!log.querySelector("#n1"));
  // selected elsewhere: nothing waits
  getSelection().selectAllChildren(document.querySelector(".tk-page .tp-title"));
  rewrite(log, html); r.push(!log.querySelector("#n2"));
  getSelection().removeAllRanges();
  return JSON.stringify(r); })()`));

await home();
await openTask(4103);
await until(`!!document.querySelector('.tk-page .tp-note')`);
await look("note", [".tp-note"], [".tp-inner .tk-row"]);
// The note changed while a word of it is selected: the page keeps the old one, and a tick is of the box it shows
out.tick = JSON.parse(await ev(`(async () => { const { data } = await import("/taskdata.js"), t = data.tasks.find(x => x.number === 4103);
  const was = t.note, sent = [], real = window.fetch;
  window.fetch = (u, o) => { if (String(u).includes("/api/tasks/edit")) { sent.push(JSON.parse(o.body)); return new Promise(() => {}); } return real(u, o); };
  getSelection().selectAllChildren(document.querySelector(".tp-note p"));
  t.note = "- [ ] New first\\n" + was;
  dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4103 }, cancelable: true }));
  await new Promise(r => setTimeout(r, 100));
  const held = !document.querySelector(".tp-note").textContent.includes("New first");
  const box = [...document.querySelectorAll(".tp-note .tp-box")].at(-1); box.click();
  await new Promise(r => setTimeout(r, 100));
  return JSON.stringify([held, sent[0]?.note_base === was, sent[0]?.note.includes("- [x] Docs")]); })()`));
await home();
await openTask(4101);
await until(`!!document.querySelector('.tk-page .tp-segs')`);
await ev(`document.querySelector('.tk-page .tp-segs [data-pane="1"]').click()`);
await until(`!!document.querySelector('.tt-log .msg.added')`);
await look("task thread, cards", [".tt-log .msg.claude"], [".tt-log .msg.added .from-head", ".tt-log .steps"]);

await home();
await ev(`import("/api.js").then(a => { const id = document.querySelector('[data-act="open"][data-id]')?.dataset.id || a.store.state.sessions[0].id;
  dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id }, cancelable: true })); })`);
await until(`!!document.querySelector('body > .detail .log .msg')`);
await look("session", ["body > .detail .log .msg.claude"], ["body > .detail .dhead"]);

await home();
await ev(`Promise.all([import("/permission.js"), import("/api.js")]).then(([p, a]) => p.openPermission(a.store.state.sessions.find(s => s.permission?.review).id))`);
await until(`!!document.querySelector(".sheet.permission .pval")`);
await look("a permission", [".pval", ".ptool"], [".sheet .pill"]);

await home();
await show("tasks");
await until(`!!document.querySelector('.tk-app .af-row')`);
await ev(`[...document.querySelectorAll('.tk-app .af-rows .af-row')].find(r => r.textContent.includes("Nightdrive")).click()`);
await sleep(300);
await ev(`document.querySelector(".tk-pmbtn").click()`);
await until(`!!document.querySelector('.tk-pm .tt-log .msg.claude')`);
await look("a project manager", [".tk-pm .tt-log .msg.claude", ".tk-pm .tt-log .msg.you"], [".tk-pm .tp-bar"]);

await home();
await ev(`import("/ask.js").then(m => m.openAsk())`);
await until(`!!document.querySelector('.askview .log .msg.claude, .askview .ask-empty p')`);
await look("Ask Claude", [".askview .log"], [".askview .dhead"]);

await home();
await show("inbox");
await until(`!!document.querySelector(".irow")`);
await look("Inbox", [], [".irow"]);
await ev(`document.querySelector(".irow").click()`);
await until(`!!document.querySelector(".ibody")`);
await look("a message", [".ihead .who", ".ibody .md"], [".ifoot"]);

await home();
await show("notes");
await until(`!!document.querySelector(".nrow")`);
await ev(`document.querySelector(".nrow").click()`);
await until(`!!document.querySelector(".nbody .md")`);
await look("a note", [".nbody", ".nhead .who"], [".nhead .pill"]);

for (const [view, app, row, page, yes, no] of APPS) {
  await home();
  await show(app);
  await until(`!!document.querySelector('${row}')`);
  await ev(`document.querySelector('${row}').click()`);
  await until(`!!document.querySelector('${page}')`);
  await sleep(200);
  await look(view, yes, no);
}

await home();
await ev(`document.querySelector("section.home .td-row").click()`);
await until(`!!document.querySelector(".td-fact, .td-day .td-row")`);
if (!await ev(`!!document.querySelector(".td-fact")`)) { await ev(`document.querySelector(".td-day .td-row").click()`); await until(`!!document.querySelector(".td-fact")`); }
await look("an event", [".td-sheet .td-s-title", ".td-fact > span"], []);
await home();
await ev(`void import("/api.js").then(a => { a.ask("Sure?", "A command to read", "Yes"); })`);
await until(`!!document.querySelector(".ask-text")`);
await look("a question of the page's", [".ask-text"], [".sheet .pill"]);
console.log(JSON.stringify(out));
process.exit(0);
"""

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class SelectTest(unittest.TestCase):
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
                                        # each view a new page: one kept for Back holds its event stream, and six are all a host gets
                                        "--disable-features=BackForwardCache",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(DRIVE)
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), str(width), str(height), os.environ.get("SELECT_SHOTS", "")],
                                   capture_output=True, text=True, timeout=150)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def test_every_view(self):
        seen = self.drive(390, 844)
        for view, parts in seen["views"].items():
            for sel, want, ok in parts:
                with self.subTest(view, part=sel):
                    self.assertTrue(ok, "not there" if ok is None else "can't be selected" if want else "can be selected")
        # the copy buttons: a command written as inline code alone on its line, and a step's
        self.assertEqual(seen["command"], "tools/build.sh --ref dev --out site")
        self.assertEqual(seen["step"], "tools/build.sh")
        # dragged over, the title is selected and its sheet stays shut; a button pressed lets the words go
        self.assertTrue(seen["title"]["words"].strip(), seen["title"])
        self.assertFalse(seen["title"]["sheet"])
        self.assertTrue(seen["past"].strip())
        self.assertEqual(seen["released"], "")
        self.assertEqual(seen["tick"], [True, True, True])
        # selected and its node kept, nothing new yet; let go: the latest, not the one before it; elsewhere: at once
        self.assertEqual(seen["kept"], [True, False, True, False, True])


if __name__ == "__main__":
    unittest.main()
