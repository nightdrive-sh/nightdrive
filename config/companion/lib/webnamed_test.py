"""The pictures Claude names show as thumbnails under its words on a phone's page (#6024): in a task's conversation, a
session's, Ask Claude's and under a question. A tap opens one over the whole screen, a swipe's next is the message's
other, Back leaves the conversation as it was; one that is gone leaves its path and no broken picture. The demo's
server over made-up pictures, in WebKit at a phone's size.

    .github/ci/check.py --test config/companion/lib/webnamed_test.py
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from namedpics_test import png, said  # noqa: E402
from webhomescroll_test import WEBKITGTK  # noqa: E402
from webworking_test import in_webkit  # noqa: E402

SCRIPT = r"""
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (what, f) => { for (let i = 0; i < 100; i++) { if (f()) return; await sleep(100); } throw new Error("never came: " + what); };
  const $ = q => document.querySelector(q), all = q => [...document.querySelectorAll(q)];
  const drawn = q => all(q).filter(b => b.querySelector("img").naturalWidth && b.getClientRects().length);
  const names = q => drawn(q).map(b => b.textContent);
  const out = {};
  await until("the home", () => $('[data-app="tasks"]') && $('[data-act="open"][data-id]'));
  dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4102 }, cancelable: true }));
  await until("the task", () => $(".tk-page .tp-segs [data-pane='1']")?.getClientRects().length);
  $(".tk-page .tp-segs [data-pane='1']").click();
  await until("its thumbnails", () => drawn(".tk-page .named-pic").length === 2);
  for (let i = 0; i < 2; i++) await new Promise(r => requestAnimationFrame(() => setTimeout(r)));
  out.task = names(".tk-page .named-pic");
  const r = drawn(".tk-page .named-pic")[0].querySelector("img").getBoundingClientRect();
  out.size = [r.width, r.height];
  out.wide = document.documentElement.scrollWidth <= innerWidth;
  out.words = $(".tk-page .tt-log").textContent.includes("gone.png");
  const step = JSON.stringify(history.state);
  drawn(".tk-page .named-pic")[1].click();
  await until("the viewer", () => all(".lbox img").length === 2 && all(".lbox img").every(i => i.naturalWidth));
  out.place = $(".lb-n").textContent + " " + $(".lb-name").textContent;
  out.big = all(".lbox img").map(i => i.naturalWidth);
  history.back();
  await until("back", () => !$(".lbox"));
  out.back = JSON.stringify(history.state) === step && names(".tk-page .named-pic").length === 2;

  // one that goes while its line is drawn: no broken picture, and nothing left where it was
  const { namedHTML } = await import("/namedpics.js");
  const box = document.createElement("div");
  document.body.append(box);
  box.innerHTML = namedHTML([{ name: "x.png", url: "/api/named/0?of=task:4102&v=1" }]);
  await until("it gone", () => !box.children.length);
  out.failed = namedHTML([{ name: "x.png", url: "/api/named/0?of=task:4102&v=1" }]);

  // a note's pictures aren't these: one that doesn't load leaves its words, and a tap on it is nobody's
  const { noteHtml } = await import("/notemd.js");
  let threw = "";
  addEventListener("error", e => { if (e.message) threw = e.message; });
  box.innerHTML = noteHtml("The plan: ![](plan.png)");
  box.querySelector("img").click();
  await sleep(500);
  out.note = box.textContent.trim() + threw;
  box.remove();

  dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id: "demo-mail" }, cancelable: true }));
  await until("the session's", () => drawn("body > .detail .log .named-pic").length && drawn("body > .detail .qs .named-pic").length);
  out.session = names("body > .detail .log .named-pic");
  out.question = names("body > .detail .qs .named-pic");
  drawn("body > .detail .qs .named-pic")[0].click();
  await until("the question's viewer", () => $(".lbox"));
  history.back();
  await until("back to the session", () => !$(".lbox") && $("body > .detail"));
  out.still = !!$("body > .detail .qs");

  dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id: "ask" }, cancelable: true }));
  await until("Ask Claude's", () => drawn(".askview .named-pic").length);
  out.ask = names(".askview .named-pic");
  drawn(".askview .named-pic")[0].click();
  await until("Ask Claude's viewer", () => $(".lbox img")?.naturalWidth);
  history.back();
  await until("back to Ask Claude", () => !$(".lbox"));
  out.asked = !!$(".askview");
  return JSON.stringify(out);
"""
CID = "0f8fbd8e-0000-4000-8000-000000000001"


@unittest.skipUnless(WEBKITGTK, "needs WebKitGTK 6.0 and gtk4-broadwayd")
class NamedPicturesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp()).resolve()
        cls.addClassCleanup(shutil.rmtree, cls.dir)
        (cls.dir / "before.png").write_bytes(png(1200, 900))
        (cls.dir / "after.png").write_bytes(png(900, 1950, b"\x30\x90\x70"))
        text = f"Before and after: {cls.dir}/before.png and after.png, not {cls.dir}/gone.png."
        state = server.State(True)
        state.tasks.said[4102] = [said("Do task #4102", role="user"), said(text)]
        look, log = state.sessions.look, state.sessions.log
        question = {"request": "named", "questions": [{"question": f"This one: {cls.dir}/after.png?", "header": "", "multiSelect": False,
                                                       "options": [{"label": "Yes", "description": ""}]}]}
        state.sessions.look = lambda: [dict(s, question=question) if s["id"] == "demo-mail" else s for s in look()]
        state.sessions.log = lambda a: log(a) + [said(f"Here: {cls.dir}/before.png")]
        folder = Path(state.ask.dir, CID)
        folder.mkdir(parents=True)
        delta = {"type": "text_delta", "text": f"Found {cls.dir}/after.png"}
        (folder / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in (
            {"type": "nightdrive_turn", "prompt": "Find it", "at": 1},
            {"type": "stream_event", "event": {"type": "content_block_delta", "delta": delta}},
            {"type": "stream_event", "event": {"type": "content_block_stop"}},
            {"type": "nightdrive_end", "status": "done", "message": "", "at": 2})))
        Path(state.ask.dir, "current").write_text(CID)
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

    def test_thumbnails_under_the_message(self):
        self.assertEqual(self.seen["task"], ["before.png", "after.png"])
        w, h = self.seen["size"]
        self.assertTrue(44 <= w <= 240 and 44 <= h <= 128, self.seen["size"])
        self.assertTrue(self.seen["wide"])

    def test_a_tap_opens_it_and_back_returns(self):
        self.assertEqual(self.seen["place"], "2 / 2 after.png")
        self.assertGreaterEqual(min(self.seen["big"]), 900)
        self.assertTrue(self.seen["back"])

    def test_one_that_is_gone_stays_words(self):
        self.assertTrue(self.seen["words"])
        self.assertEqual(self.seen["failed"], "")

    def test_a_notes_pictures_are_left_alone(self):
        self.assertEqual(self.seen["note"], "The plan:")

    def test_a_session_and_its_question(self):
        self.assertEqual((self.seen["session"], self.seen["question"]), (["before.png"], ["after.png"]))
        self.assertTrue(self.seen["still"])

    def test_ask_claude(self):
        self.assertEqual(self.seen["ask"], ["after.png"])
        self.assertTrue(self.seen["asked"])


if __name__ == "__main__":
    unittest.main()
