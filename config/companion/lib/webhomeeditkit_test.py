"""The home's tiles put in order in WebKit, the iOS app's own engine (#5945; webhomeedit_test.py has the whole of it in
Chromium): held, dragged to the first low place, the others sliding there, and let go with no style left behind.
The pointer's events are the page's own, as WebKitGTK has no touch to drive.

    .github/ci/check.py --test config/companion/lib/webhomeeditkit_test.py
"""
import json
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
  const tile = id => document.querySelector(`section.home [data-tile="${id}"]`);
  const lows = () => [...document.querySelectorAll("section.home .tile.low")].map(e => ({ id: e.dataset.tile, x: e.offsetLeft, y: e.offsetTop }))
    .sort((a, b) => a.y - b.y || a.x - b.x).map(e => e.id);
  const mid = el => { const r = el.getBoundingClientRect(); return { clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 }; };
  const fire = (el, type, at) => el.dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true, pointerId: 7, isPrimary: true,
    pointerType: "touch", button: 0, ...at }));
  await until("the home", () => tile("reader") && tile("deck"));
  await sleep(500);
  const el = tile("reader");
  el.scrollIntoView({ block: "center" });
  const from = mid(el), out = { before: lows() };
  fire(el, "pointerdown", from);
  await until("the hold", () => el.matches(".lifted"));
  // WebKitGTK here may ask for less motion (GTK's own setting): then the outline is the sign, as homeedit.css has it
  out.still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const notes = getComputedStyle(tile("notes"));
  out.sign = out.still ? notes.outlineStyle : notes.animationName;
  out.turns = CSS.supports("rotate", "1deg") && CSS.supports("translate", "1px 1px") && CSS.supports("scale", "1.04");
  const goal = mid(tile("deck"));
  fire(el, "pointermove", { clientX: goal.clientX - 60, clientY: goal.clientY });
  out.dragged = lows();
  const now = mid(el);
  out.off = Math.round(Math.hypot(now.clientX - goal.clientX + 60, now.clientY - goal.clientY));
  fire(el, "pointerup", goal);
  await until("the tile in its place", () => !el.matches(".lifted, .landing"));
  out.dropped = lows();
  out.dom = [...document.querySelectorAll("section.home .tile.low")].map(e => e.dataset.tile);
  out.clean = [...document.querySelectorAll("section.home .tile")].every(e => !e.style.order && !e.style.translate);
  document.querySelector(".arrange-done").click();
  out.ended = !document.body.classList.contains("arranging");
  return JSON.stringify(out);
"""


@unittest.skipUnless(WEBKITGTK, "needs WebKitGTK 6.0 and gtk4-broadwayd")
class HomeEditWebKitTest(unittest.TestCase):
    def test_reader_first(self):
        state = server.State(True)
        handler = type("Bound", (server.Handler,), {"state": state})
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        handler.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()
        try:
            s = in_webkit(handler.port, SCRIPT)
        finally:
            httpd.shutdown()
            httpd.server_close()
        s = json.loads(s) if isinstance(s, str) else s
        self.assertEqual(s["before"][0], "deck")
        self.assertEqual(s["sign"], "dashed" if s["still"] else "arrange-wiggle")
        self.assertTrue(s["turns"])
        self.assertEqual(s["dragged"][0], "reader")
        self.assertLess(s["off"], 12)               # under the finger (its middle was held; its growth is a slide)
        self.assertEqual(s["dropped"], s["dragged"])
        self.assertEqual(s["dom"][0], "reader")
        self.assertTrue(s["clean"] and s["ended"])


if __name__ == "__main__":
    unittest.main()
