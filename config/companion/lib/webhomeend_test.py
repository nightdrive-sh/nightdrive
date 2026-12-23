"""The home scrolled to its end stays there while the page updates, on a phone (#5890): it jumped up by itself. WebKit lays
a tile's new words out as no height at first and takes the scroll up to what that leaves (keepplace.js), and one request
for the computer's part of the tasks that failed took Needs you's rows away until the next (taskstatus.js). Here Tasks'
and Today's rows are written anew with the states that come, that request fails, a task comes and goes, and the new
version's pill shows: the end stays in view, and further up the tile in view stays where it is. The demo's server in
WebKit at a phone's size, with its scroll anchoring and without.

    .github/ci/check.py --test config/companion/lib/webhomeend_test.py
"""
import os
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from webhomescroll_test import READY, WEBKITGTK  # noqa: E402
from webworking_test import in_webkit  # noqa: E402

SCRIPT = f"const READY = () => {READY};" + r"""
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (what, f) => { for (let i = 0; i < 150; i++) { if (f()) return; await sleep(100); } throw new Error("never came: " + what); };
  const box = document.querySelector("section.home"), q = s => box.querySelector(s);
  // The next frame drawn, its scroll events and ResizeObservers run (Broadway draws one a second, webworking_test.py)
  const drawn = async () => { for (let i = 0; i < 2; i++) await new Promise(r => requestAnimationFrame(() => setTimeout(r))); };
  let failing = false, failed = 0, title = "";
  const real = window.fetch;
  window.fetch = async (url, ...more) => {
    if (failing && String(url).includes("/api/tasks/live")) { failed++; throw new TypeError("Load failed"); }
    const r = await real(url, ...more);
    if (!title || !String(url).includes("/api/calendar/today")) return r;
    const a = await r.json();
    for (const e of a.events) e.title += title;
    return new Response(JSON.stringify(a), { headers: { "Content-Type": "application/json" } });
  };
  await until("the home", READY);
  await sleep(1500);
  const { store } = await import("/api.js"), tasks = (await import("/taskdata.js")).data;
  const gap = () => Math.round(box.scrollHeight - box.scrollTop - box.clientHeight);
  const rows = () => box.querySelectorAll(".nt-rows .tk-row").length;
  const state = () => { for (const fn of store.listeners) fn(store.state); };      // as each one that comes (api.js)
  // Needs you's tasks with other titles, as a sync brings them: the tile's rows are written anew
  const retitle = n => { for (const t of tasks.tasks) t.title = t.title.replace(/ ~\d$/, "") + ` ~${n}`; };
  const seen = {};
  {
    const anchor = ANCHOR;
    box.style.overflowAnchor = anchor;
    const out = seen[anchor] = { tasks: [], today: [], middle: [] };
    const whole = anchor === "none";      // as an iPhone's; with it only what the anchoring could change
    const end = async () => { box.scrollTop = 1e6; await drawn(); };
    await end();
    out.max = box.scrollTop;
    for (let i = 0; i < 2; i++) {
      retitle(i);
      state();
      out.tasks.push(gap());
      await drawn();
      out.tasks.push(gap());
    }
    out.retitled = q(".tk-title").textContent;
    {
      title = ` ~${anchor}`;
      document.dispatchEvent(new Event("visibilitychange"));       // back in front: Today asks again
      await until("Today's titles", () => q(".td-title").textContent.endsWith(title));
      out.today.push(gap());
      await drawn();
      out.today.push(gap());
    }

    // Further up: Today's tile at the top of what shows, Tasks' above it written anew
    box.scrollTop += q("[data-tile=today]").getBoundingClientRect().top - box.getBoundingClientRect().top + 30;
    await drawn();
    const place = () => Math.round(q("[data-tile=today]").getBoundingClientRect().top - box.getBoundingClientRect().top);
    const at = place();
    for (let i = 3; i < 5; i++) { retitle(i); state(); out.middle.push(place() - at); await drawn(); out.middle.push(place() - at); }

    if (!whole) return JSON.stringify(out);

    // The computer's part fails for longer than the home waits between two looks, and comes again
    await end();
    out.rows = rows();
    failing = true; failed = 0;
    await until("a failed look", () => failed);
    await drawn();
    out.failed = [rows(), gap()];
    failing = false;
    await sleep(6000);
    out.back = [rows(), gap()];

    // The playhead's time drawn (each second) with the top bar drawn anew (each state's)
    await end();
    const { deckTile } = await import("/tiledeck.js"), bar = document.querySelector(".top");
    deckTile.render(q("[data-tile=deck]"));
    bar.innerHTML = bar.innerHTML;
    out.tick = gap();

    // One look fails as the phone locks, and one after an hour away
    const now = Date.now;
    failing = true; failed = 0;
    await until("a failed look", () => failed);
    Date.now = () => now() + 3600e3;
    document.dispatchEvent(new Event("visibilitychange"));
    failed = 0;
    await until("another", () => failed);
    await sleep(200);
    out.woken = rows();
    failing = false;
    Date.now = now;

    // A home that is longer or shorter for good
    await end();
    const all = tasks.tasks;
    const high = box.scrollHeight;
    tasks.tasks = []; state(); await drawn();
    out.shorter = [high - box.scrollHeight, gap()];
    tasks.tasks = all; state(); await drawn();
    out.longer = [high - box.scrollHeight, gap()];
    document.body.classList.add("stale"); await drawn();
    out.pill = gap();
    document.body.classList.remove("stale"); await drawn();
    out.nopill = gap();

    // Rows that come and go above what is in view, further up than the end
    box.style.paddingBottom = "900px";      // room below, so nothing but the draw moves it
    box.scrollTop += q("[data-tile=today]").getBoundingClientRect().top - box.getBoundingClientRect().top + 30;
    await drawn();
    const today = place();
    tasks.tasks = []; state(); out.gone = place() - today;
    tasks.tasks = all; state(); out.came = place() - today;
    box.style.paddingBottom = "";

    // A home hardly longer than the screen, scrolled a little: near its top, not at its end
    tasks.tasks = []; state(); await drawn();
    box.style.cssText += `;flex: none; height: ${box.scrollHeight - 30}px`;
    box.scrollTop = 4; await drawn();
    const small = box.scrollTop;
    tasks.tasks = all; state(); await drawn();
    out.small = [small, box.scrollTop];
    box.style.height = box.style.flex = "";

    // Left alone at the top, and where you scroll up from the end
    box.scrollTop = 0; await drawn(); retitle(6); state(); await drawn();
    out.top = box.scrollTop;
    await end(); box.scrollTop -= 200; await drawn();
    const up = box.scrollTop;
    retitle(7); state(); await drawn();
    out.up = Math.round(box.scrollTop - up);
  }
  return JSON.stringify(seen[ANCHOR]);
"""


