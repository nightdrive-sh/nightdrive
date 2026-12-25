"""A tap at the screen's very top scrolls what is in view to its start (web/totop.js, #5971): the app's
`nightdrive-top` finds the box to scroll by itself. The home, an app's list, a sheet and not the page behind it, the
phone's side panel, a conversation that opens at its end; on an iPad the column under the tap, the main one when its place
isn't known. No draft, focus or selection goes with it, and with Reduce Motion it jumps. The demo's server in a headless
Chromium driven through its DevTools protocol; iOS's side of the tap is the app's (nightdrive-companion).

    .github/ci/check.py --test config/companion/lib/webtotop_test.py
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

# Runs STEPS, which fill out, and prints it as one JSON object. argv: the page's port, DevTools' port, width, height, STEPS
DRIVE = r"""
const [, , PORT, CDP, W, H, STEPS] = process.argv;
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
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async e => {
  const r = (await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result;
  if (r?.exceptionDetails) { console.error(r.exceptionDetails.exception?.description || e); process.exit(3); }
  return r?.result?.value;
};
const until = async (e, ms = 8000) => {
  for (let t = 0; t < ms; t += 100) { if (await ev(e)) return; await sleep(100); }
  console.error("never came: " + e); process.exit(4);
};
const still = on => cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: on ? "reduce" : "no-preference" }] });
const place = sel => ev(`Math.round(document.querySelector('${sel}').scrollTop)`);
const down = async (sel, px = 400) => { await ev(`document.querySelector('${sel}').scrollTop = ${px}`); await sleep(100); };
const tap = x => ev(`dispatchEvent(new CustomEvent("nightdrive-top", { detail: { x: ${x ?? null} } }))`);
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
await still(true);        // views open in place, without their slide
// The demo's lists are short: each is made longer than the screen, in a way that stays when its rows are written anew
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `localStorage.setItem("companion.side.here", "hidden");
  localStorage.setItem("companion.side.away", "hidden");
  document.addEventListener("DOMContentLoaded", () => { const s = document.createElement("style");
    s.textContent = ".af-list::after, .irows::after, .nrows::after, .nbody::after, .af-rows::after, .side::after { content: ''; display: block; flex: none; height: 3000px; }";
    document.head.append(s); });` });
await cmd("Page.enable");
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until("!!document.querySelector('section.home .tk-row') && !!document.querySelector('section.home .td-row')");
await sleep(500);
await (new (Object.getPrototypeOf(async () => {}).constructor)("ev", "until", "still", "place", "down", "tap", "sleep", "out", STEPS))(
  ev, until, still, place, down, tap, sleep, out);
console.log(JSON.stringify(out));
process.exit(0);
"""

PHONE = r"""
await down("section.home", 300);
await tap();
out.jump = await place("section.home");          // Reduce Motion: there at once
await still(false);
await down("section.home", 300);
out.glide = await ev(`new Promise(done => { const box = document.querySelector("section.home"), at = [];
  dispatchEvent(new CustomEvent("nightdrive-top", { detail: { x: null } }));
  const look = () => { at.push(Math.round(box.scrollTop)); at.length < 60 && box.scrollTop > 0 ? requestAnimationFrame(look) : done(at); };
  requestAnimationFrame(look); })`);
await sleep(400);         // its last frames, under half a px from the top
// a finger on the list ends the glide where it is
await down("section.home", 300);
out.held = await ev(`new Promise(done => { const box = document.querySelector("section.home");
  dispatchEvent(new CustomEvent("nightdrive-top", { detail: { x: null } }));
  const look = () => {
    if (box.scrollTop >= 300) return requestAnimationFrame(look);
    box.dispatchEvent(new Event("touchstart"));
    const at = box.scrollTop;
    setTimeout(() => done([at, box.scrollTop]), 500);
  };
  requestAnimationFrame(look); })`);
await still(true);
// the side panel over the page
await down("section.home", 250);
await ev(`document.querySelector(".side-btn").click()`); await sleep(400);
await down(".side"); await tap();
out.panel = [await place(".side"), await place("section.home")];
await ev(`document.querySelector(".side-scrim").click()`); await sleep(400);
// an app's list
await ev(`document.querySelector('[data-app="inbox"]').click()`);
await until(`!!document.querySelector(".irow")`); await sleep(300);
const list = ".irows";
await down(list); await tap();
out.inbox = await place(list);
// a sheet over it: a short one scrolls nothing, a long one itself, what is written in it as it was
await down(list);
await ev(`import("/api.js").then(m => { window.s = m.sheet("<p>Short</p>"); })`);
await tap();
out.short = await place(list);
await ev(`s.close(); import("/api.js").then(m => { window.pressed = 0;
  window.s = m.sheet('<button>Go</button><textarea>a draft of mine</textarea><div style="height:3000px"></div>');
  s.el.querySelector("button").onclick = () => pressed++;
  const t = s.el.querySelector("textarea"); t.focus(); t.setSelectionRange(2, 7); })`);
