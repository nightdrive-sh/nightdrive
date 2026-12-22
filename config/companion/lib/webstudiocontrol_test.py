"""Studio's control surface on the page (#5727, web/studiocontrol.js): Control in the Studio view's sidebar opens the song
open in Studio. A finger on a slider turns the synth's knob there and back, two fingers turn two at once, and all of it
is one step of Undo; a touch alone changes nothing and a double tap puts a value back; a preset, another track, Play and
Vary are tapped with a finger on a slider; an FM synth's, an instrument's and a kit's own pages; the song replaced in the
middle of a drag lets go of it; Record counts in and takes, in and out as the
song plays, beside the metronome; Studio closed offers Open Studio; ← goes back to the songs. All of it fits an iPad either
way up without a scroll. The demo's made-up song (studiolive_demo.py) in a headless Chromium, driven through DevTools
with real touches; STUDIO_SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webstudiocontrol_test.py
"""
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
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
import studiolive  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height, shots folder or "", what
DRIVE = r"""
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
const name = async (cls, text) => { await ev(`document.querySelector('.t-pick')?.classList.remove('t-pick'), [...document.querySelectorAll('${cls}')].find(b => b.textContent === ${JSON.stringify(text)}).classList.add('t-pick')`); return ".t-pick"; };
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

if (WHAT === "closed") {
  await until(`!!document.querySelector('.sc.bare .sc-note button')`);
  out.note = await ev(`document.querySelector('.sc-note').textContent`);
  await sleep(400);
  await shot("closed");
  await ev(`document.querySelector('.sc-note button').click()`);
  out.opened = await until(`document.querySelectorAll('.sc-track').length === 4`);
  // (No Play here: the demo's beats would tell the page that Studio is open)
  // Studio closed with a value waiting behind a slow POST, then opened with another song of the same era
  await ev(`fetch("/test/slow").then(r => r.text())`);
  await ev(`import("/studiolive.js").then(m => { m.hold(); m.set("synth", 2, { cutRest: 0.8 }); m.set("synth", 2, { cutRest: 0.9 }); m.button("click");
    setTimeout(() => { m.set("synth", 2, { cutRest: 0.95 }); m.button("click"); }, 50); })`);
  await sleep(150);
  await ev(`fetch("/test/shut").then(r => r.text())`);
  await until(`!!document.querySelector('.sc.bare')`);
  await sleep(600);
  out.before = await song();
  await ev(`fetch("/test/reopen").then(r => r.text())`);
  await until(`document.querySelectorAll('.sc-track').length === 4`);
  await tap(0, await name(".sc-track", "Keys"));
  await sleep(900);
  out.reopened = await song();
  // Nothing comes of Open Studio: it can be pressed again, and says so
  await ev(`fetch("/test/shut").then(r => r.text())`);
  await until(`!!document.querySelector('.sc-note button')`);
  await ev(`(() => { const now = Date.now; document.querySelector('.sc-note button').click(); Date.now = () => now() + 21000; })()`);
  out.gaveUp = await until(`!document.querySelector('.sc-note button').disabled && /didn't open/.test(document.querySelector('.toast')?.textContent)`);
} else {
  await until(`document.querySelectorAll('.sc-ctl').length === 6`);
  await sleep(400);
  out.fits = { synth: await fits() };
  await shot("loudness");
  await tap(0, await name(".sc-row", "Brightness"));
  await until(`document.querySelectorAll('.sc-ctl').length === 8`);
  await sleep(100);
  out.fits.bright = await fits();
  out.lines = await ev(`new Set([...document.querySelectorAll('.sc-ctl')].map(c => c.offsetTop)).size`);
  out.groove = await ev(`document.querySelector('.sc-groove').clientHeight`);
  await shot("brightness");
}
out.head = await ev(`(() => { const h = document.querySelector('.sc-head').getBoundingClientRect(), u = document.querySelector('[data-b="undo"]').getBoundingClientRect();
  return u.right <= h.right + 1 && [...document.querySelectorAll('.sc-hb')].every(b => b.offsetWidth >= 44); })()`);
if (WHAT === "take") {
  // A take with nothing else touched: Rec from a stop counts in 4 3 2 1 and records, a finger resting on a slider
  const has = (sel, c) => `document.querySelector('${sel}').classList.contains('${c}')`, where = `document.querySelector('.sc-where').textContent`;
  await tap(0, '[data-b="click"]');
  await until(has(".sc-click", "on"));
  await ev(`(() => { const w = document.querySelector('.sc-where'), c = document.querySelector('.sc-click'); window.saw = []; window.lit = 0;
    new MutationObserver(() => { if (w.classList.contains('count')) saw.push(w.textContent); }).observe(w, { childList: true, attributes: true, attributeFilter: ["class"] });
    new MutationObserver(l => { if (c.classList.contains('beat') && !/beat/.test(l[0].oldValue)) lit++; }).observe(c, { attributes: true, attributeOldValue: true, attributeFilter: ["class"] }); })()`);
  await press(1, knob("Edge"));
  await beside(".sc-rec");
  await until(has(".sc-rec", "wait"));
  await lift(1);
  await shot("counting");
  await until(has(".sc-rec", "on"));
  out.count = await ev(`[...new Set(saw)].join("")`);
  out.flashes = await ev("lit");
  await until(`${where} === "1.2"`);
  await shot("recording");
  // Out as it plays, and in again at once; Stop ends both
  await tap(0, ".sc-rec");
  await until("!" + has(".sc-rec", "on"));
  out.goesOn = await ev(has(".sc-play", "on"));
  await tap(0, ".sc-rec");
  await until(has(".sc-rec", "on"));
  out.atOnce = await ev(`!document.querySelector('.sc-where').classList.contains('count')`);
  await tap(0, ".sc-play");
  await until(`!${has(".sc-play", "on")} && !${has(".sc-rec", "on")}`);
  // A second press ends the count, recording nothing
  await tap(0, ".sc-rec");
  await until(has(".sc-rec", "wait"));
  await tap(0, ".sc-rec");
  await until(`!${has(".sc-rec", "wait")} && !${has(".sc-play", "on")}`);
  await tap(0, '[data-b="click"]');
  await until("!" + has(".sc-click", "on"));
  // No keyboard: said, and nothing starts
  await ev(`fetch("/test/nokeys").then(r => r.text())`);
  await until(has(".sc-rec", "off"));
  await tap(0, ".sc-rec");
  out.noKeys = await until(`/no MIDI keyboard/.test(document.querySelector('.toast')?.textContent)`);
  await sleep(300);
  out.still = await ev(`!${has(".sc-play", "on")} && !${has(".sc-rec", "wait")}`);
}
if (WHAT === "play") {
  // A touch alone
  await tap(0, knob("Rest"));
  await sleep(500);
  out.touched = await song();
  // Two fingers at once, the first lifted first: one step
  out.was = await words("Rest");
  await press(0, knob("Rest"));
  await press(1, knob("Edge"));
  await move(0, 0, -60);
  await move(1, 0, 50);
  await sleep(120);
  out.dragWords = await words("Rest");
  await shot("drag");
  await lift(0);
  await move(1, 0, 10);
  await lift(1);
  await sleep(300);
  out.dragged = await song();
  // The next drag right after is a step of its own
  await press(0, knob("Peak")); await move(0, 0, -30, 4); await lift(0);
  await press(0, knob("Follow")); await move(0, 0, -30, 4); await lift(0);
  await sleep(300);
  out.again = await song();
  await tap(0, '[data-b="undo"]'); await tap(0, '[data-b="undo"]');
  await sleep(500);
  out.undone2 = await song();
  // A double tap: at the preset's place again, which the song doesn't keep
  await tap(0, knob("Rest")); await tap(0, knob("Rest"));
  await sleep(300);
  out.reset = await song();
  out.resetWords = await words("Rest");
  // A finger resting longer than Studio trusts silence: still one step
  const before = (await song()).undo;
  await press(0, knob("Fall")); await move(0, 0, -20, 4);
  await sleep(1300);
  out.heldAgain = (await song()).heard;
  await move(0, 0, -20, 4); await lift(0);
  await sleep(200);
  out.rested = (await song()).undo - before;
  // The curve's point
  const p = await ev(`(async () => { const { libs: l } = await import("/studiolibs.js"), live = (await import("/studiolive.js")).live;
    const r = document.querySelector('.sc-scope').getBoundingClientRect(), a = l.Handles.at("bright", "rest", l.Rows.mapped(live.parts.sound.synth), 4, 2);
    return { x: r.x + 14 + a.t / 4 * (r.width - 28), y: r.y + 14 + (r.height - 28) - l.Scope.TOP - a.v * (r.height - 28 - l.Scope.TOP * 2) }; })()`);
  await press(0, p); await move(0, 0, -20); await lift(0);
  await sleep(200);
  out.curve = await song();
  // A preset and Play with a finger on a slider: no click comes then, only pointers
  await tap(0, ".sc-preset");
  await until(`!!document.querySelector('.sc-over')`);
  await sleep(100);
  await shot("presets");
  await press(1, knob("Edge"));
  await beside(await name(".sc-over .sc-btn", "Acid"));
  await beside(".sc-play");
  await until(`document.querySelector('.sc-play').classList.contains('on')`);
  await lift(1);
  await sleep(200);
  out.preset = await song();
  out.presetName = await ev(`document.querySelector('.sc-preset').textContent.trim().slice(0, 4)`);
  await until(`document.querySelector('.sc-where').textContent === "1.3"`);
  await tap(0, ".sc-play");
  await until(`!document.querySelector('.sc-play').classList.contains('on')`);
  await tap(0, ".sc-preset");
  // Another track, another kind of sound
  await track("Bells");
  out.fits.fm = await fits();
  out.fm = await ev(`[...document.querySelectorAll('.sc-ctl')].map(c => c.dataset.name).join()`);
  await shot("fm");
  await press(0, knob("Tone")); await move(0, 0, -40); await lift(0);
  await tap(0, await name(".sc-names .sc-btn", "Brass"));
  await sleep(200);
  out.fmPreset = await ev(`document.querySelector('.sc-names .on')?.textContent`);
  await track("Keys");
  out.fits.keys = await fits();
  await shot("instrument");
  await tap(0, await name(".sc-tabs .sc-btn", "Organ"));
  await until(`document.querySelector('.sc-names').textContent.includes("Church Organ")`);
  await tap(0, await name(".sc-names .sc-btn", "Church Organ"));
  await press(0, knob("Attack")); await move(0, 0, -60); await lift(0);
  await sleep(200);
  out.keys = (await song()).tracks[2];
  await track("Drums");
  await shot("kit");
  await tap(0, await name(".sc-names .sc-btn", "Lo-fi"));
  await sleep(200);
  out.kit = (await song()).tracks[0].kit;
  // Another song in the middle of a drag: the finger turns nothing in it
  await track("Bass");
  await press(0, knob("Edge")); await move(0, 0, 30, 4); await sleep(150);
  await ev(`fetch("/test/replace").then(r => r.text())`);
  await until(`!document.querySelector('.sc-ctl.held')`);
  out.atReplace = await song();
  await move(0, 0, 60); await lift(0);
  await sleep(300);
  out.replaced = await song();
  await ev(`document.querySelector('.sc [data-back]').click()`);
  await until(`!document.querySelector('.sc')`);
  // Forward opens it again, and ← is one step back from there too
  await ev(`history.forward()`);
  await until(`!!document.querySelector('.sc')`);
  await ev(`document.querySelector('.sc [data-back]').click()`);
  out.back = await until(`!document.querySelector('.sc') && document.querySelector('.studio .af-app').offsetHeight > 0`);
  await ev(`document.querySelector('.studio [data-control]').click()`);
  await until(`document.querySelectorAll('.sc-ctl').length > 0`);
  await ev(`document.querySelector('.studio').dispatchEvent(new CustomEvent("leave"))`);
  out.left = await until(`!document.querySelector('.studio')`);
}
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
                demo.transport["canRecord"] = False
            demo._tell()
            return self._send(200, {})
        if self.path == "/test/slow":
            demo.slow = 0.4
            return self._send(200, {})
        if self.path == "/test/shut":
            demo.waiting.shut()
            return self._send(200, {})
        if self.path == "/test/reopen":
            demo.waiting.told(demo.era, demo.parts())
            return self._send(200, {})
        super().do_GET()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def drive(width, height, what, closed=False):
    """One page on a server and song of its own, so several go at once"""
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
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(DRIVE)
                p = subprocess.run([NODE, script, str(httpd.server_port), str(cdp), str(width), str(height),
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


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class Control(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        runs = {"play": (1180, 820, "play"), "upright": (820, 1180, "look"), "phone": (390, 844, "look"),
                "take": (1180, 820, "take"),
                "closed": (1180, 820, "closed", True)}
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            jobs = {k: pool.submit(drive, *a) for k, a in runs.items()}
            cls.saw = {k: j.result() for k, j in jobs.items()}

    def test_no_errors(self):
        for name, saw in self.saw.items():
            self.assertEqual(saw["errors"], [], name)

    def test_it_fits(self):
        self.assertEqual(self.saw["play"]["fits"], {"synth": True, "bright": True, "fm": True, "keys": True})
        self.assertEqual(self.saw["upright"]["fits"], {"synth": True, "bright": True})
        self.assertEqual((self.saw["play"]["lines"], self.saw["play"]["groove"]), (1, 210))
        self.assertEqual((self.saw["upright"]["lines"], self.saw["upright"]["groove"]), (1, 210))
        self.assertEqual(self.saw["phone"]["lines"], 2)

    def test_the_head_fits(self):
        for name in ("play", "upright", "phone"):
            self.assertTrue(self.saw[name]["head"], name)

    def test_a_take(self):
        s = self.saw["take"]
        self.assertEqual(s["count"], "4321")
        self.assertIn(s["flashes"], (4, 5))         # one a beat; the take's first may be in already
        self.assertTrue(s["goesOn"] and s["atOnce"] and s["noKeys"] and s["still"], s)

    def test_fingers(self):
        s = self.saw["play"]
        bass = lambda k: s[k]["tracks"][1]["synth"]  # noqa: E731
        self.assertEqual(s["touched"]["undo"], 0)
        self.assertNotIn("cutRest", bass("touched"))
        self.assertGreater(bass("dragged")["cutRest"], 0.5)
        self.assertLess(bass("dragged")["cutEdge"], 0.2)
        self.assertEqual(s["dragged"]["undo"], 1)
        self.assertNotEqual(s["was"], s["dragWords"])
        self.assertEqual(s["again"]["undo"], 3)
        self.assertEqual((s["undone2"]["undo"], bass("undone2")), (1, bass("dragged")))
        self.assertNotIn("cutRest", bass("reset"))
        self.assertEqual(s["resetWords"], s["was"])
        self.assertEqual(s["rested"], 1)
        self.assertGreater(bass("curve")["cutRest"], 0.3)

    def test_taps_beside_a_finger(self):
        s = self.saw["play"]
        self.assertEqual((s["preset"]["tracks"][1]["synth"]["resonance"], s["presetName"]), (0.85, "Acid"))
        self.assertNotIn("cutRest", s["preset"]["tracks"][1]["synth"])

    def test_the_other_sounds(self):
        s = self.saw["play"]
        self.assertEqual(s["fm"], "Tone,Shape,Bell,Length,Bite,Width,Motion,Glide")
        self.assertEqual(s["fmPreset"], "Brass")
        self.assertEqual(s["keys"]["program"], 19)
        self.assertGreater(s["keys"]["sound"]["attack"], 0.2)
        self.assertEqual(s["kit"], "lofi")

    def test_another_song_under_a_finger(self):
        s = self.saw["play"]
        self.assertIn("cutEdge", s["atReplace"]["tracks"][1]["synth"])
        self.assertEqual(s["atReplace"]["tracks"], s["replaced"]["tracks"])
        self.assertTrue(s["back"] and s["left"])

    def test_studio_closed(self):
        s = self.saw["closed"]
        self.assertIn("Studio isn't open", s["note"])
        self.assertTrue(s["opened"] and s["gaveUp"])
        # What waited when Studio closed never reaches the song it opens next
        cut = [s[k]["tracks"][1]["synth"]["cutRest"] for k in ("before", "reopened")]
        self.assertEqual((cut[0], s["reopened"]["heard"] - s["before"]["heard"]), (cut[1], 1))
        self.assertLess(cut[0], 0.95)


if __name__ == "__main__":
    unittest.main()
