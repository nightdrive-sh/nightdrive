"""What a session does now shows where its conversation goes on, as on the desktop (#5765): Working is the log's last
line, not under the title, scrolls with it (#6131) and goes when the turn ends, the view staying where it was; what it
asks (a question, a permission) is a card between the log and the message field, answered there. On a project manager's page, a task's Claude pane and a
session's own view, the demo's server in WebKit at a phone's size (WebKitGTK on Broadway, as webhomescroll_test.py).

    .github/ci/check.py --test config/companion/lib/webworking_test.py
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from sessions import DEMO_QUESTION  # noqa: E402
from webhomescroll_test import BROADWAY, WEBKITGTK, free_port  # noqa: E402

PERMISSION = {"tool": "Bash", "what": "make check", "request": "perm", "allow": True}
QUESTION = dict(DEMO_QUESTION, request="ask")

# argv: the page's port, the script (an async function's body)
WEBKIT = r"""
import sys
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import GLib, Gtk, WebKit
port, script = sys.argv[1:]
loop, code = GLib.MainLoop(), [1]
if hasattr(Gtk, "ReducedMotion"):       # GTK 4.20: views open in place, without their slide (gtk-enable-animations isn't it)
    Gtk.Settings.get_default().props.gtk_interface_reduced_motion = Gtk.ReducedMotion.REDUCE
view = WebKit.WebView()
win = Gtk.Window(default_width=390, default_height=844, decorated=False, child=view)
win.present()
def done(v, r):
    try:
        print(v.call_async_javascript_function_finish(r).to_string(), flush=True)
        code[0] = 0
    except GLib.Error as e:
        print(e.message, file=sys.stderr)
    loop.quit()
view.connect("load-changed", lambda v, e: e == WebKit.LoadEvent.FINISHED and
             v.call_async_javascript_function(script, -1, None, None, None, None, done))
