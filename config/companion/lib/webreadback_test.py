"""A conversation read back stays where it is read (#6136): the line in view keeps its place on the screen, under a pixel,
in every frame while lines, steps and Working come, change and go under it and the oldest drop off its start (a project
manager's page gets the newest 60 lines, transcript.RECENT). While a finger is on it, or it glides on after, nothing but
that moves it: on an iPhone a scroll written then fights the one under way. In a project manager's conversation, a
task's, a session's view and Ask Claude's drawer, the demo's server at a phone's size: in WebKit, which lays out as an
iPhone does but draws a frame a second here (webworking_test.py), and in Chromium at its full rate, without the scroll
anchoring an iPhone hasn't. Neither has a finger: the page's own events say there is one, and the scroll is moved a step
each frame.

    .github/ci/check.py --test config/companion/lib/webreadback_test.py
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
import transcript  # noqa: E402
from ask_demo import FIRST  # noqa: E402
from webhomescroll_test import CHROMIUM, DRIVE, NODE, WEBKITGTK, free_port  # noqa: E402
from webworking_test import demo_of, in_webkit  # noqa: E402

TASK, SESSION = 4102, "demo-deck"
# What is read: far from both ends, the newest text, the first line there is; with a finger on it, or not. WebKit's frames
# take a second each, so a part of them there
CASES = {"chromium": [f"{place} {how}" for place in ("middle", "last", "oldest") for how in ("still", "finger")],
         "webkit": ["middle still", "last still", "last finger"]}


def text(name, n=6):
    return {"role": "assistant", "kind": "text", "text": "\n\n".join(f"{name} line {i + 1}." for i in range(n))}


def you(name):
    return {"role": "user", "kind": "text", "text": f"{name} asked."}


def tool(what, status="running"):
    return {"role": "assistant", "kind": "tool", "text": f"Bash: {what}", **({"status": status} if status else {})}


def done(lines):
    for e in lines:
        e.pop("status", None)


def start():
    """A long conversation: more lines than a project manager's page gets, its last turn at work"""
    out = []
    for i in range(16):
        out += [you(f"Q{i}"), tool(f"look {i}", None), tool(f"read {i}", None), text(f"A{i}")]
    return out + [you("Now"), tool("begin", None), text("Newest", 40)]


# What happens then, one look each: a function of the lines, and whether the turn is at work after it
STEPS = [
    (lambda x: x.append(tool("one")), True),
    (lambda x: (done(x), x.append(tool("two"))), True),
    (lambda x: (done(x), x.append(text("Second", 2))), True),          # a newer text: the one before folded into the steps
    (lambda x: x.append(tool("three")), True),
    (lambda x: (done(x), x.append(text("Third", 9))), True),
    (lambda x: None, False),                                            # the turn ends: Working goes
    (lambda x: x.append(you("Next")), True),
    (lambda x: x.append(tool("four")), True),
    (lambda x: (done(x), x.append(tool("five")), x.append(tool("six"))), True),
    (lambda x: (done(x), x.append(text("Fourth", 1))), False),
]

