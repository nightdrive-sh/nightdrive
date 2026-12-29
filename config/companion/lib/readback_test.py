"""Where a conversation is read back (#6136), part by part: web/readback.js under toend.js with a real finger and its
glide (Chromium's own touch gestures, at its full frame rate), what waits for the rest, what changes over the line read,
the room that holds it as lines go under it, and keptlines.js. webreadback_test.py has the views whole.

    .github/ci/check.py --test config/companion/lib/readback_test.py
"""
import functools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webhomescroll_test import CHROMIUM, NODE, free_port  # noqa: E402

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
PARTS = ("toend.js", "answerstart.js", "keeplines.js", "keepselection.js", "readback.js", "keptlines.js")

PAGE = r"""<!doctype html><html><head><meta name="viewport" content="width=device-width"><style>
body { margin: 0; }
#wrap { height: 600px; display: flex; flex-direction: column; }
.te-box { position: relative; flex: 1; min-height: 0; display: flex; flex-direction: column; }
.log { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; padding: 4px 4px 12px; }
.log > div { flex: none; height: 80px; }
.te-go { position: absolute; bottom: 14px; visibility: hidden; } .te-go.on { visibility: visible; }
</style></head><body><div id="wrap"><div class="log"></div></div>
<script type="module">
import { toEnd } from "./toend.js";
import { joined, keptLines } from "./keptlines.js";
const log = document.querySelector(".log"), te = toEnd(log);
const sleep = ms => new Promise(r => setTimeout(r, ms)), frame = () => new Promise(r => requestAnimationFrame(r));
let list = [];
const line = (id, px = 80) => `<div id="${id}" style="height: ${px}px">${id}</div>`;
const draw = () => te.write(list.join(""));
const many = (from, n) => Array.from({ length: n }, (_, i) => line("l" + (from + i)));
let writes = 0;
const own = Object.getOwnPropertyDescriptor(Element.prototype, "scrollTop");
Object.defineProperty(log, "scrollTop", { configurable: true, get() { return own.get.call(log); }, set(v) { writes++; own.set.call(log, v); } });
const scroll = v => own.set.call(log, v);
const place = id => document.getElementById(id).getBoundingClientRect().top - log.getBoundingClientRect().top;
const gap = () => Math.round(log.scrollHeight - log.scrollTop - log.clientHeight);
const start = async (n = 60) => { list = many(0, n); te.follow(); draw(); te.follow(); await sleep(200); };
// The line at the top of the log, read back px over the end
const back = async px => { scroll(log.scrollTop - px); await frame(); await sleep(250); return [...log.children].find(e => place(e.id) >= 0).id; };
const step = { };
// A state and never a time it is likely to take, as kit/waituntil.py has it: the ceiling is for a hang
const until = async (check, what) => {
  for (const end = performance.now() + 60000; !check(); await sleep(10)) if (performance.now() > end) throw new Error("never came: " + what);
};
window.step = step;

// A finger that drags and lets go, gliding on: what comes meanwhile. The gesture itself is the driver's
step.finger = async () => { await start(); await back(2500); };
step.watch = async busy => {
  const o = { far: 0, writes: 0, moved: 0, gliding: 0, jump: 0 }, id = "l30", at = place(id) + log.scrollTop, from = log.scrollTop;
  const there = x => !!document.getElementById(x);
  writes = 0; step.changed = false;
  let n = 0, up = false, over = false, last = 0, drawn = null;
  // The browser says when the finger has gone and when its glide is over (without a glide, at once)
  const ended = () => { up = true; }, rests = () => { over ||= up; };
  // While what changes over the line waits, every scroll is the finger's; once it is drawn, the line stays
  const look = () => {
    if (drawn || !there("l0")) return;
    last = place(id);
    o.writes = writes;
    o.moved = Math.max(o.moved, Math.abs(last + log.scrollTop - at));
    o.far = Math.max(o.far, Math.abs(log.scrollTop - from));
  };
  const seen = new MutationObserver(() => {
    if (drawn || there("l0")) return;
    drawn = { up, at: place(id) };
    o.jump = Math.abs(drawn.at - last);
  });
  log.addEventListener("touchend", ended); log.addEventListener("scrollend", rests); log.addEventListener("scroll", look);
  seen.observe(log, { childList: true });
  await until(() => log.scrollTop !== from, "the finger's first scroll");
  while (!over) {
    await frame();
    look();
    if (up && !over && ++o.gliding === 3 && busy)
      for (const end = performance.now() + 400; performance.now() < end;);      // longer than readback.js waits for a scroll
    if (up && !list.includes(other)) { list[2] = other; draw(); }
    if (++n % 4 === 0) { list.push(line("n" + n)); if (n === 12) list.shift(); draw(); step.changed ||= n === 12; }
    if (n > 5000) throw new Error("never came: the glide's end");
  }
  await until(() => drawn && there("other") && there("n4"), "what waited for the rest");
  await frame(); await frame();
  o.waited = drawn.up;
  o.after = Math.abs(place(id) - drawn.at);       // moved since: it was drawn before the glide's end
  log.removeEventListener("touchend", ended); log.removeEventListener("scrollend", rests); log.removeEventListener("scroll", look);
  seen.disconnect();
  return o;
};
const other = line("other", 200);
step.rest = async () => {
  const out = {};
  // over it at rest: lines that go, and heights no scroll can say to the pixel, many times
  await start();
  let id = await back(1500), at = place(id);
  out.above = [];
  for (let i = 0; i < 20; i++) { list.shift(); list.unshift(line("x" + i, 10.4)); list.push(line("y" + i)); draw(); await frame(); out.above.push(Math.abs(place(id) - at)); }
  // a picture over it that loads: its line grows by itself
  document.getElementById("x19").style.height = "300px";
  await frame(); await frame();
  out.picture = Math.abs(place(id) - at);
  // lines under it go: less than fills the screen, then others come; the end is the last line's again
  await start();
  id = await back(100); at = place(id);
  const all = list;
  list = list.slice(0, -3); draw(); await frame(); await sleep(250);
  out.fewer = Math.abs(place(id) - at);
  out.button = document.querySelector(".te-go").classList.contains("on");
  list = [...list, line("w1"), line("w2")]; draw(); await frame(); await sleep(250);
  out.more = Math.abs(place(id) - at);
  te.follow(); await frame(); await frame();
  out.end = Math.round(log.getBoundingClientRect().bottom - log.lastElementChild.getBoundingClientRect().bottom);
  // a finger on a line that is drawn anew: its end is heard still, and the log's end is followed again
  await start();
  const under = log.lastElementChild;
  under.dispatchEvent(new Event("touchstart", { bubbles: true }));
  list[list.length - 1] = line("anew", 120); draw(); list.push(line("next")); draw();
  await frame(); await sleep(250);
  out.held = [gap(), under.isConnected];
  under.dispatchEvent(new Event("touchend", { bubbles: true }));
  await sleep(300);
  out.letGo = gap();
  // the finger goes on a little after a line came under it: no wish to read back; up from there is one
  const last = () => log.lastElementChild, touch = (el, what) => el.dispatchEvent(new Event(what, { bubbles: true }));
  const under2 = async (by, px = 100) => {
    await start();
    const el = last();
    touch(el, "touchstart");
    list.push(`<div class="msg claude" id="came" style="height: ${px}px">came</div>`); draw(); await frame();
    for (let i = 0; i < 5; i++) { scroll(log.scrollTop + by); await frame(); await frame(); }
    touch(el, "touchend"); await sleep(300);
    return te.following() ? px > 600 ? place("came") : gap() : null;
  };
  out.under = [await under2(-2), await under2(2), await under2(-40), await under2(-2, 900), await under2(2, 900)];
  // another finger, not on the log, when this one goes
  await start();
  const f = new Event("touchend", { bubbles: true }); f.touches = [{ target: document.body }];
  touch(last(), "touchstart"); last().dispatchEvent(f); await sleep(200);
  list.push(line("free")); draw(); await frame(); await frame();
  out.other = gap();
  // the conversation is another, short one: it shows, no room under it
  await start(); await back(1500);
  list = [line("only")]; draw(); await frame(); await frame();
  out.short = [place("only"), log.clientHeight, log.scrollTop, te.following()];
  // the line read is itself drawn anew, taller: it grows down
  await start(); await back(1500);
  list[30] = line("tall", 400); te.write(list.join("")); scroll(document.getElementById("tall").offsetTop + 100); await frame(); await sleep(250);
  at = place("tall"); list[30] = line("taller", 500); draw(); await frame();
  out.itself = place("taller") - at;
  document.getElementById("taller").outerHTML = line("own", 700); await frame(); await frame();
  out.byItself = place("own") - at;
  // the glide of the ↓ stopped by a mouse: what comes then leaves it there
  await start(); await back(2500);
  document.querySelector(".te-go").click(); await sleep(80);
  touch(log, "pointerdown"); const stopped = log.scrollTop;
  await frame(); list.push(line("after")); draw(); await sleep(250);
  out.stopped = [log.scrollTop - stopped, te.following()];
  // words selected while lines wait for the finger: the newest are drawn, not those that waited
  await start(); await back(1500);
  const top = [...log.children].find(e => place(e.id) >= 0);
  touch(top, "touchstart");
  list = list.slice(1); draw();                                   // waits
  getSelection().selectAllChildren(top);
  list.push(line("newest")); draw();
  touch(top, "touchend"); await sleep(300);
  getSelection().removeAllRanges(); await sleep(600);
  out.selected = [!!document.getElementById("newest"), !!document.getElementById("l0")];
  await start();
  // the lines that stay are the same elements: their pictures don't load again
  const kept = document.getElementById("l40");
  list.push(line("last")); draw();
  out.same = kept === document.getElementById("l40");
  // keptlines.js
  const t = (...ids) => ids.map(x => ({ role: "assistant", kind: "text", text: String(x) })), said = l => l.map(x => x.text).join(" ");
  out.joined = [said(joined(t(1, 2, 3, 4), t(3, 4, 5))), said(joined(t(1, 2, 3), t(1, 2, 3, 4))), said(joined(t(1, 2), t(7, 8))),
                said(joined(t("a", "a", "b", "a"), t("a", "b", "a", "c"))), said(joined(t(1, 2), []))];
  const read = keptLines();
  read.of(t(1, 2, 3), false).held.add("1|3");
  const o = read.of(t(2, 3, 4), true), again = keptLines();
  again.put(JSON.parse(JSON.stringify(read.now())));
  out.kept = [said(o.log), [...o.held], said(again.of(t(3, 4, 5), true).log), said(read.of(t(2, 3, 4), false).log), read.now().shown];
  return out;
};
window.ready = true;
</script></body></html>"""

