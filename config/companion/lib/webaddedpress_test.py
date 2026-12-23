"""A Task added card's buttons in a session's view (web/addedcard.js, detail.js) do their own thing only (#5759): the
view's click handler took them for the session's too, and posted /api/sessions/ID/do beside /api/tasks/N/do. The demo's
server in a headless Chromium at a phone's size, its session's log one with three such cards; each button is pressed
and what the page posts is written down.

    .github/ci/check.py --test config/companion/lib/webaddedpress_test.py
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
import taskruns  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")
LOG = [{"role": "assistant", "kind": "text", "text": "Three tasks."},
       *(taskruns._added((n, f"T{n}")) for n in (4109, 4112, 4113))]

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port
DRIVE = r"""
const [, , PORT, CDP] = process.argv;
const sleep = ms => new Promise(r => setTimeout(r, ms));
let page;
for (let i = 0; i < 100 && !page; i++) {
  try { page = (await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json()).find(t => t.type === "page"); } catch { }
  if (!page) await sleep(100);
}
if (!page) { console.error("no page from DevTools"); process.exit(2); }
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map();
ws.onmessage = m => { const d = JSON.parse(m.data); if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); } };
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async e => {
  const r = (await cmd("Runtime.evaluate", { expression: e, returnByValue: true })).result;
  if (r?.exceptionDetails) { console.error(r.exceptionDetails.exception?.description || e); process.exit(3); }
  return r?.result?.value;
};
const until = async e => {
  for (let t = 0; t < 10000; t += 100) { if (await ev(e)) return; await sleep(100); }
  console.error("never came: " + e); process.exit(4);
};
await cmd("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
await cmd("Page.enable");
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `window.posts = []; window.opens = [];
  const real = window.fetch;
  window.fetch = (path, o) => { if (o?.method === "POST") posts.push(String(path)); return real(path, o); };
  addEventListener("nightdrive:open-task", e => opens.push(e.detail.number));` });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('[data-act="open"][data-id]')`);
await ev(`dispatchEvent(new CustomEvent("nightdrive:open-session", { cancelable: true,
  detail: { id: document.querySelector('[data-act="open"][data-id]').dataset.id } }))`);
const button = (n, act) => `document.querySelector('body > .detail .msg.added[data-added="ademo-${n}"] button[data-act="${act}"]')`;
const out = {};
for (const [n, act] of [[4109, "do"], [4112, "undo"], [4113, "open"]]) {
  await until(`!!${button(n, act)}`);
  await ev(`posts.length = 0; ${button(n, act)}.click()`);
  await sleep(700);
  out[act] = await ev("posts.filter(p => /^\\/api\\/(sessions|tasks)\\//.test(p))");
}
out.opened = await ev("opens");
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class AddedPressTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state = server.Handler.state = server.State(True)
        state.sessions.log = lambda *_: LOG
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.httpd.daemon_threads = True
        server.Handler.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_each_button_does_its_own_thing_only(self):
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(DRIVE)
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp)], capture_output=True, text=True, timeout=60)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        seen = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(seen, {"do": ["/api/tasks/4109/do"], "undo": ["/api/tasks/undo"], "open": [], "opened": [4113]})


if __name__ == "__main__":
    unittest.main()
