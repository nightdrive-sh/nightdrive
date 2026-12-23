"""A task's page while its message is written, on a phone (#5887): the conversation at its end stays there through each
line typed (writerow.js measured the field by making it small, which let the thread go up), through the keyboard coming
and going, and through lines that come meanwhile. With the keyboard up the page is in the part of the screen that shows
(keyboardpage.js), its field over the keyboard, as a project manager's; a sheet's keyboard leaves it as it is. The
demo's server in WebKit at a phone's size, its visual viewport made lower as iOS does.

    .github/ci/check.py --test config/companion/lib/webkeyboard_test.py
"""
import os
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from webhomescroll_test import WEBKITGTK  # noqa: E402
from webworking_test import in_webkit  # noqa: E402

LINES = 4                  # typed one by one: over two, the field grows
KEYBOARD, MOVED = 336, 120      # the keyboard's height, and how far iOS moved the screen to the field

SCRIPT = f"const LINES = {LINES}, KEYBOARD = {KEYBOARD}, MOVED = {MOVED};" + r"""
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (what, f) => { for (let i = 0; i < 100; i++) { if (f()) return; await sleep(100); } throw new Error("never came: " + what); };
  const $ = q => document.querySelector(q);
  const seen = e => !!e && !!e.getClientRects().length;
  // The next frame drawn, its ResizeObservers run (Broadway draws one a second, webworking_test.py)
  const drawn = async () => { for (let i = 0; i < 2; i++) await new Promise(r => requestAnimationFrame(() => setTimeout(r))); };
  // iOS's visual viewport: the part of the page that shows over the keyboard
  let top = 0, height = innerHeight;
  Object.defineProperty(visualViewport, "offsetTop", { get: () => top });
  Object.defineProperty(visualViewport, "height", { get: () => height });
  const keyboard = async up => {
    [top, height] = up ? [MOVED, innerHeight - KEYBOARD] : [0, innerHeight];
    visualViewport.dispatchEvent(new Event("resize"));
    await drawn();
  };
  await until("the home", () => $('[data-app="tasks"]') && $('[data-act="open"][data-id]'));
  const say = text => fetch("/api/tasks/4102/say", { method: "POST", body: JSON.stringify({ text }),
    headers: { "Content-Type": "application/json", "X-Companion": "1" } });
  for (let i = 0; i < 25; i++) await say(`Line ${i} of a long conversation`);
  dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4102 }, cancelable: true }));
  await until("the task", () => seen($(".tk-page .tp-segs [data-pane='1']")));
  const page = $(".tk-page"), log = $(".tk-page .tt-log"), area = $(".tk-page .wrow textarea");
  const out = { typed: [], came: [] };

  // A sheet's keyboard (the note's), then the conversation's own
  $(".tk-page .tp-title").click();
  await until("the title's sheet", () => $(".scrim input, .scrim textarea"));
  $(".scrim input, .scrim textarea").focus();
  await keyboard(true);
  out.sheet = page.classList.contains("pm-kb");
  await keyboard(false);
  $(".scrim .no").click();      // Cancel
  await until("the sheet's end", () => !$(".scrim"));

  $(".tk-page .tp-segs [data-pane='1']").click();
  await until("its thread", () => log.querySelectorAll(".msg").length > 25);
  await drawn();
  const look = () => ({ gap: Math.round(log.scrollHeight - log.scrollTop - log.clientHeight), log: log.clientHeight,
                        button: $(".tk-page .te-go").classList.contains("on") });
  out.first = look();
  area.focus();
  await keyboard(true);
  const at = e => e.getBoundingClientRect();
  out.up = { ...look(), top: at(page).top, bar: at($(".tk-page .tp-back")).top, field: at($(".tk-page .wrow")).bottom, bottom: top + height };
  const type = words => { area.value += words; area.dispatchEvent(new Event("input", { bubbles: true })); };
  for (let i = 0; i < LINES; i++) {
    type((i ? "\n" : "") + "words");
    await drawn();
    type("x");                      // the field's height stays: nothing but the measuring could move the thread
    const key = look().gap;
    await drawn();
    out.typed.push({ ...look(), key });
  }
  for (let i = 0; i < 2; i++) {
    const n = log.querySelectorAll(".msg").length;
    await say(`A line that comes ${i}`);
    await until("the line", () => log.querySelectorAll(".msg").length > n);
    await drawn();
    out.came.push(look());
  }
  area.blur();
  await keyboard(false);
  out.down = { ...look(), fitted: page.classList.contains("pm-kb"), head: seen($(".tk-page .tp-title")) };
  return JSON.stringify(out);
"""


@unittest.skipUnless(WEBKITGTK, "needs WebKitGTK 6.0 and gtk4-broadwayd")
class KeyboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state = server.State(True)
        handler = type("Bound", (server.Handler,), {"state": state})
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        handler.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()
        try:
            cls.seen = in_webkit(handler.port, SCRIPT)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def at_end(self, s):
        self.assertLess(s["gap"], 2, s)
        self.assertFalse(s["button"], s)

    def test_each_key_leaves_the_thread_at_its_end(self):
        for i, s in enumerate(self.seen["typed"]):
            with self.subTest(lines=i + 1):
                self.assertLess(s["key"], 2, s)
                self.at_end(s)
        self.assertLess(self.seen["typed"][-1]["log"], self.seen["typed"][0]["log"])      # the field did grow

    def test_the_keyboard_and_new_lines_leave_it_there(self):
        for s in (self.seen["first"], self.seen["up"], *self.seen["came"], self.seen["down"]):
            self.at_end(s)

    def test_the_page_is_over_the_keyboard(self):
        up = self.seen["up"]
        self.assertEqual(up["top"], MOVED, up)
        self.assertGreaterEqual(up["bar"], MOVED, up)
        self.assertLessEqual(up["field"], up["bottom"], up)
        self.assertGreater(up["log"], 150, up)      # the conversation keeps some of the screen
        self.assertFalse(self.seen["down"]["fitted"])
        self.assertTrue(self.seen["down"]["head"])

    def test_a_sheets_keyboard_is_not_the_pages(self):
        self.assertFalse(self.seen["sheet"])


if __name__ == "__main__":
    unittest.main()