COMMON = f"const TASK = {TASK}, SESSION = '{SESSION}', STEPS = {len(STEPS)};" + r"""
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (what, f) => { for (let i = 0; i < 400; i++) { if (f()) return; await sleep(25); } throw new Error("never came: " + what); };
  const $ = q => document.querySelector(q);
  const frame = () => new Promise(r => requestAnimationFrame(() => setTimeout(r)));
  // The views look again every few seconds: here at once
  let ahead = 0;
  const now = Date.now.bind(Date), every = window.setInterval.bind(window);
  Date.now = () => now() + ahead;
  window.setInterval = (f, ms, ...a) => every(f, ms === 2000 ? 100 : ms, ...a);
  let looks = 0;           // the conversation's answers the page has had
  const real = window.fetch;
  window.fetch = async (...a) => { const r = await real(...a); if (/thread|\/log|\/api\/ask\?/.test(String(a[0]))) setTimeout(() => looks++, 30); return r; };
  await until("the home", () => $('[data-app="tasks"]') && $('[data-act="open"][data-id]'));

  async function through(view, sel) {
    const { store } = await import("/api.js");
    const state = () => { for (const fn of store.listeners) fn(store.state); };
    const out = {}, log = $(sel);
    log.style.overflowAnchor = "none";       // an iPhone's Safari has none
    const top = () => log.getBoundingClientRect().top;
    const words = () => [...log.querySelectorAll(".msg p")];
    // Every scroll the page writes itself
    let writes = 0, mine = false;
    const own = Object.getOwnPropertyDescriptor(Element.prototype, "scrollTop");
    Object.defineProperty(log, "scrollTop", { configurable: true, get() { return own.get.call(log); },
      set(v) { if (!mine) writes++; own.set.call(log, v); } });
    const scroll = v => { mine = true; log.scrollTop = v; mine = false; };
    // One step of what happens: said, looked at by the page, and seen
    const step = async i => {
      const was = looks;
      await real(`/test/${view}/${i}`);
      const seen = async () => { ahead += 4000; state(); await sleep(60); };
      for (let n = 0; looks < was + 2 && n < 12; n++) await seen();
    };
    const line = said => words().find(p => p.textContent === said);
    const place = said => { const p = line(said); return p ? p.getBoundingClientRect().top - top() : null; };
    for (const [what, how] of CASES.map(c => c.split(" "))) {
      await real(`/test/${view}/start`);
      ahead += 4000; state();
      await until("the start", () => log.textContent.includes("Newest line 40.") && !log.textContent.includes("Fourth"));
      scroll(log.scrollHeight);
      await frame(); await frame();
      const p = what === "middle" ? line("A9 line 3.") : what === "last" ? line("Newest line 5.") : words()[2];
      const said = p.textContent;
      scroll(log.scrollTop + place(said) - (what === "last" ? 5 : 40));
      await frame(); await sleep(250); await frame();
      const o = out[`${what} ${how}`] = { said, moved: [], room: log.scrollHeight - log.clientHeight - log.scrollTop };
      let at = place(said), going = true;
      if (how === "finger") p.dispatchEvent(new Event("touchstart", { bubbles: true }));
      writes = 0;
      // A finger that moves it up and down a little, or the glide after it
      const pace = i => how === "finger" ? (i % 4 < 2 ? -3 : 3) : 0;
      const watching = (async () => {
        for (let i = 0; going; i++) {
          await new Promise(r => requestAnimationFrame(r));
          const is = place(said);
          o.moved.push(is === null ? null : Math.round((is - at) * 100) / 100);
          if (is === null) at = NaN;
          const by = pace(i), before = own.get.call(log);
          if (by) { scroll(before + by); at -= own.get.call(log) - before; }
        }
      })();
      for (let i = 0; i < STEPS; i++) {
        await step(i);
        await frame();
        if (how === "finger" && i === STEPS / 2) p.dispatchEvent(new Event("touchend", { bubbles: true }));     // gliding on
      }
      going = false;
      await watching;
      o.writes = writes;
      o.came = log.textContent.includes("Fourth line 1.");
      if (how === "finger") { p.dispatchEvent(new Event("touchend", { bubbles: true })); await sleep(300); }
      await until("the last", () => log.textContent.includes("Fourth line 1."));
      if (what === "middle") {
        // before the page's own Reload (returnscroll.js): the lines the next page will have, and no others
        const was = place(said);
        log.dispatchEvent(new Event("nightdrive:unkept"));
        o.unkept = { first: log.textContent.includes("Q0 asked."), moved: Math.abs(place(said) - was) };
      }
      // read on to the end: the newest shows, and what comes is followed again
      scroll(log.scrollHeight);
      await frame(); await sleep(250); await frame();
      o.gap = Math.round(log.scrollHeight - log.clientHeight - log.scrollTop);
      o.under = Math.round(log.getBoundingClientRect().bottom - log.lastElementChild.getBoundingClientRect().bottom);
    }
    return out;
  }
"""

VIEWS = {"pm": r"""
  $('[data-app="tasks"]').click();
  const project = () => $(".af-sec:not(.af-more) ~ .tk-view");
  await until("the projects", project);
  project().click();
  await until("the robot", () => $(".tk-pmbtn")?.getClientRects().length);
  $(".tk-pmbtn").click();
  await until("its thread", () => $(".tk-pm .tt-log .msg"));
  return JSON.stringify(await through("pm", ".tk-pm .tt-log"));
""", "task": r"""
  dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: TASK }, cancelable: true }));
  await until("the task", () => $(".tk-page .tp-segs [data-pane='1']")?.getClientRects().length);
  $(".tk-page .tp-segs [data-pane='1']").click();
  await until("its thread", () => $(".tk-page .tt-log .msg"));
  return JSON.stringify(await through("task", ".tk-page .tt-log"));
""", "session": r"""
  dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id: SESSION }, cancelable: true }));
  await until("the session", () => $("body > .detail .log .msg"));
  return JSON.stringify(await through("session", "body > .detail .log"));
""", "ask": r"""
  await import("/ask.js").then(m => m.openAsk());
  await until("the conversation", () => $(".askview .log .msg"));
  return JSON.stringify(await through("ask", ".askview .log"));
"""}


