"""Studio's control surface in a headless Chromium for its tests (webstudio*_test.py): the
demo's made-up song (studiolive_demo.py) on a server of its own, driven through DevTools with real touches.
STUDIO_SHOTS=DIR keeps the pictures."""
import concurrent.futures
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
import studiolive  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")

# Opens Control and has the fingers to touch it with; END prints one JSON object of what the script between saw. argv: the page's port, DevTools' port, width, height, shots folder or "", what
START = r"""
import { writeFileSync } from "node:fs";
const [, , PORT, CDP, W, H, SHOTS, WHAT] = process.argv;
let list = [];
for (let i = 0; i < 100 && !list.some(t => t.type === "page"); i++) {
  try { const j = await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json(); if (Array.isArray(j)) list = j; } catch { }
  await new Promise(r => setTimeout(r, 100));
}
if (!list.some(t => t.type === "page")) { console.error("no page from DevTools"); process.exit(2); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map(), out = { errors: [] };
ws.onmessage = m => {
  const d = JSON.parse(m.data);
  if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); }
  if (d.method === "Runtime.exceptionThrown") out.errors.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
};
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async e => {
  const r = (await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result;
  if (r?.exceptionDetails) out.errors.push(`${e.slice(0, 120)}: ${r.exceptionDetails.exception?.description}`);
  return r?.result?.value;
};
const until = async (e, ms = 6000) => { for (let t = 0; t < ms; t += 50) { if (await ev(e)) return true; await sleep(50); } out.errors.push("never: " + e); return false; };
const shot = async name => {
  if (!SHOTS) return;
  const r = await cmd("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${SHOTS}/${name}-${W}x${H}.png`, Buffer.from(r.result.data, "base64"));
};
// The song as the server has it, not as the page shows it
const song = async () => JSON.parse(await ev(`fetch("/test/song").then(r => r.text())`));
const knob = n => `.sc-ctl[data-name="${n}"]`;
const words = n => ev(`document.querySelector('${knob(n)} .sc-cv').textContent`);
const middle = async sel => ev(`(() => { const r = document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; })()`);
// Fingers by number: each touch event names all that are down
const down = new Map();
const touch = async (type, points) => {
  const r = await cmd("Input.dispatchTouchEvent", { type, touchPoints: points });
  if (r.error) out.errors.push("touch: " + r.error.message);
};
const all = () => [...down].map(([f, p]) => ({ id: f + 1, ...p }));
const press = async (f, sel) => {
  // Not before it is there to be touched: the view slides in, slower on a busy machine
  if (typeof sel === "string") await until(`(() => { const e = document.querySelector(${JSON.stringify(sel)}), r = e?.getBoundingClientRect();
    return !!r && e.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); })()`);
  down.set(f, typeof sel === "string" ? await middle(sel) : sel);
  await touch("touchStart", all());
};
const move = async (f, dx, dy, steps = 8) => {
  const from = down.get(f);
  for (let i = 1; i <= steps; i++) { down.set(f, { x: from.x + dx * i / steps, y: from.y + dy * i / steps }); await touch("touchMove", all()); await sleep(12); }
};
// DevTools takes no points with a touchEnd: a finger lifted beside others is one missing from the next touchMove, which
// goes out only when another has moved (a pixel sideways, which turns nothing)
const lift = async f => {
  down.delete(f);
  for (const p of down.values()) p.x++;
  await touch(down.size ? "touchMove" : "touchEnd", all());
};
const tap = async (f, sel) => { await press(f, sel); await lift(f); };
// A tap while another finger rests: DevTools never lifts a second finger from beside a still one, so its pointers are
// made here. No click, as Safari sends none then
const beside = sel => ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)});
  for (const n of ["pointerdown", "pointerup"]) e.dispatchEvent(new PointerEvent(n, { pointerId: 99, pointerType: "touch", bubbles: true })); })()`);
const name = async (cls, text) => { await ev(`document.querySelector('.t-pick')?.classList.remove('t-pick'), [...document.querySelectorAll('${cls}')].find(b => b.textContent === ${JSON.stringify(text)}).classList.add('t-pick'), document.querySelector('.t-pick').scrollIntoView({ block: "nearest", inline: "center" })`); await sleep(60); return ".t-pick"; };
const track = async n => { await tap(0, await name(".sc-track", n)); await until(`document.querySelector('.sc-track.on').textContent === ${JSON.stringify(n)}`); await sleep(80); };
const fits = () => ev(`(() => { const p = document.querySelector('.sc-page'), r = document.querySelector('.sc').getBoundingClientRect();
  return p.scrollHeight <= p.clientHeight + 1 && p.scrollWidth <= p.clientWidth + 1 && document.documentElement.scrollWidth <= innerWidth && r.bottom <= innerHeight; })()`);

await cmd("Runtime.enable");
await cmd("Page.enable");
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
await cmd("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`/song/.test(document.querySelector('[data-tile="studio"] .tile-state')?.textContent || "")`, 10000);
await ev(`document.querySelector('[data-tile="studio"]').click()`);
await until(`!!document.querySelector('.studio [data-control]')`);
await ev(`document.querySelector('.studio [data-control]').click()`);
"""
END = """
console.log(JSON.stringify(out));
process.exit(0);
"""


