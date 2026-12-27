"""What a page has in front, as it tells the computer before a notification (#6092, web/front.js): the conversation on
the screen, a session's, a task's, a project manager's or Ask Claude's, and nothing when it is under a drawer or a sheet,
on a phone's other pane, or the page is hidden. The demo's server in a headless Chromium, at a phone's width and an
iPad's; the question itself goes the whole way too, on the page's event stream and back.

    .github/ci/check.py --test config/companion/lib/webfront_test.py
"""
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ask_demo  # noqa: E402
import front  # noqa: E402
import server  # noqa: E402
import webthread_test as base  # noqa: E402

DRIVE = base.DRIVE.split("// A session's view\n")[0] + r"""
const now = async () => JSON.parse(await ev(`import("/front.js").then(m => JSON.stringify(m.front()))`, true));
const step = async name => { await sleep(700); out[name] = await now(); await shot(name); };
await until(`!!document.querySelector('[data-act="open"][data-id]')`);
await step("home");
out.id = await ev(`document.querySelector('[data-act="open"][data-id]').dataset.id`);
await ev(`dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id: ${JSON.stringify(out.id)} }, cancelable: true }))`);
await until(`!!document.querySelector('body > .detail .log .msg')`);
await step("session");
await ev(`Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true })`);
await step("hidden");
await ev(`delete document.visibilityState`);
await ev(`import("/front.js").then(m => m.cover())`, true);
await step("settings");
await ev(`document.body.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }))`);
await step("touched");
// Ask Claude's drawer over it: its own conversation once there is one
await ev(`import("/ask.js").then(m => m.say("What do I have today?"))`, true);
await until(`import("/askdata.js").then(m => !!m.conv.id && !m.conv.busy)`);
await step("ask");
out.askId = await ev(`import("/askdata.js").then(m => m.conv.id)`, true);
await ev(`import("/api.js").then(m => { window.shut = m.sheet("<p>A sheet</p>").close; })`, true);
await step("sheet");
await ev(`shut()`);
await ev(`document.querySelector('.askview [data-ask="close"]').click()`);
await until(`!document.querySelector('.askview')`);
await step("closed");
await ev(`document.querySelector('body > .detail').dispatchEvent(new CustomEvent("leave"))`);
await until(`!document.querySelector('body > .detail')`);
// A task's page: its note first on a phone, then its conversation
await ev(`dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: 4101 }, cancelable: true }))`);
await until(`!!document.querySelector('.tk-page .tp-segs [data-pane="1"]')`);
await step("task");
await ev(`document.querySelector('.tk-page .tp-segs [data-pane="1"]').click()`);
await until(`!!document.querySelector('.tk-page .tt-log .msg')`);
await step("thread");
await sleep(1500);         // the computer's own question of it (WholeWay)
// A project manager's, from its project's list
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/?pm` });
await until(`!!document.querySelector('[data-act="open"][data-id]')`);
await ev(`import("/home.js").then(m => { m.openApp("tasks"); })`);
await until(`!!document.querySelector("section.tasks .af-rows [data-view=nightdrive]")`);
await ev(`document.querySelector("section.tasks .af-rows [data-view=nightdrive]").click()`);
await sleep(700);
await ev(`document.querySelector(".tk-pmbtn").click()`);
await until(`!!document.querySelector('.tk-pm .tt-log .msg')`);
await step("manager");
console.log(JSON.stringify(out));
process.exit(0);
"""
# A confirmation card, offered by the test once the page is open (#6112): the first over a session, the next with the
# page hidden
CARD = DRIVE.split("await step(\"session\")")[0] + r"""
await until(`!!document.querySelector('.ccard')`);
await step("card");
await ev(`document.querySelector('.ccard [data-answer="deny"]').click()`);
await until(`!document.querySelector('.ccard')`);
out.answered = await now();
await ev(`Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true })`);
await until(`!!document.querySelector('.ccard')`);
await step("hidden");
console.log(JSON.stringify(out));
process.exit(0);
"""
# the prefix's ev doesn't wait for a promise
DRIVE, CARD = (d.replace("returnByValue: true }", "returnByValue: true, awaitPromise: true }") for d in (DRIVE, CARD))


