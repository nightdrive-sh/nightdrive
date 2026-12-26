"""A task opened in Companion's Tasks shows its page from the top, on a phone (#5949): one opened after another had been
read down came up scrolled as far as that one was, at its end at once, as the pages are one element drawn anew and what
scrolls in it kept its place. Opened from the list scrolled far down, from a task it is inside, from the home's way in and
over itself; back in the list, and in the task it was opened from, the place is the one left. A line drawn anew meanwhile
moves nothing. The demo's server in WebKit at a phone's size.

    .github/ci/check.py --test config/companion/lib/webtasktop_test.py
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
  const until = async (what, f) => { for (let i = 0; i < 100; i++) { if (await f()) return; await sleep(100); } throw new Error("never came: " + what); };
  const $ = q => document.querySelector(q);
  // The next frame drawn (Broadway draws one a second, webworking_test.py)
  const drawn = async () => { for (let i = 0; i < 2; i++) await new Promise(r => requestAnimationFrame(() => setTimeout(r))); };
  await until("the home", READY);
  const tasks = await import("/taskdata.js"), home = await import("/home.js");
  home.openApp("tasks");
  const list = $(".tk-app .af-list"), cols = $(".tk-page .tp-cols");
  await until("the list", () => list.querySelectorAll(".tk-row").length > 2 && list.getClientRects().length);
  // Every note long enough to scroll, and one task inside another
  const rows = [...list.querySelectorAll(".tk-row")].map(r => r.dataset.uid);
  const [a, b] = [rows.at(-1), rows.at(-2)], of = uid => tasks.data.tasks.find(t => t.uid === uid);
  const kid = tasks.data.tasks.find(t => !t.done && !rows.includes(t.uid));
  kid.parent = a;
  for (const t of tasks.data.tasks) t.note = Array.from({ length: 60 }, (_, i) => `Line ${i} of ${t.title}`).join("\n\n");
  await tasks.load();
  await drawn();
  const out = { narrow: !$(".tk-page").classList.contains("wide"), opened: {}, list: [], parent: [], read: [] };

  const row = (box, uid) => box.querySelector(`.tk-row[data-uid="${uid}"]`);
  // The page now, and once what comes after it is drawn: how far its title is over the top
  const top = async (name, uid) => {
    if ($(".tk-page .tp-title").textContent !== of(uid).title) throw new Error(name + ": another task's page");
    const at = () => Math.round(cols.scrollTop);
    const now = at();
    await drawn();
    await sleep(300);
    out.opened[name] = [now, at()];
  };
  const read = async () => { cols.scrollTop = cols.scrollHeight; await drawn(); out.read.push(Math.round(cols.scrollTop)); };
  const back = () => $(".tk-page .tp-back").click();
  const tap = (box, uid) => row(box, uid).click();

  // The list low enough for the demo's few rows to scroll, at its end
  list.style.cssText = "flex: none; height: 120px";
  list.scrollTop = list.scrollHeight;
  await drawn();
  const place = Math.round(list.scrollTop);
  const inList = async () => { await drawn(); out.list.push(Math.round(list.scrollTop) - place); };
  out.place = place;
  tap(list, a); await top("the list", a); await read(); back(); await inList();
  tap(list, b); await top("the list, after another", b); await read(); back(); await inList();
  tap(list, a); await top("the list, the same again", a);
  // A task inside it, whose row is under the note; back where that was
  await read();
  const was = Math.round(cols.scrollTop);
  tap($(".tk-page"), kid.uid); await top("a task inside", kid.uid); await read();
  back(); await drawn(); out.parent.push(Math.round(cols.scrollTop) - was);
  if ($(".tk-page .tp-title").textContent !== of(a).title) throw new Error("not back in the task it is inside");
  // Read down, words drawn anew leave it there
  of(a).title += " ~new"; await tasks.load(); await drawn();
  out.parent.push(Math.round(cols.scrollTop) - was);
  // The way in from the home (a run's tile): over another's page, and over its own
  const go = uid => dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: of(uid).number }, cancelable: true }));
  go(b); await top("the home, over another", b); await read();
  go(b); await top("the home, over itself", b); await read();
  // Each ← is a step back in the history (web/taskstep.js), through a moment after the tap
  back(); await until("the task under it", () => $(".tk-page .tp-title").textContent === of(a).title);
  back(); await until("the list again", () => list.getClientRects().length); await inList();
  return JSON.stringify(out);
"""


@unittest.skipUnless(WEBKITGTK, "needs WebKitGTK 6.0 and gtk4-broadwayd")
class TaskTopTest(unittest.TestCase):
    def test_opens_at_top(self):
        state = server.State(True)
        handler = type("Bound", (server.Handler,), {"state": state})
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        handler.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()
        seen = in_webkit(handler.port, SCRIPT)
        self.assertTrue(seen["narrow"])
        self.assertGreater(seen["place"], 60)
        self.assertGreater(min(seen["read"]), 300, seen)        # each was read down before the next opened
        self.assertEqual(len(seen["opened"]), 6, seen)
        for name, at in seen["opened"].items():
            with self.subTest(name):
                self.assertEqual(at, [0, 0])
        self.assertLessEqual(max(map(abs, seen["list"] + seen["parent"])), 1, seen)


if __name__ == "__main__":
    unittest.main()