view.load_uri(f"http://127.0.0.1:{port}/")
GLib.timeout_add_seconds(100, loop.quit)
loop.run()
sys.exit(code[0])
"""

SCRIPT = r"""
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (what, f) => { for (let i = 0; i < 100; i++) { if (f()) return; await sleep(100); } throw new Error("never came: " + what); };
  const $ = q => document.querySelector(q);
  const now = kind => fetch("/test/" + kind);       // what the sessions do from here on
  // The next frame drawn. With nobody watching Broadway draws one a second, and until it does no ResizeObserver has run:
  // the page isn't narrow yet (appframe.js) and the log not at its end (toend.js), as nobody ever sees them (#5793)
  const drawn = () => new Promise(r => requestAnimationFrame(() => setTimeout(r)));
  const seen = e => !!e && !!e.getClientRects().length;
  // The write row under it (writerow.css, #5792): the words' lines of room while empty, its lowest button's height, and
  // whether the buttons are all in one row under the words, inside the box
  const writing = root => {
    const el = [...document.querySelectorAll(`${root} .wrow`)].find(seen);
    if (!el) return null;
    const area = el.querySelector("textarea"), lines = () => area.getBoundingClientRect().height / parseFloat(getComputedStyle(area).lineHeight);
    const rest = lines();                       // one row until it is touched (#6027)
    area.focus(); area.dispatchEvent(new Event("focus"));      // no window has the keyboard here
    const a = area.getBoundingClientRect(), box = el.querySelector(".wr-field").getBoundingClientRect();
    const buttons = [...el.querySelectorAll("button")].filter(seen).map(b => b.getBoundingClientRect());
    const row = { rest, hint: area.placeholder, lines: lines(), button: Math.min(...buttons.map(b => b.height)),
             under: buttons.length > 1 && buttons.every(b => b.top >= a.bottom && b.top === buttons[0].top && b.bottom <= box.bottom) };
    area.blur(); area.dispatchEvent(new Event("blur"));
    return row;
  };
  // root's Working, the log's last line, or its card (what) under the log, over its field, all on the screen
  const look = async (root, what, below) => {
    await drawn();
    const r = q => $(`${root} ${q}`).getBoundingClientRect(), log = r(".te-box"), it = r(what), under = r(below);
    const last = [...$(root).querySelectorAll(".te-box .msg, .te-box .steps")].pop()?.getBoundingClientRect();
    const inLog = $(`${root} ${what}`) === $(`${root} .te-box`).firstElementChild.lastElementChild;
    return { order: (inLog ? it.bottom : log.bottom) <= (inLog ? log.bottom : it.top) + 1 && it.bottom <= under.top + 1, inLog,
             under: Math.round(under.top - log.bottom), gap: Math.round(inLog ? it.top - (last?.bottom ?? 0) : under.top - it.bottom),
             last: !!last && last.bottom <= it.top + 1 && last.bottom > log.top, log: Math.round(log.height),
             row: writing(root), fits: under.bottom <= innerHeight + 1, words: $(`${root} ${what}`).textContent.trim() };
  };
  // Scrolled up in root's log, then the turn ends (and goes on again): where the log is meanwhile
  const readingBack = async root => {
    const box = $(`${root} .te-box`).firstElementChild, gap = () => box.scrollHeight - box.scrollTop - box.clientHeight;
    const by = { end: gap(), room: box.scrollHeight - box.clientHeight };
    box.style.flex = "none"; box.style.height = "90px";      // the demo's thread is short: a log it doesn't fit in
    await drawn(); await drawn();
    by.short = gap();
    box.scrollTop -= 100;      // more than the turn's end takes (Working, a step folded) and toend.js AT_END_PX
    await drawn(); await drawn();
    const was = box.scrollTop, there = () => box.querySelector(".cworking");
    by.sight = there().getBoundingClientRect().top < box.getBoundingClientRect().bottom;
    await now("ended"); await until("the end, read back", () => !there()); await drawn();
    by.ended = box.scrollTop - was;
    await now("working"); await until("Working, read back", there); await drawn();
    by.working = box.scrollTop - was;
    // at the end again: it stays there as Working goes and comes
    box.scrollTop = box.scrollHeight;
    await drawn(); await drawn();
    await now("ended"); await until("the end, at the end", () => !there()); await drawn();
    by.endedAtEnd = gap();
    await now("working"); await until("Working, at the end", there); await drawn();
    by.workingAtEnd = gap();
    box.style.flex = box.style.height = "";
    return by;
  };
  const out = {};
  await until("the home", () => $('[data-app="tasks"]') && $('[data-act="open"][data-id]'));

  // A project manager's page
  $('[data-app="tasks"]').click();
  const project = () => $(".af-sec:not(.af-more) ~ .tk-view");
  await until("the projects", project);
  project().click();
  await until("the robot", () => seen($(".tk-pmbtn")));
  $(".tk-pmbtn").click();
  const pm = ".tk-pm", line = `${pm} .cworking`, card = `${pm} .tt-ask`;
  await until("its thread", () => $(`${pm} .tt-log .msg`));
  await until("Working", () => seen($(line)));
  out.pm = { ...await look(pm, ".cworking", ".wrow"), head: $(`${pm} .pm-head`).textContent, stop: seen($(`${pm} .tp-stop`)) };
  out.pmBack = await readingBack(pm);
  await now("ended");
  await until("the turn's end", () => !seen($(line)));
  out.pmEnded = { stop: seen($(`${pm} .tp-stop`)), card: seen($(card)) };
  await now("question");
  await until("the question", () => seen($(`${card} .qs`)));
  out.pmQuestion = { ...await look(pm, ".tt-ask", ".wrow"), working: seen($(line)), head: $(`${pm} .pm-head`).textContent };
  $(`${card} .opt`).click();
  $(`${card} .opt.on`) ? $(`${card} [data-send]`).click() : null;      // drawn again with the pick, its Send lit
  await until("the answer", () => !seen($(card)));
  await now("permission");
  await until("the permission", () => seen($(`${card} [data-act="allow"]`)));
  out.pmPermission = { ...await look(pm, ".tt-ask", ".wrow"), working: seen($(line)), head: $(`${pm} .pm-head`).textContent };
  // gone with the sessions' state, whenever the view's own look comes: five in a row, each soon
  out.gone = [];
  for (let i = 0; i < 5; i++) {
    const t = Date.now();
    $(`${card} [data-act="deny"]`).click();
    await until("the denial", () => !seen($(card)));
    out.gone.push(Date.now() - t);
    if (i < 4) { await now("permission"); await until("the next", () => seen($(card))); }
  }

  // A task's page: the dot on the switch over the note, the line in Claude's pane
  await now("working");
  dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4102 }, cancelable: true }));
  await until("the task", () => seen($(".tk-page .tp-segs [data-pane='1']")));
  await until("its dot", () => seen($(".tk-page .tp-dot")));
  $(".tk-page .tp-segs [data-pane='1']").click();
  await until("the task's Working", () => seen($(".tk-page .cworking")));
  await until("its thread", () => $(".tk-page .tt-log .msg"));
  out.task = { ...await look(".tk-page", ".cworking", ".wrow"), head: $(".tk-page .tp-head .tp-meta").textContent };

  // A session's own view
  dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id: "demo-deck" }, cancelable: true }));
  await until("the session", () => $("body > .detail .log .msg"));
  await until("the session's Working", () => seen($("body > .detail .cworking")));
  out.session = { ...await look("body > .detail", ".cworking", ".dbottom"), head: $("body > .detail .dhead").textContent };
  out.sessionBack = await readingBack("body > .detail");
  // The project manager's conversation opened from Sessions, not from Tasks
  dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id: "run-demo-pm" }, cancelable: true }));
  await until("the manager's session", () => $("body > .detail:not(.leaving) .dhead").textContent.includes("PM") && seen($("body > .detail:not(.leaving) .wrow")));
  out.pmSession = writing("body > .detail:not(.leaving)");
  await now("ended");
  await until("the session's end", () => !seen($("body > .detail .cworking")));
  return JSON.stringify(out);