class Devices:
    """Every page is the iPhone's"""

    def __init__(self):
        self.n = 0

    def node(self, _addr):
        return {"device": "iphone"}

    def opened(self, _headers):
        self.n += 1
        return "iphone"

    def closed(self, _device):
        self.n -= 1

    def touched(self, _headers):
        pass

    def open(self, device):
        return self.n if device == "iphone" else 0


class FrontTest(base.ThreadTest):
    test_ipad = test_phone = None

    def seen(self, width, height):
        state = server.Handler.state
        # one for both tests: the first one's stream may close only in the second
        state.devices = state.devices or Devices()
        state.front = front.Front(state.cond, state.devices.open)
        over, told = threading.Event(), set()

        def asking():
            while not over.wait(0.3):
                for key in ("task:4101", "task:9"):
                    if state.front.shown({"iphone", "ipad"}, [key]) == {"iphone"}:
                        told.add(key)
        t = threading.Thread(target=asking, daemon=True)
        t.start()
        try:
            with mock.patch.object(base, "DRIVE", DRIVE):
                out = self.drive(width, height)
        finally:
            over.set()
            t.join(10)
        self.assertEqual(told, {"task:4101"})
        return out

    def check_views(self, out):
        session = ["session:" + out["id"]]
        self.assertEqual(out["home"], [])
        self.assertIn(session[0], out["session"])
        self.assertEqual(out["hidden"], [])
        self.assertEqual(out["settings"], [])
        self.assertEqual(out["touched"], out["session"])
        self.assertTrue(out["askId"])
        self.assertEqual(out["ask"], ["ask:" + out["askId"]])      # not the session's under it
        self.assertEqual(out["sheet"], [])
        self.assertEqual(out["closed"], out["session"])
        self.assertIn("task:4101", out["thread"])
        self.assertEqual(out["manager"], ["session:run-demo-pm"])

    def test_a_phone(self):
        out = self.seen(390, 844)
        self.check_views(out)
        self.assertEqual(out["task"], [])       # the note's pane: the conversation isn't on the screen

    def test_an_ipad(self):
        out = self.seen(1180, 820)
        self.check_views(out)
        self.assertIn("task:4101", out["task"])     # beside the note

    def test_a_card(self):
        """Not on the page when it is asked about, the answer waits for it; a hidden page says at once that it isn't"""
        state = server.Handler.state
        state.devices = state.devices or Devices()
        state.front = front.Front(state.cond, state.devices.open)
        told, ids = [], ["0123456789abcde1", "0123456789abcde2"]

        def notify(_payload, front, still):
            at = time.monotonic()
            told.append((front, state.front.shown({"iphone"}, front), time.monotonic() - at, still()))

        def offering():
            for cid, ready in zip(ids, (lambda: state.devices.n > 0, lambda: told and not state.cards.state()), strict=True):
                end = time.monotonic() + 30
                while not ready() and time.monotonic() < end:
                    time.sleep(0.1)
                time.sleep(1.5)         # the page has drawn the home, or been hidden
                state.cards.offer(dict(ask_demo.DEMO_CARD, id=cid))
        t = threading.Thread(target=offering, daemon=True)
        with mock.patch.object(base, "DRIVE", CARD), mock.patch.object(state.cards, "notify", notify):
            t.start()
            out = self.drive(390, 844)
            t.join(10)
        for cid in ids:
            state.cards.withdraw(cid)
        self.assertEqual(out["card"], ["card:" + ids[0]])       # not the session's under it
        self.assertEqual(out["answered"], ["session:" + out["id"]])
        self.assertEqual(out["hidden"], [])
        self.assertEqual([(f, s, w) for f, s, _took, w in told],
                         [(["card:" + ids[0]], {"iphone"}, True), (["card:" + ids[1]], set(), True)])
        self.assertLess(told[0][2], front.WAIT)
        self.assertLess(told[1][2], 1)


if __name__ == "__main__":
    unittest.main()