await down(".sheet"); await tap();
out.sheet = [await place(".sheet"), await place(list)];
out.draft = await ev(`(t => [document.activeElement === t, t.value, t.selectionStart, t.selectionEnd, pressed])(s.el.querySelector("textarea"))`);
await ev(`s.close(); document.querySelector("body > .detail").dispatchEvent(new CustomEvent("leave"))`);
await until(`!document.querySelector("body > .detail")`);
// a session: at its end when opened, at its start after the tap and through the next looks at its log, the way back lit;
// the question's card under it, the larger box on this short screen, isn't what is scrolled
await ev(`(id => dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id }, cancelable: true })))(document.querySelector('[data-act="open"][data-id]').dataset.id)`);
await until(`!!document.querySelector("body > .detail .log .msg")`);
await ev(`document.querySelector("body > .detail .log").insertAdjacentHTML("afterbegin", '<div class="msg" style="flex:none;height:2000px"></div>')`);
await sleep(300);
out.card = await ev(`(q => !!q && q.scrollHeight > q.clientHeight + 1)(document.querySelector("body > .detail .dfoot .qs"))`);
const log = "body > .detail .log";
out.end = await place(log);
await still(false);
await tap(); await sleep(600);
await ev(`document.querySelector("${log}").lastElementChild.append(" and more")`); await sleep(200);
out.start = [await place(log), await ev(`!!document.querySelector("body > .detail .te-go.on")`)];
"""

IPAD = r"""
const both = async (left, right, x) => { await down(left); await down(right); await tap(x); return [await place(left), await place(right)]; };
const mid = sel => ev(`(r => r.left + r.width / 2)(document.querySelector('${sel}').getBoundingClientRect())`);
await ev(`document.querySelector('[data-app="notes"]').click()`);
await until(`!!document.querySelector(".nrow")`);
await ev(`document.querySelector(".nrow").click()`);
await until(`!!document.querySelector(".nbody")`); await sleep(400);
out.left = await both(".nrows", ".nbody", await mid(".nrows"));
out.right = await both(".nrows", ".nbody", await mid(".nbody"));
out.unknown = await both(".nrows", ".nbody", null);
// a column with nothing to scroll: the main one
await ev(`document.head.insertAdjacentHTML("beforeend", "<style>.nrows::after { display: none !important }</style>")`);
await down(".nbody"); await tap(await mid(".nrows"));
out.fallback = await place(".nbody");
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class ToTopTest(unittest.TestCase):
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

    def drive(self, width, height, steps):
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(DRIVE)
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), str(width), str(height), steps],
                                   capture_output=True, text=True, timeout=90)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def test_phone(self):
        s = self.drive(390, 600, PHONE)
        self.assertEqual(s["jump"], 0)
        glide = s["glide"]
        self.assertEqual(glide[-1], 0)
        self.assertGreater(len([y for y in glide if 0 < y < 300]), 3, glide)     # on its way, not at once
        self.assertEqual(glide, sorted(glide, reverse=True))
        self.assertGreater(s["held"][0], 0)
        self.assertEqual(s["held"][0], s["held"][1])
        self.assertEqual(s["panel"], [0, 250])                # the panel, not the home beside it
        self.assertEqual(s["inbox"], 0)
        self.assertEqual(s["short"], 400)                     # nothing in the sheet scrolls, nor what is behind it
        self.assertEqual(s["sheet"], [0, 400])
        self.assertEqual(s["draft"], [True, "a draft of mine", 2, 7, 0])
        self.assertTrue(s["card"])
        self.assertGreater(s["end"], 1000)
        self.assertEqual(s["start"], [0, True])

    def test_ipad(self):
        s = self.drive(1180, 820, IPAD)
        self.assertEqual(s["left"], [0, 400])
        self.assertEqual(s["right"], [400, 0])
        self.assertEqual(s["unknown"], [400, 0])              # the note, the larger one
        self.assertEqual(s["fallback"], 0)


if __name__ == "__main__":
    unittest.main()
