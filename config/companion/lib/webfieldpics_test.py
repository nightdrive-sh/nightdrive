"""Pictures picked for a message to Claude are inside its field, over the words (#5938): one or many in one row that
scrolls sideways, the page never wider for them; × takes one out, and Send sends the ones left with the words. The
demo's server in WebKit at a phone's size, the pictures given to the field's file input.

    .github/ci/check.py --test config/companion/lib/webfieldpics_test.py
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

SCRIPT = r"""
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (what, f) => { for (let i = 0; i < 100; i++) { if (f()) return; await sleep(100); } throw new Error("never came: " + what); };
  const $ = q => document.querySelector(q);
  await until("the home", () => $('[data-app="tasks"]') && $('[data-act="open"][data-id]'));
  dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4102 }, cancelable: true }));
  await until("the task", () => $(".tk-page .tp-segs [data-pane='1']")?.getClientRects().length);
  $(".tk-page .tp-segs [data-pane='1']").click();
  const q = s => $(".tk-page .wrow " + s);
  await until("its field", () => q(".wr-field")?.getClientRects().length);
  // The next frame drawn, its ResizeObservers run: until then the page isn't narrow (Broadway draws one a second)
  for (let i = 0; i < 2; i++) await new Promise(r => requestAnimationFrame(() => setTimeout(r)));
  const thumbs = () => [...document.querySelectorAll(".tk-page .wrow .tk-pic:not(.wait)")];
  const pick = async names => {
    const cv = Object.assign(document.createElement("canvas"), { width: 80, height: 60 });
    cv.getContext("2d").fillRect(0, 0, 80, 60);
    const blob = await new Promise(r => cv.toBlob(r, "image/png")), dt = new DataTransfer(), n = thumbs().length;
    for (const name of names) dt.items.add(new File([blob], name, { type: "image/png" }));
    const input = q("input[type=file]");
    input.files = dt.files;
    input.dispatchEvent(new Event("change"));
    await until("the thumbnails", () => thumbs().length === n + names.length);
  };
  const look = () => {
    const at = s => q(s).getBoundingClientRect(), box = at(".wr-field"), strip = q(".mp-pics"), s = at(".mp-pics");
    const tops = thumbs().map(t => t.getBoundingClientRect().top), x = at(".tk-pic button"), plus = at(".wr-pic"), go = at(".wr-go");
    return { n: tops.length, inside: s.top >= box.top && s.left >= box.left && s.right <= box.right, over: s.bottom <= at("textarea").top,
             row: new Set(tops).size === 1, scrolls: strip.scrollWidth > strip.clientWidth, left: strip.scrollLeft, x: x.width,
             under: plus.top >= at("textarea").bottom && plus.top === go.top, wide: document.documentElement.scrollWidth <= innerWidth,
             height: box.height };
  };
  const out = { empty: q(".wr-field").getBoundingClientRect().height };
  await pick(["one.png"]);
  out.one = look();
  await pick(["two.png", "three.png"]);
  out.three = look();
  await pick(["four.png", "five.png", "six.png", "seven.png"]);
  out.many = look();
  for (const name of ["two.png", "four.png", "five.png", "six.png", "seven.png"]) q(`[aria-label="Remove ${name}"]`).click();
  out.left = thumbs().map(t => t.querySelector("img").alt);
  const real = window.fetch;
  out.sent = [];
  window.fetch = async (url, opt) => {
    const path = String(url), body = opt?.body ? JSON.parse(opt.body) : {};
    if (path === "/api/pictures") {
      out.sent.push(body.name);
      return new Response(JSON.stringify({ name: body.name, path: "/kept/" + body.name }), { status: 200 });
    }
    if (path.endsWith("/say")) out.sent.push(body.text);
    return real(url, opt);
  };
  q("textarea").value = "Look at these";
  q("textarea").dispatchEvent(new Event("input", { bubbles: true }));
  q(".wr-go").click();
  await until("the field emptied", () => out.sent.length === 3 && !thumbs().length);
  out.after = q(".wr-field").getBoundingClientRect().height;
  return JSON.stringify(out);
"""


@unittest.skipUnless(WEBKITGTK, "needs WebKitGTK 6.0 and gtk4-broadwayd")
class FieldPicturesTest(unittest.TestCase):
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

    def test_inside_the_field_over_the_words(self):
        for name, n in (("one", 1), ("three", 3), ("many", 7)):
            s = self.seen[name]
            with self.subTest(name):
                self.assertEqual(s["n"], n)
                for what in ("inside", "over", "row", "under", "wide"):
                    self.assertTrue(s[what], (what, s))
                self.assertEqual(s["x"], 22)            # the × a thumbnail's, not the row's 44 px button
                self.assertEqual(s["height"], self.seen["one"]["height"])
        self.assertGreater(self.seen["one"]["height"], self.seen["empty"] + 64)

    def test_many_scroll_sideways_to_the_newest(self):
        self.assertFalse(self.seen["three"]["scrolls"])
        self.assertTrue(self.seen["many"]["scrolls"])
        self.assertGreater(self.seen["many"]["left"], 0)

    def test_removed_ones_dont_go_and_the_rest_do(self):
        self.assertEqual(self.seen["left"], ["one.png", "three.png"])
        self.assertEqual(self.seen["sent"], ["one.png", "three.png",
                                             "Look at these\n\n[Image: /kept/one.png]\n\n[Image: /kept/three.png]"])
        self.assertAlmostEqual(self.seen["after"], self.seen["empty"], delta=1)     # fit() rounds the words' height


if __name__ == "__main__":
    unittest.main()
