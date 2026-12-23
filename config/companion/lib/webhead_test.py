"""The connection's dot in a phone's view heads (web/viewhead.js, appframe.js, #5842): right after the view's name, never
among the head's buttons, and those buttons of one shape and height, in Ask Claude's drawer and every app's view. A sync
that needs a look still says why by a tap on the dot, which is not the name's own (its menu stays shut). The demo's
server in a headless Chromium at an iPhone's size, driven through DevTools.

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
const load = async () => {
  await cmd("Page.navigate", { url: "about:blank" });
  await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
  await until(`!!document.querySelector(".tile[data-app=notes]")`);
};
// The head's parts, left to right: the name's end (its words', not its box), the dot, the buttons after the name
// Measured once it stands still: on a busy computer its words, font and buttons come one after another
const head = async (sel, name) => {
  let was = "";
  for (let t = 0; t < 5000; t += 150) {
    const now = JSON.stringify(await measured(sel, name));
    if (now === was && JSON.parse(now).gap > 0) break;
    was = now;
    await sleep(150);
  }
  return JSON.parse(was);
};
const measured = async (sel, name) => {
  await until(`!!document.querySelector(${JSON.stringify(sel)})?.querySelector(${JSON.stringify(name)})?.textContent`);
  return JSON.parse(await ev(`JSON.stringify((() => {
    const h = document.querySelector(${JSON.stringify(sel)}), n = h.querySelector(${JSON.stringify(name)});
    const words = document.createRange(); words.selectNodeContents(n);
    const chev = h.querySelector(".af-chev")?.getBoundingClientRect(), end = words.getBoundingClientRect().right;
    const dot = h.querySelector(".vh-link").getBoundingClientRect();
    const buttons = [...h.querySelectorAll("button")].map(b => ({ r: b.getBoundingClientRect(), s: getComputedStyle(b), b }))
      .filter(x => x.r.width && x.r.left > end && !x.b.closest(".dk-switch"));
    return { gap: dot.left - Math.max(end, chev?.width ? chev.right : 0), dots: h.querySelectorAll(".vh-link").length, dot: dot.width,
             before: buttons.filter(x => x.r.left < dot.right).length, count: buttons.length,
             shapes: [...new Set(buttons.map(x => x.r.width + "x" + x.r.height + " " + x.s.borderRadius))] };
  })())`));
};
const tap = async a => {
  await until(`!!document.querySelector(".tile[data-app=${a}]")`);     // a card of its own data may come after the rest
  await ev(`document.querySelector(".tile[data-app=${a}]").click()`);
};
const out = {};
await load();
await ev(`import("/ask.js").then(m => m.openAsk())`);
out.ask = await head(".askview .dhead", ".af-name");
for (const a of ["deck", "notes", "inbox", "reader", "recorder", "podcasts", "studio"]) {
  await load(); await tap(a);
  out[a] = await head(".detail .af-head", ".af-name");
}
await load(); await tap("sessions");
out.sessions = await head(".vhead", "h2");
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
await ev(`document.querySelector(".tk-pmbtn").click()`);
out.manager = await head(".tk-app.pmed .tk-pm .tp-bar", ".tp-back span");
// The dot's why, by a tap where the dot is
await load(); await tap("inbox");
await head(".detail .af-head", ".af-name");
await sleep(600);        // the view's slide in
out.why = JSON.parse(await ev(`import("/viewhead.js").then(m => { const v = document.querySelector(".detail");
  m.linkTrouble(v, "Inbox: Offline"); const r = v.querySelector(".vh-link").getBoundingClientRect();
  document.elementFromPoint(r.left + 4, r.top + 4).click();
  return JSON.stringify({ menu: v.querySelector(".af-app").classList.contains("drawer"), said: document.body.innerText.includes("Inbox: Offline") }); })`));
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
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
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
        for name, h in seen.items():
            with self.subTest(view=name):
                self.assertEqual((h["dots"], h["dot"]), (1, 8), h)
                self.assertTrue(0 < h["gap"] <= 20, h)          # right after the name (and its chevron)
                self.assertEqual(h["before"], 0, h)             # no button between them
                self.assertLessEqual(len(h["shapes"]), 1, h)
                if h["shapes"]:
                    self.assertEqual(h["shapes"], ["44x44 10px"], h)
        self.assertEqual(seen["ask"]["count"], 2)
        self.assertGreaterEqual(seen["project"]["count"], 2)


if __name__ == "__main__":
    unittest.main()
