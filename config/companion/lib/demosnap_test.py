"""demosnap.py: the demo recorded whole, the app's rules for answering from it, and the page walked through its apps
from the snapshot alone (headless Chromium) asking for nothing the snapshot lacks (#4996)."""
import base64
import datetime
import hashlib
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

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import demosnap  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")
# GETs the page may make that the demo has no answer for, and needn't: the app answers 404 as a computer without them
# does (push: the app's own registration; Ask Claude on the Hub: none)
MAY_MISS = ("/api/push", "/api/ask/state")

# Opens each app's tile, taps the first rows inside it, and goes back home. argv: the page's port, DevTools' port, a
# folder for a picture of each app
DRIVE = r"""
const [, , PORT, CDP, SHOTS] = process.argv;
import { writeFileSync } from "node:fs";
let list = [];
for (let i = 0; i < 100 && !list.some(t => t.type === "page"); i++) {
  try { const j = await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json(); if (Array.isArray(j)) list = j; } catch {}
  await new Promise(r => setTimeout(r, 100));
}
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map(); const errors = [];
ws.onmessage = m => { const d = JSON.parse(m.data);
  if (d.method === "Runtime.exceptionThrown") errors.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
  if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); } };
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async e => (await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result?.result?.value;
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return true; await sleep(100); } return false; };
const shot = async name => { const r = await cmd("Page.captureScreenshot", { format: "png" }); writeFileSync(`${SHOTS}/${name}.png`, Buffer.from(r.result.data, "base64")); };
await cmd("Page.enable"); await cmd("Runtime.enable");
await cmd("Emulation.setDeviceMetricsOverride", { width: 1180, height: 820, deviceScaleFactor: 1, mobile: true });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
const home = await until(`!!document.querySelector('[data-app]')`);
await sleep(800);
await shot("home");
const apps = await ev(`[...document.querySelectorAll('[data-app]')].map(e => e.dataset.app)`) || [];
for (const app of apps) {
  await ev(`document.querySelector('[data-app="${app}"]').click()`);
  await sleep(1200);
  // The first rows of what it lists: a task, a message, a note, an album (a tap on a row opens it)
  for (let i = 0; i < 3; i++) {
    await ev(`(() => { const rows = [...document.querySelectorAll('.app-view [data-id], .app-view [data-n], [data-msg], [data-note], [data-uri]')].filter(e => e.offsetParent);
                       rows[${i}]?.click(); })()`);
    await sleep(700);
  }
  await shot(app);
  await ev(`history.back()`); await sleep(300);
  await ev(`history.state && history.back()`); await sleep(500);
}
console.log(JSON.stringify({ home, apps, errors }));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Snapshot:
    """One recording for every test: it takes a second or two"""
    snap = None
    folder = None

    @classmethod
    def get(cls):
        if cls.snap is None:
            cls.folder = tempfile.mkdtemp()
            cls.path = os.path.join(cls.folder, "demo.json")
            cls.snap = demosnap.record(cls.path)
        return cls.snap


class ShiftTest(unittest.TestCase):
    def test_dates_move_by_whole_days(self):
        text = '{"today": "2026-12-14", "due": "2026-12-31T09:00", "at": "2026-11-20T10:15:00+02:00", "title": "2026-12-14 notes"}'
        self.assertEqual(json.loads(demosnap.shift(text, 3, 0)),
                         {"today": "2026-12-17", "due": "2027-01-03T09:00", "at": "2026-11-23T10:15:00+02:00",
                          "title": "2026-12-14 notes"})     # a date inside a title stays

    def test_epoch_seconds_and_ms_move_by_the_time_since(self):
        text = '{"started": 1797270057.4740415, "at": 1797273638232, "volume": 42, "uri": "spotify:track:1797270057", "n": [1797270000, 5]}'
        got = json.loads(demosnap.shift(text, 0, 86_400_000))
        self.assertAlmostEqual(got["started"], 1797270057.4740415 + 86400, places=3)
        self.assertEqual(got["at"], 1797273638232 + 86_400_000)
        self.assertEqual(got["n"], [1797270000 + 86400, 5])
        self.assertEqual((got["volume"], got["uri"]), (42, "spotify:track:1797270057"))   # not a time, not a number

    def test_opened_days_later_today_is_today(self):
        snap = {"recorded": 1_797_000_000_000, "today": "2026-12-11",
                "state": '{"at": 1797000000000}',
                "answers": {"/api/tasks": {"status": 200, "headers": {"Content-Type": "application/json"},
                                           "text": '{"today": "2026-12-11"}'}}}
        later = 1_797_000_000_000 + 3 * 86_400_000
        today = datetime.datetime.fromtimestamp(later / 1000).date()
        _, _, body = demosnap.answer(snap, "GET", "/api/tasks", "since=x", now_ms=later)
        self.assertEqual(json.loads(body)["today"], today.isoformat())
        event = demosnap.state_event(snap, now_ms=later).decode()
        self.assertEqual(json.loads(event.split("data: ", 1)[1])["at"], later)


class RecordTest(unittest.TestCase):
    def setUp(self):
        self.snap = Snapshot.get()

    def test_the_page_whole_as_the_apps_copy_checks_it(self):
        manifest = json.loads(self.snap["answers"]["/api/app/manifest"]["text"])
        self.assertIn("index.html", manifest["files"])
        for name, entry in manifest["files"].items():
            a = self.snap["answers"].get("/" + name)
            self.assertIsNotNone(a, name)
            body = base64.b64decode(a["b64"]) if "b64" in a else a["text"].encode()
            self.assertEqual(hashlib.sha256(body).hexdigest(), entry["sha256"], name)

    def test_the_state_and_what_the_lists_name(self):
        state = json.loads(self.snap["state"])
        self.assertTrue(state["demo"])
        answers = self.snap["answers"]
        for s in state["sessions"]:
            self.assertTrue(f"/api/sessions/{s['id']}/log" in answers, s["id"])
        tasks = json.loads(answers["/api/tasks"]["text"])
        for t in tasks["tasks"]:
            if t["number"]:         # one added on another device has none yet
                self.assertTrue(f"/api/tasks/{t['number']}" in answers, t)
        for m in json.loads(answers["/api/inbox"]["text"])["messages"]:
            self.assertTrue(f"/api/inbox/{m['id']}" in answers, m["id"])
        for n in json.loads(answers["/api/notes"]["text"])["notes"]:
            self.assertTrue(f"/api/notes/note?id={n['id']}" in answers, n["id"])
        self.assertTrue(any(k.startswith("/api/deck/album?uri=spotify:album:") for k in answers))
        self.assertTrue(all(a["status"] == 200 for a in answers.values()))

    def test_answers(self):
        code, _, body = demosnap.answer(self.snap, "POST", "/api/send")
        self.assertEqual((code, json.loads(body)["error"]), (409, demosnap.DENIED))
        code, headers, _ = demosnap.answer(self.snap, "GET", "/api/tasks", "since=0123")   # its path's answer
        self.assertEqual((code, headers["Content-Type"]), (200, "application/json"))
        note = next(k for k in self.snap["answers"] if k.startswith("/api/notes/note?id=") and " " in k)
        path, _, query = note.partition("?")
        self.assertEqual(demosnap.answer(self.snap, "GET", path, query.replace(" ", "%20"))[0], 200)   # as the page encodes it
        self.assertEqual(demosnap.answer(self.snap, "GET", "/api/nothing")[0], 404)
        code, _, body = demosnap.answer(self.snap, "GET", "/api/maps/traffic", "box=24.92,60.17,24.98,60.20")   # any part of the map
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["items"])


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class WalkTest(unittest.TestCase):
    def test_the_page_walks_its_apps_from_the_snapshot_alone(self):
        Snapshot.get()
        httpd = demosnap.serve(Snapshot.path, 0)
        missed = []
        handler = httpd.RequestHandlerClass
        original = handler._out

        def out(self, status, headers, body):
            if status == 404:
                missed.append(self.path)
            original(self, status, headers, body)
        handler._out = out
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        cdp = free_port()
        shots = os.environ.get("DEMOSNAP_SHOTS") or tempfile.mkdtemp()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--enable-unsafe-swiftshader", "--no-first-run",
                                        # Maps' tiles and search are the real services': not from a test
                                        "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(DRIVE)
                p = subprocess.run([NODE, script, str(httpd.server_address[1]), str(cdp), shots],
                                   capture_output=True, text=True, timeout=120)
            finally:
                browser.terminate()
                browser.wait(10)
                httpd.shutdown()
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        seen = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertTrue(seen["home"])
        self.assertTrue({"tasks", "inbox", "notes"} <= set(seen["apps"]), seen["apps"])
        self.assertEqual(seen["errors"], [])
        self.assertEqual(sorted({m for m in missed if m.split("?")[0] not in MAY_MISS}), [])


if __name__ == "__main__":
    unittest.main()
