"""Companion's Sessions on a phone while the scan for them doesn't answer (#5954): it doesn't say there are none before
they could be read, keeps those it has through a scan that takes too long, and says none only when there are none. The
demo's server with the computer's own Sessions over a stand-in claude-sessions, in a headless Chromium driven through
DevTools. SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/websessionsscan_test.py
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
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
import sessions  # noqa: E402
import sessionscan  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height, the file that says how the scan does
DRIVE = r"""
import { writeFileSync } from "node:fs";
const [, , PORT, CDP, W, H, MODE] = process.argv;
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
const ev = async e => (await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result?.result?.value;
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return true; await sleep(100); } return false; };
const SHOTS = process.env.SHOTS;
const shot = async name => { if (SHOTS) (await import("node:fs")).writeFileSync(`${SHOTS}/${name}-${W}.png`,
  Buffer.from((await cmd("Page.captureScreenshot", { format: "png" })).result.data, "base64")); };
const out = {};
const scan = how => writeFileSync(MODE, how);
const TEXT = `document.querySelector("section.sessions").innerText`;
await cmd("Page.enable");
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 2, mobile: true });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('[data-tile="sessions"]')`);
await sleep(1500);
out.tileUnread = await ev(`document.querySelector('[data-tile="sessions"]').innerText`);
await ev(`document.querySelector('[data-tile="sessions"]').click()`);
await sleep(800);
out.unread = await ev(TEXT);
await shot("unread");
scan("runs");
await until(`${TEXT}.includes("#7 Winter roads")`);
out.runs = await ev(TEXT);
await shot("runs");
scan("slow");
await sleep(4500);
out.slow = await ev(TEXT);
await shot("slow");
scan("none");
await until(`!${TEXT}.includes("#7 Winter roads")`);
out.none = await ev(TEXT);
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


RUN = {"address": "", "id": "0123abcd-0000-4000-8000-00000000cafe", "dir": "/w", "status": "busy", "task": 7,
       "name": "#7 Winter roads", "title": "Winter roads", "project": "Demo"}


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class SessionsScanTest(unittest.TestCase):
    def setUp(self):
        tmp = self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        self.mode = os.path.join(tmp, "mode")
        with open(self.mode, "w") as f:
            f.write("slow")
        script = os.path.join(tmp, "claude-sessions")
        with open(script, "w") as f:
            f.write(f"""#!/bin/bash
case $(cat "{self.mode}") in
  slow) exec sleep 3 ;;
  runs) echo '{json.dumps([RUN])}' ;;
  none) echo '[]' ;;
esac
""")
        os.chmod(script, 0o755)
        shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../topbar/scripts/cached"), tmp)
        st = server.State(True)
        st.sessions = sessions.Sessions()
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        httpd.daemon_threads = True
        for p in (mock.patch.object(sessions, "SESSIONS", script), mock.patch.object(sessions, "STATE", tmp),
                  mock.patch.object(sessions, "_run_json", lambda argv, d: [] if argv[-1] == "clients" else d),
                  mock.patch.object(sessionscan, "TIMEOUT", 1), mock.patch.dict(os.environ),
                  mock.patch.object(server.Handler, "state", st),
                  mock.patch.object(server.Handler, "port", httpd.server_address[1])):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("XDG_RUNTIME_DIR", None)     # cached keeps nothing: each scan is this test's
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        threading.Thread(target=st.loop, daemon=True).start()

    def test_phone(self):
        cdp = free_port()
        browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                    f"--user-data-dir={self.tmp}/profile", f"--remote-debugging-port={cdp}", "about:blank"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            script = os.path.join(self.tmp, "drive.mjs")
            with open(script, "w") as f:
                f.write(DRIVE)
            p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), "440", "956", self.mode],
                               capture_output=True, text=True, timeout=90)
        finally:
            browser.terminate()
            browser.wait(10)
            time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        s = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertNotIn("No sessions", s["tileUnread"])
        self.assertIn("Reading the sessions", s["unread"])
        self.assertIn("#7 Winter roads", s["runs"])
        self.assertIn("#7 Winter roads", s["slow"])
        self.assertNotIn("#7 Winter roads", s["none"])
        self.assertIn("No Claude Code sessions", s["none"])


if __name__ == "__main__":
    unittest.main()