@unittest.skipUnless(WEBKITGTK, "needs WebKitGTK 6.0 and gtk4-broadwayd")
class HomeEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state = server.State(True)
        handler = type("Bound", (server.Handler,), {"state": state})
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.httpd.daemon_threads = True
        handler.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()
        cls.seen = {a: in_webkit(handler.port, f"const ANCHOR = '{a}';" + SCRIPT) for a in ("none", "auto")}

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def each(self):
        for anchor, s in self.seen.items():
            with self.subTest(anchor=anchor):
                self.assertGreater(s["max"], 300)          # a home longer than the screen
                yield s

    def test_rows_written_anew_leave_the_end(self):
        for s in self.each():
            self.assertTrue(s["retitled"].endswith("~1"), s)
            self.assertLessEqual(max(s["tasks"] + s["today"]), 1, s)

    def test_further_up_the_tile_in_view_stays(self):
        for s in self.each():
            self.assertLessEqual(max(map(abs, s["middle"])), 1, s)
        s = self.seen["none"]
        self.assertLessEqual(abs(s["up"]), 1, s)
        self.assertEqual(s["top"], 0, s)
        self.assertLessEqual(max(abs(s["gone"]), abs(s["came"])), 1, s)
        self.assertEqual(s["small"], [4, 4], s)

    def test_a_failed_look_takes_no_rows(self):
        s = self.seen["none"]
        self.assertGreater(s["rows"], 0, s)
        for rows, gap in (s["failed"], s["back"]):
            self.assertEqual(rows, s["rows"], s)
            self.assertLessEqual(gap, 1, s)
        self.assertEqual(s["woken"], s["rows"], s)

    def test_the_playhead_leaves_the_end(self):
        s = self.seen["none"]
        self.assertLessEqual(s["tick"], 1, s)

    def test_the_end_is_followed(self):
        s = self.seen["none"]
        self.assertGreater(s["shorter"][0], 50, s)
        self.assertLessEqual(max(s["shorter"][1], s["longer"][1], s["pill"], s["nopill"]), 1, s)


if __name__ == "__main__":
    unittest.main()
