"""Reader on the page (#5420): the home's Reader card says New's unread count and its lead headline; the view opens on
New as a front page of cards (the most important story with a picture the big one), a tap opens a story over it in
Reader's text, marks it read on the computer (and the card dims back on the front page); Read later from the story's
bar reaches the computer; as a list on an iPad the story picked opens beside the rows, on a phone over them with ←; a
story in Read later whose page doesn't open stays there.
The demo's server answers from made-up Reader data (readerview_test.fixture) through Reader's own commands, in a
headless Chromium driven through DevTools; READER_SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webreader_test.py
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
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import readerview  # noqa: E402
import readerview_test  # noqa: E402
import server  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")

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
// Where things stand, not how they get there: views open in place, without their slide (viewslide.js, #5480)
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
// The side panel closed: the view has the screen, as on an iPad with it hidden (sidepanel.js)
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `localStorage.setItem("companion.side.here", "hidden");
  localStorage.setItem("companion.side.away", "hidden");` });
await cmd("Page.enable");
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
out.card = await until(`/new/.test(document.querySelector('[data-tile="reader"] .tile-state')?.textContent || "")`);
out.state = await ev(`document.querySelector('[data-tile="reader"] .tile-state')?.textContent`);
await shot("home");
await ev(`document.querySelector('[data-tile="reader"]').click()`);
out.cards = await until(`document.querySelectorAll('.reader .rd-card').length >= 4`);
await sleep(400);
out.front = await ev(`JSON.stringify([...document.querySelectorAll('.reader .rd-card')].map(c => { const r = c.getBoundingClientRect();
  return { title: c.querySelector('.rd-title').textContent, lead: c.classList.contains('lead'), read: c.classList.contains('read'),
           w: Math.round(r.width), h: Math.round(r.height), pic: !!c.querySelector('img') }; }))`);
out.head = await ev(`document.querySelector('.reader .af-name').textContent + ' | ' + document.querySelector('.reader .af-count').textContent`);
out.side = await ev(`JSON.stringify([...document.querySelectorAll('.reader .af-row')].map(r => (r.querySelector('span').textContent + ' ' + r.querySelector('b').textContent).trim()))`);
await shot("front");
// The lead opens over the cards
await ev(`document.querySelector('.reader .rd-card.lead').click()`);
out.text = await until(`!!document.querySelector('.reader .ra-text b')`);
await sleep(500);
out.article = await ev(`JSON.stringify({ title: document.querySelector('.reader .ra-page h1').textContent,
  heading: document.querySelector('.reader .ra-text h3')?.textContent, link: document.querySelector('.reader .ra-text a')?.getAttribute('target'),
  pics: document.querySelectorAll('.reader .ra-pic img').length, listShown: !!document.querySelector('.reader .rd-list')?.offsetParent,
  font: getComputedStyle(document.querySelector('.reader .ra-page')).fontFamily,
  size: getComputedStyle(document.querySelector('.reader .ra-text p')).fontSize })`);
await shot("article");
await ev(`document.querySelector('.reader .ra-act[data-mark="later"]').click()`);
out.laterOn = await until(`document.querySelector('.reader .ra-act[data-mark="later"]')?.classList.contains('on')`);
await sleep(800);
await ev(`history.back()`);
out.back = await until(`!document.querySelector('.reader.reading') && !!document.querySelector('.reader .rd-card.lead.read')`);
out.newCount = await ev(`document.querySelector('.reader .af-row[data-source="new"] b').textContent`);
// As a list: the story picked beside it where there is room, over it where not
await ev(`document.querySelector('.reader .rd-mode').click()`);
await until(`document.querySelectorAll('.reader .rd-row').length >= 4`);
await ev(`document.querySelectorAll('.reader .rd-row')[1].click()`);
out.listText = await until(`!!document.querySelector('.reader .ra-text b')`);
await sleep(400);
out.split = await ev(`JSON.stringify({ list: !!document.querySelector('.reader .rd-list').offsetParent,
  pane: !!document.querySelector('.reader .rd-pane').offsetParent, back: !!document.querySelector('.reader .ra-back'),
  picked: !!document.querySelector('.reader .rd-row.on') })`);
await shot("list");
// A story in Read later whose page doesn't open: its summary and the reason, and it stays in Read later (no read to its end)
await ev(`document.querySelector('.reader .af-row[data-source="later"]').click()`);
await until(`[...document.querySelectorAll('.reader .rd-row')].some(r => /ferry/.test(r.textContent))`);
await ev(`[...document.querySelectorAll('.reader .rd-row')].find(r => /ferry/.test(r.textContent)).click()`);
out.failed = await until(`!!document.querySelector('.reader .ra-note')`, 20000);
await sleep(2500);
await ev(`localStorage.removeItem('reader-mode')`);
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class ReaderPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.fx = readerview_test.fixture(cls.tmp.name)
        fake = Path(cls.tmp.name) / "reader"
        fake.write_text('#!/bin/sh\nexec python3 "%s" "$@"\n' % readerview.HELPER)
        fake.chmod(0o755)
        post = readerview.post
        # The demo's server with this data for its stories, and its marks written
        cls.patches = [mock.patch.dict(os.environ, cls.fx["env"]),
                       mock.patch.object(readerview, "COMMAND", fake),
                       mock.patch.object(readerview, "demo_view", lambda now: readerview.view()),
                       mock.patch.object(readerview, "demo_article", readerview.article),
                       mock.patch.object(readerview, "post", lambda what, body, demo=False: post(what, body, False))]
        for p in cls.patches:
            p.start()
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
        for p in reversed(cls.patches):
            p.stop()
        cls.tmp.cleanup()

    def setUp(self):
        # Each run from the same data: the marks of the one before undone
        state = Path(self.fx["env"]["XDG_DATA_HOME"]) / "reader/state.json"
        data = json.loads(state.read_text())
        data.update(saved={}, later={self.fx["ids"]["ferry"]: int(time.time()) - 60}, opens={},
                    read={self.fx["ids"]["old"]: int(time.time())})
        state.write_text(json.dumps(data))
        # Its text not kept: read from its page, which doesn't open (.example doesn't resolve)
        content = Path(self.fx["env"]["XDG_DATA_HOME"]) / "reader/content" / (self.fx["ids"]["ferry"] + ".json")
        content.unlink(missing_ok=True)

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
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), str(width), str(height),
                                    os.environ.get("READER_SHOTS", "")], capture_output=True, text=True, timeout=90)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def state(self):
        return json.loads((Path(self.fx["env"]["XDG_DATA_HOME"]) / "reader/state.json").read_text())

    def check(self, s, wide):
        ids = self.fx["ids"]
        self.assertTrue(s["card"])
        self.assertTrue(s["state"].startswith("4 new"), s["state"])
        self.assertIn("City lights switch to amber at night", s["state"])
        self.assertTrue(s["cards"])
        front = json.loads(s["front"])
        # New: the four unread of the last days, the most important first; the read one isn't New's
        self.assertEqual(4, len(front))
        self.assertNotIn("Libraries stay open late", [c["title"] for c in front])
        lead = [c for c in front if c["lead"]]
        self.assertEqual(1, len(lead))
        self.assertTrue(lead[0]["pic"])
        if wide:
            self.assertGreater(lead[0]["w"], max(c["w"] for c in front if not c["lead"]))
        self.assertTrue(s["head"].startswith("New | "), s["head"])
        self.assertIn("4 unread", s["head"])
        # the feeds in the window's order: those with new stories, the newest story's first
        self.assertEqual(["New 4", "Read later 1", "Saved", "Night Desk 2", "Field Notes 2"], json.loads(s["side"]))
        self.assertTrue(s["text"])
        art = json.loads(s["article"])
        self.assertEqual(lead[0]["title"], art["title"])
        self.assertEqual("A heading", art["heading"])
        self.assertEqual("_blank", art["link"])
        self.assertEqual(2, art["pics"])                            # its picture and the one in its text
        self.assertFalse(art["listShown"])                          # over the cards
        self.assertIn("Newsreader", art["font"])
        self.assertEqual("20px" if wide else "20.5px", art["size"])  # the body a step bigger on a phone (#5657)
        self.assertTrue(s["laterOn"])
        self.assertTrue(s["back"])                                  # dimmed in its place
        self.assertEqual("3", s["newCount"])
        st = self.state()
        self.assertIn(ids["lead"], st["read"])
        self.assertIn(ids["lead"], st["later"])
        self.assertTrue(s["listText"])
        split = json.loads(s["split"])
        self.assertTrue(split["pane"] and split["picked"] if wide else split["pane"])
        self.assertEqual(wide, split["list"])                       # beside it, or over it with ←
        self.assertEqual(not wide, split["back"])
        self.assertTrue(s["failed"])
        self.assertIn(ids["ferry"], self.state()["later"])          # not read to its end: still in Read later

    def test_ipad_landscape(self):
        self.check(self.drive(1180, 820), True)

    def test_phone(self):
        self.check(self.drive(390, 844), False)


if __name__ == "__main__":
    unittest.main()