class Handler(server.Handler):
    """The demo's, with /test/VIEW/start giving the view's conversation its lines, and /test/VIEW/N doing step N"""

    def do_GET(self):
        if not self.path.startswith("/test/"):
            return super().do_GET()
        view, what = self.path.split("/")[2:]
        lines, sessions = self.state.lines, self.state.sessions
        had = len(lines) if what != "start" else 0
        if what == "start":
            lines[:] = start()
            working = True
        else:
            act, working = STEPS[int(what)]
            act(lines)
        if view == "ask":
            self.asked(lines, had, working)
        sessions.kind = "working" if working else "ended"
        self.state.wake.set()
        return self._send(200, {})

    def asked(self, lines, had, working):
        """The same as Ask Claude's events: what is new, and which steps are done"""
        demo, out = self.state.ask, []
        if not had:
            demo.cid = str(uuid.uuid4())
        for i, e in enumerate(lines):
            if e["kind"] == "tool" and i >= had:
                out.append({"type": "stream_event", "event": {"type": "content_block_start", "content_block": {
                    "type": "tool_use", "id": f"t{i}", "name": "mcp__nightdrive__calendar_events"}}})
            if e["kind"] == "tool" and "status" not in e:
                out.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "is_error": False}]}})
            if i < had or e["kind"] == "tool":
                continue
            out += [{"type": "nightdrive_turn", "prompt": e["text"], "at": 0}] if e["role"] == "user" else [
                {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": e["text"]}}}, FIRST[5]]
        demo._write(out + ([] if working else [FIRST[6]]), fresh=not had)


def in_chromium(port, script):
    """What script (an async function's body) returns, as JSON, in the page at port: Chromium, a phone's size"""
    cdp = free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        drive = os.path.join(tmp, "drive.mjs")
        with open(drive, "w") as f:
            f.write(DRIVE)
        under = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run", "--force-prefers-reduced-motion",
                                  f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            p = subprocess.run([NODE, drive, str(port), str(cdp), script, "!!document.querySelector('[data-app=tasks]')"],
                               capture_output=True, text=True, timeout=120)
        finally:
            under.terminate()
            under.wait(10)
    if p.returncode:
        raise AssertionError(p.stderr)
    return json.loads(json.loads(p.stdout.strip().splitlines()[-1]))


@unittest.skipUnless(WEBKITGTK or (CHROMIUM and NODE), "needs WebKitGTK 6.0 and gtk4-broadwayd, or Chromium and Node")
class ReadBackTest(unittest.TestCase):
    maxDiff = None
    @classmethod
    def setUpClass(cls):
        runs = [(e, v) for e, there in (("webkit", WEBKITGTK), ("chromium", CHROMIUM and NODE)) if there for v in VIEWS]
        with ThreadPoolExecutor() as pool:
            cls.seen = dict(zip(runs, pool.map(lambda r: cls.drive(*r), runs)))

    @staticmethod
    def drive(engine, view):
        state = server.State(True)
        state.lines = start()
        demo_of(state.sessions)
        newest = lambda: [dict(e) for e in state.lines[-transcript.RECENT:]]        # noqa: E731
        state.sessions.log = lambda addr: newest()
        pm, task = state.tasks.pm_thread, state.tasks.task_thread
        state.tasks.pm_thread = lambda ref: dict(pm(ref), thread=newest())
        state.tasks.task_thread = lambda n: dict(task(n), thread=[dict(e) for e in state.lines])
        handler = type("Bound", (Handler,), {"state": state})
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        handler.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()
        try:
            script = f"const CASES = {CASES[engine]};" + COMMON + VIEWS[view]
            return (in_webkit if engine == "webkit" else in_chromium)(handler.port, script)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def bad(self, wrong, how=""):
        """{engine, view: case: what wrong(case) says of it}, of those it says something of"""
        said = {f"{e}, {v}: {at}": wrong(s) for (e, v), seen in self.seen.items() for at, s in seen.items() if at.endswith(how)}
        return "".join(f"\n{at}: {w}" for at, w in said.items() if w)

    def test_the_line_read_stays_in_place(self):
        def moved(s):
            places = list(dict.fromkeys(s["moved"]))        # each place it was seen at; None: folded away or dropped
            return any(m is None or abs(m) >= 1 for m in places) and places
        self.assertEqual(self.bad(moved), "")
        # it was read back, not at the end, and looked at through every step
        self.assertEqual(self.bad(lambda s: s["room"] <= 40 and s["room"]), "")
        self.assertEqual(self.bad(lambda s: len(s["moved"]) < len(STEPS) and len(s["moved"])), "")

    def test_no_scroll_is_written_under_a_finger(self):
        self.assertEqual(self.bad(lambda s: s["writes"], "finger"), "")

    def test_a_reload_finds_the_same_lines(self):
        self.assertEqual(self.bad(lambda s: "unkept" in s and s["unkept"]["moved"] >= 1 and s["unkept"]), "")
        for (engine, view), seen in self.seen.items():
            if view in ("pm", "session"):                   # those the computer gives the newest lines only
                self.assertFalse(seen["middle still"]["unkept"]["first"], (engine, view))

    def test_the_new_lines_are_at_the_end(self):
        self.assertEqual(self.bad(lambda s: not s["came"] and "not there while read back", "still"), "")
        self.assertEqual(self.bad(lambda s: s["gap"] >= 2 and s["gap"]), "")
        self.assertEqual(self.bad(lambda s: s["under"] >= 30 and s["under"]), "")        # no room left empty under them


if __name__ == "__main__":
    unittest.main()
