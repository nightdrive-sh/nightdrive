"""The home's scroll holds while the page updates (#5751): on an iPhone it jumped back to the top by itself. A card that
came or went (Forge's, with a print or a printer that stops answering) had the whole home written anew, and the
scroller, empty for a moment, lost its place. Here the home is scrolled down in small steps while Forge's card comes and
goes: it never moves up, and the other tiles stay the elements they were (a press or the focus on one with them), each
in the order and with the grid's classes the whole home written at once has. The demo's server in WebKit, the iPhone's
engine and the one that loses the place (WebKitGTK, on GTK's Broadway backend: no screen, no window), and in a headless
Chromium, which kept the place before too: there only the tiles being the same elements fails on the old code.

    .github/ci/check.py --test config/companion/lib/webhomescroll_test.py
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
BROADWAY = shutil.which("gtk4-broadwayd")
# asked in a process of its own: GTK in this one would look for a display
WEBKITGTK = bool(BROADWAY) and subprocess.run(
    [sys.executable, "-c", "import gi; gi.require_version('Gtk', '4.0'); gi.require_version('WebKit', '6.0')"],
    capture_output=True).returncode == 0
FLIP = 0.4          # seconds between Forge's card coming and going

# The page is whole: Tasks' rows and Today's in, so what grows after isn't the first load
READY = "!!document.querySelector('section.home .tk-row') && !!document.querySelector('section.home .td-row')"
# What runs in the page, an async function's body: the scroll down, and what was seen meanwhile
SCROLL = r"""
  const box = document.querySelector("section.home"), forge = () => !!box.querySelector("[data-tile=forge]");
  box.style.overflowAnchor = "none";
  const was = [...box.children].filter(e => e.dataset.tile !== "forge");
  const seen = [], grids = {};
  let flips = 0, last = forge();
  // down 4 px a step; the place read before the next step is what the last one left, or where a redraw put it
  for (let t = 0; t < 130; t++) {
    const before = box.scrollTop;
    box.scrollTop = before + 4;
    const to = box.scrollTop, edge = box.getBoundingClientRect().top;
    const tile = was.find(e => e.getBoundingClientRect().bottom > edge), place = tile.getBoundingClientRect().top;
    await new Promise(r => setTimeout(r, 40));
    if (forge() !== last) { last = !last; flips++; }
    // where it was left, and where it is by the tile in view: a card gone above it takes the scroll along (#5890)
    seen.push([Math.round(to), Math.round(to - tile.getBoundingClientRect().top + place)]);
    grids[last] = [...box.children].map(e => [e.dataset.tile, e.classList.contains("odd"), e.classList.contains("lone"),
                                             e.style.getPropertyValue("--wide").trim()]);
  }
  return { seen, flips, grids, max: box.scrollHeight - box.clientHeight,
           same: was.every(e => e.isConnected && e.parentElement === box) };
"""

# WebKit's side: the page at a phone's size in a GTK window on Broadway. argv: the page's port, READY, SCROLL
WEBKIT = r"""
import sys
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import GLib, Gtk, WebKit
port, ready, scroll = sys.argv[1:]
loop, code = GLib.MainLoop(), [1]
view = WebKit.WebView()
win = Gtk.Window(default_width=390, default_height=600, decorated=False, child=view)
win.present()
view.load_uri(f"http://127.0.0.1:{port}/")
def done(v, r):
    try:
        print(v.call_async_javascript_function_finish(r).to_string(), flush=True)
        code[0] = 0
    except GLib.Error as e:
        print(e.message, file=sys.stderr)
    loop.quit()
wait = "for (let i = 0; i < 100 && !(" + ready + "); i++) await new Promise(r => setTimeout(r, 100));"
js = wait + "await new Promise(r => setTimeout(r, 500)); return JSON.stringify(await (async () => {" + scroll + "})());"
view.connect("load-changed", lambda v, e: e == WebKit.LoadEvent.FINISHED and
             v.call_async_javascript_function(js, -1, None, None, None, None, done))
