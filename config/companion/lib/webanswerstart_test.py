"""A long answer of Claude's is read from its start (#5889): one that comes, or grows as it streams in, taller than the
conversation leaves its first line at the top and stays there; a short one takes the conversation to its end, as your own
words do, and one that comes while you read back moves nothing. In a task's thread, a session's view and Ask Claude's
drawer (toend.js, answerstart.js), the demo's server in WebKit at a phone's size.

    .github/ci/check.py --test config/companion/lib/webanswerstart_test.py
"""
import os
import sys
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from ask_demo import FIRST  # noqa: E402
from webhomescroll_test import WEBKITGTK  # noqa: E402
from webworking_test import in_webkit  # noqa: E402

TASK, SESSION = 4102, "demo-ferry"
LONG = 30                  # paragraphs: more than a phone's screen

# each view in a page of its own, side by side: Broadway's one frame a second makes them slow
COMMON = f"const TASK = {TASK}, SESSION = '{SESSION}', LONG = {LONG};" + r"""
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (what, f) => { for (let i = 0; i < 150; i++) { if (f()) return; await sleep(100); } throw new Error("never came: " + what); };
  const $ = q => document.querySelector(q);
  // The next frames drawn, their ResizeObservers and scroll events run (Broadway draws one a second, webworking_test.py)
  const drawn = async () => { for (let i = 0; i < 2; i++) await new Promise(r => requestAnimationFrame(() => setTimeout(r))); };
  await until("the home", () => $('[data-app="tasks"]') && $('[data-act="open"][data-id]'));

  async function through(view, sel) {
    const log = $(sel), out = {};
    const has = words => log.textContent.includes(words);
    // Claude says name in so many paragraphs, its last "the end of name"; grow: the message being written goes on
    const says = async (name, paragraphs, how = "say") => {
      await fetch(`/test/${view}/${how}/${name}/${paragraphs}`);
      await until(`${view}: ${name}, ${paragraphs}`, () => has(`${name} line ${paragraphs}.`));
      await drawn();
    };
    const look = name => {
      const el = [...log.querySelectorAll(".msg.claude")].find(m => m.textContent.trim().startsWith(name));
      return { gap: Math.round(log.scrollHeight - log.scrollTop - log.clientHeight), scroll: Math.round(log.scrollTop),
               start: el ? Math.round(el.getBoundingClientRect().top - log.getBoundingClientRect().top) : null,
               height: el ? Math.round(el.offsetHeight) : 0, log: log.clientHeight };
    };
    await drawn();
    out.first = look("");
    await says("Short", 1);
    out.short = look("Short");
    await says("Long", LONG);
    out.long = look("Long");
    await fetch(`/test/${view}/you/Mine/1`);
    await until(view + ": yours", () => has("Mine line 1."));
    await drawn();
    out.held = look("Long");                      // what comes under it leaves it there
    log.scrollTop = log.scrollHeight;             // read to its end: followed again
    await drawn();
    await says("Written", 1, "write");
    out.begun = look("Written");
    await says("Written", LONG, "write");
    out.written = look("Written");
    await says("Written", LONG + 10, "write");
    out.more = look("Written");
    log.scrollTop = log.scrollHeight;             // to its end while it is still written: that is followed
    await drawn();
    await says("Written", LONG + 20, "write");
    out.end = look("Written");
    await fetch(`/test/${view}/you/Next/1`);
    await until(view + ": the next", () => has("Next line 1."));
    await drawn();
    log.scrollTop -= 300;
    await drawn();
    out.back = look("");
    await says("Other", LONG);
    out.left = look("");
    return out;
  }

"""

VIEWS = {"session": r"""
  dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id: SESSION }, cancelable: true }));
  await until("the session", () => $("body > .detail .log .msg.claude"));
  return JSON.stringify(await through("session", "body > .detail .log"));
""", "task": r"""
  // its thread comes while the note shows in its place: opened at its end all the same
  await fetch(`/test/task/say/Before/${LONG}`);
  dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: TASK }, cancelable: true }));
  await until("the task", () => $(".tk-page .tp-segs [data-pane='1']")?.getClientRects().length);
  $(".tk-page .tp-segs [data-pane='1']").click();
  await until("its thread", () => $(".tk-page .tt-log .msg.claude"));
  const out = await through("task", ".tk-page .tt-log");
  // Your own words go to the end, wherever you read
  const area = $(".tk-page .wrow textarea");
  area.value = "My own words";
  area.dispatchEvent(new Event("input", { bubbles: true }));
  $(".tk-page .wr-go").click();
  await until("my words", () => $(".tk-page .tt-log").textContent.includes("My own words"));
  await drawn();
  const log = $(".tk-page .tt-log");
  out.sent = { gap: Math.round(log.scrollHeight - log.scrollTop - log.clientHeight) };
  return JSON.stringify(out);
""", "ask": r"""
  await import("/ask.js").then(m => m.openAsk());
  await until("the conversation", () => $(".askview .log .msg.claude"));
  const out = await through("ask", ".askview .log");
  // Closed and opened again: where it was
  const box = $(".askview .log"), top = box.scrollTop;
  history.replaceState(null, "");         // Back, which WebKit does only after a user's own tap
  dispatchEvent(new PopStateEvent("popstate"));
  await until("the drawer's end", () => !$(".askview"));
  await import("/ask.js").then(m => m.openAsk());
  await drawn();
  out.again = Math.round($(".askview .log").scrollTop - top);
  return JSON.stringify(out);
"""}


