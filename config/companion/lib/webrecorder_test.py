"""Recorder on the page (#5511): the home's Recorder card with how many are on their way; its view lists the demo's
recordings newest first with their length, where each is and the transcript's start; with the app's recorder (bridge
6, a stand-in here) Record turns the list's top into the recording's time with Pause and Save, Pause into Go on, and
Save back into Record, the card saying Recording meanwhile; a transcribed recording opens its transcript with each
paragraph's time, beside the list on an iPad across (the side panel hidden) and in its place on a phone, where ← goes back to the list. In a
browser (no bridge) there is no Record. The demo's server in a headless Chromium driven through DevTools;
RECORDER_SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webrecorder_test.py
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

# The app's recorder as bridge 6 has it (protocol.md › The app): its state comes back as the "nightdrive-recorder" event
BRIDGE = r"""
window.nightdrive = { app: "ios", version: 6, device: "iPhone", recorder: (() => {
  let s = { state: "idle", seconds: 0, level: 0, name: "" };
  const emit = () => setTimeout(() => dispatchEvent(new CustomEvent("nightdrive-recorder", { detail: { ...s } })), 0);
  return { look: emit,
    start() { s = { state: "recording", seconds: 72.4, level: 0.6, name: "2026-12-20 09.14 iPhone" }; emit(); },
    pause() { s = { ...s, state: "paused", level: 0 }; emit(); },
    resume() { s = { ...s, state: "recording" }; emit(); },
    save() { s = { state: "idle", seconds: 0, level: 0, name: "" }; emit(); } };
})() };
"""

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height, bridge 1|0, shots or ""
DRIVE = r"""
import { writeFileSync } from "node:fs";
const [, , PORT, CDP, W, H, BRIDGE, SHOTS] = process.argv;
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
const shot = async name => {
  if (!SHOTS) return;
  const r = await cmd("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${SHOTS}/${name}-${W}x${H}${BRIDGE === "1" ? "" : "-browser"}.png`, Buffer.from(r.result.data, "base64"));
};
const seen = e => `(() => { const el = document.querySelector(${JSON.stringify(e)}); return !!el && el.getClientRects().length > 0; })()`;
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
// The side panel hidden: beside it a view is one pane at a time (sidepanel.js), as on a phone
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `for (const k of ["here", "away"]) localStorage.setItem("companion.side." + k, "hidden");` });
if (BRIDGE === "1") await cmd("Page.addScriptToEvaluateOnNewDocument", { source: process.env.BRIDGE_JS });
await cmd("Page.enable");
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('section.home [data-tile="recorder"]') && !!document.querySelector('.presence')`);
await until(`/on the way/.test(document.querySelector('[data-tile="recorder"] .tile-state')?.textContent || "")`);
out.card = await ev(`document.querySelector('[data-tile="recorder"] .tile-state').textContent`);
await ev(`document.querySelector('[data-tile="recorder"]').click()`);
await until(`document.querySelectorAll('.recorder .rc-row').length === 3`);
await sleep(300);
out.rows = await ev(`JSON.stringify([...document.querySelectorAll('.recorder .rc-row')].map(r => ({
  name: r.querySelector('b').textContent, sub: r.querySelector('.af-t > span').textContent,
  snip: r.querySelector('.rc-snip')?.textContent || "" })))`);
out.head = await ev(`document.querySelector('.recorder .af-count').textContent`);
out.record = await ev(seen('.recorder [data-act="start"]'));
await shot("list");
if (BRIDGE === "1") {
  await ev(`document.querySelector('.recorder [data-act="start"]').click()`);
  out.recording = await until(`document.querySelector('.recorder .rc-time')?.textContent === "1:12"`);
  out.buttons = await ev(`[...document.querySelectorAll('.recorder .rc-btns .pill')].map(b => b.querySelector('span').textContent).join("|")`);
  out.cardRecording = await ev(`document.querySelector('[data-tile="recorder"] .tile-state').textContent`);
  await shot("recording");
  await ev(`document.querySelector('.recorder [data-act="pause"]').click()`);
  out.paused = await until(`!!document.querySelector('.recorder .rc-deck.paused [data-act="resume"]')`);
  await ev(`document.querySelector('.recorder [data-act="save"]').click()`);
  out.saved = await until(`!!document.querySelector('.recorder [data-act="start"]')`);
}
await ev(`[...document.querySelectorAll('.recorder .rc-row')].find(r => r.dataset.name === "Standup notes").click()`);
await until(`document.querySelectorAll('.recorder .rc-text p').length === 2`);
await sleep(300);
out.marks = await ev(`[...document.querySelectorAll('.recorder .rc-at')].map(b => b.textContent).join("|")`);
out.paneTitle = await ev(`document.querySelector('.recorder .rc-head b').textContent`);
out.listBeside = await ev(seen('.recorder .rc-body'));
out.back = await ev(seen('.recorder .rc-head .rc-back'));
await shot("transcript");
if (out.back) {
  await ev(`document.querySelector('.recorder .rc-head .rc-back').click()`);
  out.backToList = await until(seen('.recorder .rc-body'));
}
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class RecorderPageTest(unittest.TestCase):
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

    def drive(self, width, height, bridge=True):
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run", "--mute-audio",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(DRIVE)
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), str(width), str(height),
                                    "1" if bridge else "0", os.environ.get("RECORDER_SHOTS", "")],
                                   capture_output=True, text=True, timeout=90, env=dict(os.environ, BRIDGE_JS=BRIDGE))
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def check_list(self, s):
        self.assertEqual("1 on the way", s["card"])
        rows = json.loads(s["rows"])
        self.assertEqual(["2026-12-20 07.55 iPad", "2026-12-19 08.42 iPhone", "Standup notes"], [r["name"] for r in rows])
        self.assertEqual(["0:41 · Transcribing", "1:34", "8:32"], [r["sub"] for r in rows])
        self.assertEqual("", rows[0]["snip"])
        self.assertTrue(rows[1]["snip"].startswith("Idea for the bottom bar"))
        self.assertNotIn("[00:00]", rows[1]["snip"])
        self.assertEqual("3 recordings", s["head"])

    def check_recording(self, s):
        self.assertTrue(s["record"])
        self.assertTrue(s["recording"])
        self.assertEqual("Pause|Save", s["buttons"])
        self.assertEqual("Recording 1:12", s["cardRecording"])
        self.assertTrue(s["paused"])
        self.assertTrue(s["saved"])

    def check_transcript(self, s):
        self.assertEqual("Standup notes", s["paneTitle"])
        self.assertEqual("00:00|04:10", s["marks"])

    def test_ipad_landscape(self):
        s = self.drive(1180, 820)
        self.check_list(s)
        self.check_recording(s)
        self.check_transcript(s)
        self.assertTrue(s["listBeside"])        # the list stays beside the transcript
        self.assertFalse(s["back"])

    def test_phone(self):
        s = self.drive(390, 844)
        self.check_list(s)
        self.check_recording(s)
        self.check_transcript(s)
        self.assertFalse(s["listBeside"])       # the transcript in the list's place
        self.assertTrue(s["back"])
        self.assertTrue(s["backToList"])

    def test_browser_has_no_record(self):
        s = self.drive(1180, 820, bridge=False)
        self.check_list(s)
        self.assertFalse(s["record"])
        self.check_transcript(s)


if __name__ == "__main__":
    unittest.main()