GLib.timeout_add_seconds(45, loop.quit)
loop.run()
sys.exit(code[0])
"""

# Chromium's, through DevTools; prints one JSON object of what it saw. argv: the page's port, DevTools' port, SCROLL, READY
DRIVE = r"""
const [, , PORT, CDP] = process.argv;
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
  const r = (await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result;
  if (r?.exceptionDetails) { console.error(r.exceptionDetails.exception?.description || e); process.exit(3); }
  return r?.result?.value;
};
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return true; await sleep(100); } return false; };
await cmd("Emulation.setDeviceMetricsOverride", { width: 390, height: 600, deviceScaleFactor: 1, mobile: true });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
if (!await until(process.argv[5])) {
  console.error("the home's rows didn't come"); process.exit(4);
}
await sleep(500);
const out = await ev(`(async () => {${process.argv[4]}})()`);
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class HomeScrollTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = server.Handler.state = server.State(True)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.httpd.daemon_threads = True
        server.Handler.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        threading.Thread(target=cls.state.loop, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def drive(self, server_cmd, page_cmd, env=None):
        """What the page saw, from page_cmd, with server_cmd (the browser, or Broadway's display) running under it and
        Forge's card coming and going meanwhile"""
        over = threading.Event()

        def flip():
            while not over.wait(FLIP):
                self.state.forge.on = not self.state.forge.on
                self.state.wake.set()

        under = subprocess.Popen(server_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        flipper = threading.Thread(target=flip, daemon=True)
        flipper.start()
        try:
            time.sleep(0.5)
            p = subprocess.run(page_cmd, capture_output=True, text=True, timeout=60, env=env)
        finally:
            over.set()
            flipper.join(5)
            under.terminate()
            under.wait(10)
            time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    @unittest.skipUnless(WEBKITGTK, "needs WebKitGTK 6.0 and gtk4-broadwayd")
    def test_webkit(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            os.chmod(tmp, 0o700)
            # a home and a runtime directory of its own: nothing of the user's session, its bus and screen included
            env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS")
                   and not k.startswith("XDG_")}
            env.update(HOME=tmp, XDG_RUNTIME_DIR=tmp, GDK_BACKEND="broadway", BROADWAY_DISPLAY=":5",
                       GSETTINGS_BACKEND="memory", GTK_A11Y="none")
            self.check(self.drive([BROADWAY, "--address", "127.0.0.1", "--port", str(free_port()), ":5"],
                                  [sys.executable, "-c", WEBKIT, str(server.Handler.port), READY, SCROLL], env))

    @unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
    def test_chromium(self):
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            script = os.path.join(tmp, "drive.mjs")
            with open(script, "w") as f:
                f.write(DRIVE)
            self.check(self.drive([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp}",
                                   f"--remote-debugging-port={cdp}", "about:blank"],
                                  [NODE, script, str(server.Handler.port), str(cdp), SCROLL, READY]))

    def check(self, s):
        self.assertGreater(s["max"], 300)               # a home longer than the screen
        self.assertGreaterEqual(s["flips"], 4)          # and Forge's card did come and go meanwhile
        # the last row may go with the card, which ends the scroll a row higher: only that much, and only at the end
        jumps = [(to, at) for to, at in s["seen"] if at < to and to < s["max"] - 100]
        self.assertEqual(jumps, [])
        self.assertGreater(s["seen"][-1][1], 300)
        self.assertTrue(s["same"])                      # the other tiles were never written anew
        # the order and the grid: Forge first of the low cards after Now playing, a lone last card across
        with_, without = s["grids"]["true"], s["grids"]["false"]
        self.assertEqual([t[0] for t in with_ if t[0] != "forge"], [t[0] for t in without])
        self.assertEqual([t[0] for t in with_][:4], ["tasks", "today", "deck", "forge"])
        for grid in (with_, without):
            low = [t for t in grid if t[0] not in ("tasks", "today")]
            rest = [t for t in low if t[0] != "deck"]
            self.assertEqual([t[0] for t in grid if t[1]], [rest[-1][0]] if len(rest) % 2 else [])
            self.assertEqual([t[0] for t in grid if t[2]], [])
            self.assertEqual(sum(int(t[3]) for t in low) % 6, 0 if len(low) != 1 else 3, low)


if __name__ == "__main__":
    unittest.main()
