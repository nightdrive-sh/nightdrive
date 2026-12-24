"""A long list scrolled down stays where it is as its rows are written anew, on a phone (#5890): Reader's list jumped up by
itself, as the home did (webhomeend_test.py). WebKit lays new words out as no height at first and takes the scroll up to
what that leaves, so every view writes its rows with keepplace.js's rewrite(). Here Reader (its front page and its list),
Inbox, Notes, Deck, Tasks, Sessions and a task's conversation read back up have new words come with a state of the
computer's, scrolled halfway. The demo's server in WebKit at a phone's size.

    .github/ci/check.py --test config/companion/lib/webliststill_test.py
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
  const from = name => import(`/${name}.js`);
  const { store } = await from("api"), home = await from("home");
  const state = () => { for (const fn of store.listeners) fn(store.state); };      // as each one that comes (api.js)
  const seen = {}, MARK = " ~new";
  // The list q, made low enough for the demo's few rows to scroll, halfway down; fresh() brings new words
  const still = async (name, q, fresh) => {
    await until(name, () => $(q)?.children.length && $(q).getClientRects().length);
    const box = $(q);
    await sleep(500);
    box.style.cssText = "flex: none; height: 40px; overflow-anchor: none";      // as an iPhone's
    await until(name + "'s rows", () => box.scrollHeight > 160);
    box.style.height = `${Math.min(300, box.scrollHeight * .3)}px`;
    box.scrollTop = (box.scrollHeight - box.clientHeight) * .7;
    await drawn();
    // What is in view, by its row where rows have an id: words that grow above it take the scroll along
    const top = () => box.getBoundingClientRect().top;
    const row = [...box.querySelectorAll("[data-id], [data-uid]")].find(e => e.getBoundingClientRect().bottom > top())?.dataset;
    const place = () => !row ? -box.scrollTop : [...box.querySelectorAll("[data-id], [data-uid]")]
      .find(e => e.dataset.id === row.id && e.dataset.uid === row.uid).getBoundingClientRect().top - top();
    const at = place(), out = seen[name] = { at: box.scrollTop, moved: [] };
    await fresh();
    state();
    out.fresh = box.textContent.includes(MARK);         // now: the computer's next answer has the old words again
    out.moved.push(Math.round(place() - at));
    await drawn();
    out.moved.push(Math.round(place() - at));
  };
  // What the page has is the computer's still, for these looks: only its own words are new
  const real = window.fetch;
  const same = async f => {
    window.fetch = async () => new Response('{"same":true}', { headers: { "Content-Type": "application/json" } });
    try { await f(); } finally { window.fetch = real; }
  };
  const shut = async q => { $(q).dispatchEvent(new CustomEvent("leave")); await until("out of " + q, () => !$(q)); };
  const mark = list => { for (const x of list) x.title += MARK; };

  const reader = await from("readerdata");
  for (const mode of ["front", "list"]) {
    localStorage.setItem("reader-mode", mode);
    for (const x of reader.data.items) x.title = x.title.replaceAll(MARK, "");
    (await from("reader")).openReader();
    await still("reader " + mode, ".reader .rd-list", async () => { mark(reader.data.items); await same(reader.load); });
    if (mode === "list") {
      // A story read elsewhere leaves the list above the one in view, and comes back
      const box = $(".reader .rd-list"), edge = box.getBoundingClientRect().top, all = reader.data.items;
      const row = [...box.querySelectorAll("[data-id]")].find(e => e.getBoundingClientRect().bottom > edge), id = row.dataset.id;
      const place = () => box.querySelector(`[data-id="${id}"]`).getBoundingClientRect().top - edge;
      const at = place(), first = box.querySelector("[data-id]").dataset.id, n = box.children.length;
      reader.data.items = all.filter(x => x.id !== first); await same(reader.load); state();
      const gone = place() - at, fewer = n - box.children.length;
      reader.data.items = all; await same(reader.load); state();
      seen.row = { gone, came: place() - at, fewer, above: first !== id };
    }
    await shut(".reader");
  }
  const inbox = await from("inboxdata");
  (await from("inbox")).openInbox();
  await still("inbox", ".irows", async () => { mark(inbox.data.messages); await same(inbox.load); });
  await shut(".detail");
  const notes = await from("notedata");
  (await from("notes")).openNotes();
  await still("notes", ".nrows", async () => { mark(notes.data.notes); await same(notes.load); });
  await shut(".detail");
  const deck = await from("deckdata");
  (await from("deck")).openDeck();
  await until("Deck's shelf", () => deck.data.library && $(".deck [data-section=shelf]"));
  $(".deck [data-section=shelf]").click();
  await still("deck", ".dk-rows", async () => {
    for (const x of Object.values(deck.data.library).filter(Array.isArray).flat()) for (const k of ["title", "name", "artist"]) if (x?.[k]) x[k] += MARK;
    await deck.loadSpeakers();
  });
  await shut(".detail");

  const tasks = await from("taskdata");
  home.openApp("tasks");
  await still("tasks", ".tk-app .af-list", async () => { mark(tasks.data.tasks); await same(tasks.load); });
  const say = text => fetch("/api/tasks/4102/say", { method: "POST", body: JSON.stringify({ text }),
    headers: { "Content-Type": "application/json", "X-Companion": "1" } });
  for (let i = 0; i < 12; i++) await say(`Line ${i} of a long conversation`);
  dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4102 }, cancelable: true }));
  await until("the task", () => $(".tk-page .tp-segs [data-pane='1']")?.getClientRects().length);
  $(".tk-page .tp-segs [data-pane='1']").click();
  await until("its thread", () => $(".tt-log").querySelectorAll(".msg").length > 11);
  await still("thread", ".tk-page .tt-log", async () => {
    await say("One more" + MARK);
    await until("the line", () => $(".tt-log").textContent.includes(MARK));
  });
  home.goHome();
  await sleep(1500);
  home.openApp("sessions");
  await still("sessions", ".left > .sessions", () => { for (const s of store.state.sessions) s.name = (s.name || s.project) + MARK; });
  return JSON.stringify(seen);
"""


@unittest.skipUnless(WEBKITGTK, "needs WebKitGTK 6.0 and gtk4-broadwayd")
class ListStillTest(unittest.TestCase):
    def test_lists_stay(self):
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
        row = seen.pop("row")
        self.assertTrue(row["above"] and row["fewer"] == 1, row)
        self.assertLessEqual(max(abs(row["gone"]), abs(row["came"])), 1, row)
        self.assertEqual(len(seen), 8, seen)
        for name, s in seen.items():
            with self.subTest(name):
                self.assertGreater(s["at"], 60)
                self.assertTrue(s["fresh"])                  # its rows were written anew
                self.assertLessEqual(max(map(abs, s["moved"])), 1, s)


if __name__ == "__main__":
    unittest.main()