DRIVE = r"""
const [, , PORT, CDP] = process.argv;
let page = null;
for (let i = 0; i < 100 && !page; i++) {
  try { page = (await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json()).find(t => t.type === "page"); } catch { }
  if (!page) await new Promise(r => setTimeout(r, 100));
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map();
ws.onmessage = m => { const d = JSON.parse(m.data); if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); } };
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async e => {
  const r = (await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result;
  if (r?.exceptionDetails) { console.error(r.exceptionDetails.exception?.description || e); process.exit(3); }
  return r?.result?.value;
};
await cmd("Emulation.setDeviceMetricsOverride", { width: 390, height: 600, deviceScaleFactor: 1, mobile: true });
await cmd("Emulation.setTouchEmulationEnabled", { enabled: true });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
for (let i = 0; i < 100 && !await ev("!!window.ready"); i++) await new Promise(r => setTimeout(r, 50));
// Half way the finger waits until a line over the one read has gone from the list
const changed = async () => { while (!await ev("step.changed")) await new Promise(r => setTimeout(r, 10)); };
const out = { finger: [] };
for (const [way, busy] of [[400, false], [-400, false], [400, true]]) {
  await ev("step.finger()");
  const seen = ev(`step.watch(${busy})`);
  // 400 px in a fifth of a second, let go while it moves: it glides on. By the times given here: Chromium takes the speed
  // from them, and by the clock a busy machine's touchEnd came so late that the finger had stopped, and nothing glided (#6249)
  const began = Date.now() / 1000; let sent = 0;
  const y0 = way > 0 ? 100 : 500, touch = (type, y) => cmd("Input.dispatchTouchEvent", { type, timestamp: began + .012 * sent++, touchPoints: type === "touchEnd" ? [] : [{ x: 200, y }] });
  await touch("touchStart", y0);
  for (let i = 1; i <= 16; i++) { await touch("touchMove", y0 + way * i / 16); await new Promise(r => setTimeout(r, 12)); if (i === 8) await changed(); }
  await touch("touchEnd");
  out.finger.push(await seen);
}
out.rest = await ev("step.rest()");
console.log(JSON.stringify(out));
process.exit(0);
"""


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class ReadBackPartsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            site, cdp = os.path.join(tmp, "site"), free_port()
            os.mkdir(site)
            for name in PARTS:
                shutil.copy(os.path.join(WEB, name), site)
            for name, words in (("icons.js", "export const icon = () => '';"), ("index.html", PAGE), ("../drive.mjs", DRIVE)):
                with open(os.path.join(site, name), "w") as f:
                    f.write(words)
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=site))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp}/profile",
                                        f"--remote-debugging-port={cdp}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                p = subprocess.run([NODE, f"{tmp}/drive.mjs", str(httpd.server_address[1]), str(cdp)],
                                   capture_output=True, text=True, timeout=180)
            finally:
                browser.terminate()
                browser.wait(10)
                httpd.shutdown()
                httpd.server_close()
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.seen = json.loads(p.stdout.strip().splitlines()[-1])
        cls.rest = cls.seen["rest"]

    def test_a_finger_and_its_glide_move_it_alone(self):
        for s in self.seen["finger"]:       # the last on a page that is busy for a while in the middle of the glide
            self.assertGreater(s["far"], 410, s)            # the finger went 400: it glided on
            self.assertGreater(s["gliding"], 0, s)          # and was watched as it did
            self.assertEqual(s["writes"], 0, s)
            self.assertLess(s["moved"], 1, s)
            self.assertTrue(s["waited"], s)                 # what changed over the line read waited
            self.assertLess(s["jump"], 1, s)                # and came at rest, the line where it was
            self.assertLess(s["after"], 1, s)

    def test_what_changes_over_it_moves_nothing(self):
        self.assertLess(max(self.rest["above"]), 1, self.rest)
        self.assertLess(self.rest["picture"], 1, self.rest)

    def test_lines_that_go_under_it_leave_it(self):
        self.assertLess(self.rest["fewer"], 1, self.rest)
        self.assertLess(self.rest["more"], 1, self.rest)
        self.assertFalse(self.rest["button"], self.rest)    # its last line is in sight: nothing to go down to
        self.assertEqual(self.rest["end"], 12, self.rest)   # the log's own padding, no room left

    def test_the_end_waits_for_the_finger(self):
        gap, there = self.rest["held"]
        self.assertGreater(gap, 40, self.rest)
        self.assertFalse(there, self.rest)
        self.assertLess(self.rest["letGo"], 2, self.rest)

    def test_what_comes_under_a_finger_at_the_end_is_followed(self):
        a_bit_up, down, up, long_up, long_down = self.rest["under"]
        self.assertLess(a_bit_up, 2, self.rest)
        self.assertLess(down, 2, self.rest)
        self.assertIsNone(up, self.rest)                    # 200 px up: read back
        for start in (long_up, long_down):
            self.assertTrue(0 <= start <= 8, self.rest)     # a long answer from its first line
        self.assertLess(self.rest["other"], 2, self.rest)

    def test_another_conversation_shows(self):
        top, height, scroll, following = self.rest["short"]
        self.assertEqual([top, height, scroll, following], [4, 600, 0, True], self.rest)

    def test_the_line_read_grows_down(self):
        self.assertLess(abs(self.rest["itself"]), 1, self.rest)
        self.assertLess(abs(self.rest["byItself"]), 1, self.rest)

    def test_a_stopped_glide_stays(self):
        self.assertEqual(self.rest["stopped"], [0, False], self.rest)

    def test_the_newest_lines_win_over_those_that_waited(self):
        self.assertEqual(self.rest["selected"], [True, False], self.rest)

    def test_a_line_that_stays_is_the_same_element(self):
        self.assertTrue(self.rest["same"])

    def test_the_lines_kept(self):
        self.assertEqual(self.rest["joined"], ["1 2 3 4 5", "1 2 3 4", "7 8", "a a b a c", ""])
        self.assertEqual(self.rest["kept"], ["1 2 3 4", ["1|3"], "1 2 3 4 5", "2 3 4", []])


if __name__ == "__main__":
    unittest.main()