def words(name, paragraphs):
    return "\n\n".join(f"{name} line {i + 1}." for i in range(int(paragraphs)))


class Handler(server.Handler):
    """The demo's, with /test/VIEW/HOW/NAME/N saying what comes in a conversation: say (Claude, whole), write (Claude's
    message NAME as far as it is written), you"""
    written = 0         # of Ask Claude's message being written, how much went

    def do_GET(self):
        if not self.path.startswith("/test/"):
            return super().do_GET()
        view, how, name, n = self.path.split("/")[2:]
        text = words(name, n)
        if view == "ask":
            self.asked(how, text)
        else:
            lines = self.state.sessions.more if view == "session" else self.state.tasks.task_thread(TASK)["thread"]
            if how == "write" and lines and lines[-1]["text"].startswith(name):
                lines[-1]["text"] = text
            else:
                lines.append({"role": "user" if how == "you" else "assistant", "kind": "text", "text": text})
        self.state.wake.set()
        return self._send(200, {})

    def asked(self, how, text):
        cls = type(self)
        write = self.state.ask._write
        if how == "you":
            write([*([FIRST[5], FIRST[6]] if cls.written else []), {"type": "nightdrive_turn", "prompt": text, "at": 0}])
            cls.written = 0
            return
        new = text[cls.written:] if how == "write" else text
        write([{"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": new}}},
               *([FIRST[5]] if how == "say" else [])])
        cls.written = len(text) if how == "write" else 0


@unittest.skipUnless(WEBKITGTK, "needs WebKitGTK 6.0 and gtk4-broadwayd")
class AnswerStartTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor() as pool:
            cls.seen = dict(zip(VIEWS, pool.map(cls.drive, VIEWS)))

    @staticmethod
    def drive(view):
        state = server.State(True)
        ses = state.sessions
        ses.more, log = [], ses.log
        ses.log = lambda addr: log(addr) + (ses.more if addr == SESSION else [])
        handler = type("Bound", (Handler,), {"state": state})
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        handler.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()
        try:
            return in_webkit(handler.port, COMMON + VIEWS[view])
        finally:
            httpd.shutdown()
            httpd.server_close()

    def each(self, *steps):
        """What was seen at each of steps in every view, said by its view and step when it fails"""
        return [{**self.seen[view][step], "at": f"{view}: {step}"} for view in VIEWS for step in steps]

    def test_a_long_answer_is_at_its_start(self):
        for s in self.each("long", "held", "written", "more"):
            self.assertGreater(s["height"], s["log"], s)        # taller than the conversation's part of the screen
            self.assertTrue(0 <= s["start"] <= 8, s)            # its first line at the top, nothing cut
            self.assertGreater(s["gap"], 40, s)

    def test_a_short_one_and_an_opened_thread_are_at_the_end(self):
        for s in self.each("first", "short", "begun"):
            self.assertLess(s["gap"], 2, s)

    def test_scrolled_to_its_end_it_is_followed(self):
        for s in self.each("end"):
            self.assertLess(s["gap"], 2, s)

    def test_read_back_nothing_moves(self):
        for view in VIEWS:
            with self.subTest(view):
                self.assertGreater(self.seen[view]["back"]["gap"], 200)
                self.assertAlmostEqual(self.seen[view]["left"]["scroll"], self.seen[view]["back"]["scroll"], delta=1)

    def test_your_own_words_go_to_the_end(self):
        self.assertLess(self.seen["task"]["sent"]["gap"], 2)

    def test_ask_opens_again_where_it_was(self):
        self.assertAlmostEqual(self.seen["ask"]["again"], 0, delta=1)


if __name__ == "__main__":
    unittest.main()
