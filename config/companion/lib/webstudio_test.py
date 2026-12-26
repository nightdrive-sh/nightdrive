"""Studio on the page (#5328): the home's Studio card among the low ones, and the home's grid with more than six of them:
up to three in a row on an iPad, the rows full and even and all of it on one screen, two in a row on a phone. What the grid
does with however many cards there are, not how many: every new app brings one (#6033). The Studio view lists the songs newest first with their length, a tap plays one (its button turns to pause, a position
bar under it) and a second tap pauses it. The demo's server serves a made-up Hub folder of two songs (one a real
AAC made with ffmpeg) in a headless Chromium driven through DevTools; STUDIO_SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webstudio_test.py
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
import studioview  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")
FFMPEG = shutil.which("ffmpeg")

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height, shots folder or ""
DRIVE = r"""
import { writeFileSync } from "node:fs";
const [, , PORT, CDP, W, H, SHOTS] = process.argv;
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
  writeFileSync(`${SHOTS}/${name}-${W}x${H}.png`, Buffer.from(r.result.data, "base64"));
};
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
// The app's Desktop card too, as in the app (tilecards.js desktopCard)
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: "window.nightdrive = { desktop() {} };" });
await cmd("Page.enable");
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('section.home [data-tile="studio"]') && !!document.querySelector('.presence')`);
await until(`/song/.test(document.querySelector('[data-tile="studio"] .tile-state')?.textContent || "")`);
await sleep(400);
out.home = await ev(`JSON.stringify((() => {
  const box = document.querySelector('section.home');
  const low = [...box.querySelectorAll('.tile.low')].map(t => { const r = t.getBoundingClientRect();
    return { id: t.dataset.tile, top: Math.round(r.top), bottom: Math.round(r.bottom), left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width) }; });
  return { low, state: document.querySelector('[data-tile="studio"] .tile-state').textContent,
           scrolls: box.scrollHeight > box.clientHeight + 1, height: innerHeight };
})())`);
await shot("home");
await ev(`document.querySelector('[data-tile="studio"]').click()`);
await until(`document.querySelectorAll('.studio .srow').length === 2`);
await sleep(300);
const rows = `JSON.stringify([...document.querySelectorAll('.studio .srow')].map(r => ({ name: r.querySelector('b').textContent,
  sub: r.querySelector('.af-t > span').textContent, on: r.classList.contains('on'), bar: !!r.querySelector('.spos'),
  button: r.querySelector('.splay').getAttribute('aria-label') })))`;
out.rows = await ev(rows);
out.head = await ev(`document.querySelector('.studio .af-count').textContent`);
await shot("list");
out.canAac = await ev(`new Audio().canPlayType('audio/mp4; codecs="mp4a.40.2"')`);
await ev(`document.querySelector('.studio .srow .splay').click()`);
out.started = await until(`document.querySelector('.studio .srow.on .splay')?.getAttribute('aria-label')?.startsWith('Pause')`, 6000);
out.playingRows = await ev(rows);
await sleep(1200);
await shot("playing");
out.position = await ev(`+document.querySelector('.studio .spos')?.value || 0`);
await ev(`document.querySelector('.studio .srow.on .splay').click()`);
out.paused = await until(`document.querySelector('.studio .srow.on .splay')?.getAttribute('aria-label')?.startsWith('Play')`, 3000);
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE and FFMPEG, "needs Chromium, Node and ffmpeg for a headless page")
class StudioPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        hub = os.path.join(cls.tmp.name, "studio-hub", "desk")
        os.makedirs(hub)
        subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                        "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", os.path.join(hub, "Night drive.m4a")],
                       check=True)
        now = int(time.time())
        with open(os.path.join(hub, "Night drive.json"), "w") as f:
            json.dump({"name": "Night drive", "seconds": 6.0, "changed": now - 60, "sha": "x"}, f)
        with open(os.path.join(hub, "Bassline.m4a"), "wb") as f:
            f.write(b"not played")
        with open(os.path.join(hub, "Bassline.json"), "w") as f:
            json.dump({"name": "Bassline sketch", "seconds": 154.4, "changed": now - 3 * 86400}, f)
        root = os.path.join(cls.tmp.name, "studio-hub")
        # The demo's server with this folder for its songs
        cls.patch = mock.patch.object(studioview, "demo", lambda now: studioview.songs(root))
        cls.patch_file = mock.patch.object(studioview, "root", lambda: __import__("pathlib").Path(root))
        cls.patch.start()
        cls.patch_file.start()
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
        cls.patch.stop()
        cls.patch_file.stop()
        cls.tmp.cleanup()

    def drive(self, width, height):
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                        "--autoplay-policy=no-user-gesture-required", "--mute-audio",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(DRIVE)
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), str(width), str(height),
                                    os.environ.get("STUDIO_SHOTS", "")], capture_output=True, text=True, timeout=90)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def check_view(self, s):
        rows = json.loads(s["rows"])
        self.assertEqual(["Night drive", "Bassline sketch"], [r["name"] for r in rows])     # newest first
        self.assertEqual(["0:06", "2:34"], [r["sub"] for r in rows])
        self.assertEqual("2 songs", s["head"])
        self.assertFalse(any(r["on"] for r in rows))
        if s["canAac"]:
            # A browser without AAC (Chromium built without it) can't play it: Safari, the app's, can
            self.assertTrue(s["started"])
            playing = json.loads(s["playingRows"])
            self.assertTrue(playing[0]["on"] and playing[0]["bar"])
            self.assertGreater(s["position"], 0)
            self.assertTrue(s["paused"])

    def rows(self, low):
        """The low cards by row, top down, each row checked to reach from edge to edge with its cards equally wide"""
        rows = [[t for t in low if t["top"] == top] for top in sorted({t["top"] for t in low})]
        left, right = min(t["left"] for t in low), max(t["right"] for t in low)
        for row in rows:
            ids = [t["id"] for t in row]
            self.assertAlmostEqual(left, min(t["left"] for t in row), delta=2, msg=ids)
            self.assertAlmostEqual(right, max(t["right"] for t in row), delta=2, msg=ids)
            self.assertLessEqual(max(t["width"] for t in row) - min(t["width"] for t in row), 2, ids)
        return rows

    def test_ipad_landscape(self):
        s = self.drive(1180, 820)
        home = json.loads(s["home"])
        low = home["low"]
        self.assertIn("studio", [t["id"] for t in low])
        self.assertEqual("2 songs", home["state"])
        self.assertGreater(len(low), 6)                             # past six they go three in a row (homelayout.js lowSpans)
        # As few rows as threes make, as even as they go and the shorter ones first, where Now playing is
        counts = [len(row) for row in self.rows(low)]
        self.assertEqual(-(-len(low) // 3), len(counts))
        self.assertEqual(sorted(counts), counts)
        self.assertLessEqual(counts[-1] - counts[0], 1)
        self.assertFalse(home["scrolls"])                           # all of it on one screen
        self.assertLessEqual(max(t["bottom"] for t in low), home["height"])
        self.check_view(s)

    def test_phone(self):
        s = self.drive(390, 844)
        low = json.loads(s["home"])["low"]
        self.assertIn("studio", [t["id"] for t in low])
        # Now playing across, the others in twos, a lone last one across
        first, *others = self.rows(low)
        self.assertEqual(["deck"], [t["id"] for t in first])
        n = len(low) - 1
        self.assertEqual([2] * (n // 2) + [1] * (n % 2), [len(row) for row in others])
        self.check_view(s)


if __name__ == "__main__":
    unittest.main()