class Handler(server.Handler):
    """The demo's, and two of the test's own: the made-up song as it is, and another put in its place"""
    def do_GET(self):
        demo = self.state.studiolive
        if self.path == "/test/song":
            with demo.lock:
                return self._send(200, {"tracks": demo.song["tracks"], "undo": len(demo.undo), "heard": demo.heard})
        if self.path == "/test/replace":
            with demo.lock:
                demo.era += 1
            demo._tell()
            return self._send(200, {})
        if self.path == "/test/nokeys":
            with demo.lock:
                demo.keyboard = False
            demo._tell()
            return self._send(200, {})
        if self.path == "/test/voice":
            # An audio track, picked
            with demo.lock:
                demo.song["tracks"].append({"id": 5, "name": "Voice", "kind": "audio", "volume": 0.8, "pan": 0,
                                            "mute": False, "solo": False, "effects": []})
                demo.picked = 5
            demo._tell()
            return self._send(200, {})
        if self.path == "/test/say":
            for p in list(demo.streams.values()):
                p.said("The take can't be written: No space left on device")
            return self._send(200, {})
        if self.path in ("/test/every", "/test/fewer"):
            # Ends of the presets' lists, so no knob of one starts where its name's first preset has it
            every = [{"type": t, "on": True, "params": dict(list(p.values())[-1])} for t, p in demo.presets["effects"].items()]
            with demo.lock:
                demo.song["tracks"][0]["effects"] = every[:1] if self.path == "/test/fewer" else \
                    every + [{"type": "vocoder", "on": True, "params": {"bands": 0.5}}]
            demo._tell()
            return self._send(200, {})
        if self.path == "/test/both":
            # Bells has at the same place an effect with a knob of the same name as Bass's
            with demo.lock:
                demo.song["tracks"][3]["effects"].append({"type": "reverb", "on": True, "params": {
                    "size": 0.5, "decay": 0.5, "tone": 0.5, "mix": 0.3}})
            return self._send(200, {})
        if self.path == "/test/bells":
            with demo.lock:
                demo.picked = 4
            demo._tell()
            return self._send(200, {})
        if self.path == "/test/metered":
            return self._send(200, [getattr(p, "metered", False) for p in demo.streams.values()])
        if self.path == "/test/removed":
            with demo.lock:
                demo.song["tracks"].pop()
            demo._tell()
            return self._send(200, {})
        if self.path == "/test/slow":
            demo.slow = 0.4
            return self._send(200, {})
        if self.path == "/test/shut":
            demo.waiting.shut()
            demo.waiting.metered = False
            return self._send(200, {})
        if self.path == "/test/reopen":
            demo.waiting.told(demo.era, demo.parts())
            return self._send(200, {})
        super().do_GET()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def drive(script, width, height, what, closed=False):
    """What one page saw, on a server and song of its own, so several go at once. script: JavaScript after START"""
    state = server.State(True)
    demo = state.studiolive
    demo.heard, demo.slow = 0, 0
    change = demo.change

    def counted(page, body):
        demo.heard += 1
        time.sleep(demo.slow)
        return change(page, body)
    demo.change = counted
    if closed:
        # Studio isn't open until Open Studio is pressed
        def stream():
            s = studiolive.Stream()
            s.metered = False
            s.shut()
            s.ask = lambda body: demo.change(s, body)
            demo.waiting = s
            return s

        def opened():
            if not demo.slow:
                demo.waiting.told(demo.era, demo.parts())
            return 200, {"ok": True}
        demo._stream, demo.open_studio = stream, opened
    handler = type("H", (Handler,), {"state": state})
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    httpd.daemon_threads = True
    handler.port = httpd.server_port
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    threading.Thread(target=state.loop, daemon=True).start()
    cdp = free_port()
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                path = os.path.join(tmp, "drive.mjs")
                with open(path, "w") as f:
                    f.write(START + script + END)
                p = subprocess.run([NODE, path, str(httpd.server_port), str(cdp), str(width), str(height),
                                    os.environ.get("STUDIO_SHOTS", ""), what], capture_output=True, text=True, timeout=90)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
    finally:
        httpd.shutdown()
        httpd.server_close()
    if p.returncode:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout.strip().splitlines()[-1])


def drive_all(script, runs):
    """{name: what its page saw} of {name: drive's arguments after the script}, three at a time"""
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        jobs = {k: pool.submit(drive, script, *a) for k, a in runs.items()}
        return {k: j.result() for k, j in jobs.items()}