"""


class Handler(server.Handler):
    """The demo's, with the project manager's run in the state and /test/KIND saying what the sessions do"""

    def do_GET(self):
        if self.path.startswith("/test/"):
            self.state.sessions.kind = self.path.rpartition("/")[2]
            self.state.wake.set()
            return self._send(200, {})
        return super().do_GET()


def demo_of(ses):
    """The demo's sessions with the PM's run (tasks' thread session "demo-pm"), as ses.kind has it"""
    ses.kind, look = "working", ses.look

    def changed():
        out = look()
        kind = "ended" if "run-demo-pm" in ses.answered and ses.kind != "working" else ses.kind
        for s in out:
            if s["id"] == "demo-deck" and ses.kind == "ended":
                s["state"] = "waiting"
        state = {"working": "working", "permission": "permission"}.get(kind, "waiting")
        out.append({"id": "run-demo-pm", "project": "Nightdrive", "dir": "~", "topic": "Nightdrive PM", "name": "Nightdrive PM",
                    "state": state, "started": time.time() - 60, "last": "", "run": True, "pm": True, "wants": False,
                    **({"permission": PERMISSION} if kind == "permission" else {}),
                    **({"asks": "", "question": QUESTION} if kind == "question" else {})})
        return out
    ses.look = changed
    answer, reply = ses.answer, ses.reply

    def then_end(f):
        def call(*args):
            f(*args)
            ses.answered.pop("run-demo-pm", None)
            ses.kind = "ended"
        return call
    ses.answer, ses.reply = then_end(answer), then_end(reply)


def in_webkit(port, script):
    """What script (an async function's body) returns, as JSON, in the page at port: WebKit, 390x844 on Broadway"""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.chmod(tmp, 0o700)
        # nothing of the user's session, its bus and screen included
        env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS")
               and not k.startswith("XDG_")}
        env.update(HOME=tmp, XDG_RUNTIME_DIR=tmp, GDK_BACKEND="broadway", BROADWAY_DISPLAY=":6",
                   GSETTINGS_BACKEND="memory", GTK_A11Y="none")
        under = subprocess.Popen([BROADWAY, "--address", "127.0.0.1", "--port", str(free_port()), ":6"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        try:
            time.sleep(0.5)
            p = subprocess.run([sys.executable, "-c", WEBKIT, str(port), script],
                               capture_output=True, text=True, timeout=120, env=env)
        finally:
            under.terminate()
            under.wait(10)
    if p.returncode:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout.strip().splitlines()[-1])


@unittest.skipUnless(WEBKITGTK, "needs WebKitGTK 6.0 and gtk4-broadwayd")
class WorkingLineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state = server.State(True)
        demo_of(state.sessions)
        handler = type("Bound", (Handler,), {"state": state})
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.httpd.daemon_threads = True
        cls.port = handler.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()
        cls.seen = cls.drive()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    @classmethod
    def drive(cls):
        return in_webkit(cls.port, SCRIPT)

    def under_the_log(self, s):
        self.assertTrue(s["order"], s)              # it, then the field
        self.assertTrue(s["last"], s)               # the newest line in sight right over it
        self.assertLess(s["gap"], 30, s)            # Working from the last message, a card from the field
        self.assertTrue(s["fits"], s)
        self.assertNotIn("Working", s["head"], s)

    def test_working_is_the_last_line(self):
        for where in ("pm", "task", "session"):
            with self.subTest(where):
                self.under_the_log(self.seen[where])
                self.assertTrue(self.seen[where]["inLog"], self.seen[where])
                self.assertLess(self.seen[where]["under"], 20, self.seen[where])       # no room kept for it over the field
                self.assertTrue(self.seen[where]["words"].endswith("Working"))     # after its glyph
        self.assertTrue(self.seen["pm"]["stop"])

    def test_it_scrolls_with_the_conversation(self):
        for where in ("pmBack", "sessionBack"):
            with self.subTest(where):
                s = self.seen[where]
                self.assertFalse(s["sight"], s)
                for k in ("ended", "working", "short", "endedAtEnd", "workingAtEnd"):
                    self.assertLess(abs(s[k]), 2, (k, s))

    def test_the_buttons_are_under_the_words(self):
        for where in ("pm", "task", "session"):
            with self.subTest(where):
                row = self.seen[where]["row"]
                self.assertLess(row["rest"], 2, row)
                self.assertGreaterEqual(row["lines"], 2, row)
                self.assertGreaterEqual(row["button"], 44, row)
                self.assertTrue(row["under"], row)

    def test_a_manager_is_named_the_same_from_sessions_and_tasks(self):
        self.assertEqual(self.seen["pm"]["row"]["hint"], "Message the Project Manager…")
        self.assertEqual(self.seen["pmSession"]["hint"], self.seen["pm"]["row"]["hint"])
        self.assertEqual(self.seen["session"]["row"]["hint"], "Message Claude…")

    def test_it_goes_with_the_turn(self):
        self.assertEqual(self.seen["pmEnded"], {"stop": False, "card": False})

    def test_what_it_asks_is_over_the_field(self):
        for what, label in (("pmQuestion", "Asks you something"), ("pmPermission", "Asks to be allowed")):
            with self.subTest(what):
                s = self.seen[what]
                self.under_the_log(s)
                self.assertFalse(s["working"], s)
                self.assertIn(label, s["head"])             # the title's line says it too, as the desktop's
                self.assertNotIn("Answer", s["head"])       # the card has the answers
                self.assertGreater(s["log"], 100, s)        # the conversation keeps some of the screen
        self.assertLess(max(self.seen["gone"]), 1500, self.seen["gone"])
        self.assertIn("make check", self.seen["pmPermission"]["words"])


if __name__ == "__main__":
    unittest.main()
