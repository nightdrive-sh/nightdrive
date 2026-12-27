"""A view opened from another slides in over it, and Back slides it off again (#6135, web/viewcover.js). Before, a task
opened from a session's conversation, from Inbox or by a notification had the view before it slide off to the right, as
Back does, while its own came in from there; Today's faded away; and Back showed the view before it at once over what
was to slide. Here both views' places are measured in every frame, at a phone's size and an iPad's, in the demo's
server's page in a headless Chromium: going forward the one before never moves to the right and stays till it is
covered; going back it is under the other the whole way. Then the finger's swipe and the browser's own, and the
conversation read at the same place after each.

    .github/ci/check.py --test config/companion/lib/webviewcover_test.py
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from webhomescroll_test import CHROMIUM, DRIVE, NODE, free_port  # noqa: E402

LONG = "\n\n".join(f"Paragraph {i} of a long report." for i in range(30))
THREAD = [
    {"role": "user", "kind": "text", "text": "How is it?"},
    {"role": "assistant", "kind": "text", "text": f"Before it.\n\n{LONG}\n\nSee #4102 now.\n\n{LONG}"},
]
PHONE, IPAD = (390, 844), (1180, 820)

SCRIPT = r"""
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (what, f) => { for (let i = 0; i < 600; i++) { if (f()) return; await sleep(25); } throw new Error("never came: " + what + " after " + Object.keys(out)); };
  const $ = q => document.querySelector(q), out = {};
  const tell = (name, detail) => dispatchEvent(new CustomEvent("nightdrive:" + name, { detail, cancelable: true }));
  // Half as fast: frames enough to see on a busy machine
  const animate = Element.prototype.animate;
  Element.prototype.animate = function (...a) { const x = animate.apply(this, a); x.playbackRate = .5; return x; };
  const sliding = () => document.getAnimations().some(a => !(a instanceof CSSTransition) && !(a instanceof CSSAnimation));
  const rest = async () => { await sleep(150); await until("rest", () => !sliding() && !$(".swiping, .leaving, .covered, .vs-ghost")); };
  const VIEW = "body > .detail:not(.vs-ghost)", TASKS = ".left > section.tasks";
  const x = e => e?.isConnected && e.checkVisibility({ visibilityProperty: true }) && e.getClientRects().length ? Math.round(e.getBoundingClientRect().left) : null;
  // Every frame from run() to rest: where the view under is, where the one over is, and whether the home shows
  const watch = async (name, under, over, run, there) => {
    const f = [], z = e => e && parseInt(getComputedStyle(e).zIndex) || 0;
    let going = true;
    const look = () => { if (!going) return; const u = under(), o = over();
      f.push({ under: x(u), over: x(o), above: !u || !o || z(o) > z(u) || z(o) === z(u) && !!(u.compareDocumentPosition(o) & 4),
               moving: sliding(), home: x($("section.home")) !== null }); requestAnimationFrame(look); };
    look();
    run();
    await until(name, there);
    await rest();
    going = false;
    out[name] = f;
    return f;
  };
  const el = q => () => $(q);
  const TITLE = () => $(".tk-app.paged .tk-page .tp-title")?.textContent || "";
  const onTask = () => TITLE().includes("Mail: threads lose");
  const log = () => $(VIEW + ":not(.leaving) .log");
  const goHome = async () => { for (let i = 0; i < 30 && history.state; i++) { history.back(); await sleep(150); } await rest(); };
  const back = () => [...document.querySelectorAll(".tk-page .tp-back")].find(b => !b.closest(".vs-ghost")).click();
  const session = async () => {
    tell("open-session", { id: "run-demo" });
    await until("the conversation", () => log()?.querySelector(".tp-ref"));
    await rest();
    log().scrollTop += log().querySelector(".tp-ref").getBoundingClientRect().top - log().getBoundingClientRect().top - 90;
    await sleep(300);
    return Math.round(log().scrollTop);
  };
  const same = async (name, top) => { await rest(); await sleep(400); out[name] = { was: top, is: Math.round(log().scrollTop), open: document.querySelectorAll(VIEW).length }; };
  const wide = innerWidth > 700;
  await until("the home", () => $("section.home .tk-row") && $("section.home .td-row"));

  // A run's conversation over the home: its #N, and ←
  let top = await session(), was = $(VIEW);
  await watch("ref in", () => was, el(TASKS), () => log().querySelector(".tp-ref").click(), onTask);
  await watch("ref back", el(VIEW), el(TASKS), back, () => log()?.querySelector(".tp-ref"));
  await same("ref place", top);
  // ... and a finger from the edge: the conversation's picture is under Tasks as it goes
  log().querySelector(".tp-ref").click(); await until("the task", onTask); await rest();
  const box = $(TASKS), touch = (type, at) => { const t = new Touch({ identifier: 1, target: box, clientX: at, clientY: 500 });
    box.dispatchEvent(new TouchEvent(type, { bubbles: true, cancelable: true, touches: type === "touchend" ? [] : [t], changedTouches: [t] })); };
  touch("touchstart", 4);
  for (let i = 20; i <= box.clientWidth * .7; i += 40) { touch("touchmove", i); await new Promise(requestAnimationFrame); }
  const pic = $("body > .detail.vs-ghost");
  out.finger = { under: x(pic), over: x($(TASKS)), words: !!pic?.textContent.includes("Paragraph 3"), top: Math.round(pic?.querySelector(".log")?.scrollTop || 0), was: top };
  touch("touchend", box.clientWidth * .7);
  await until("the conversation", () => log()?.querySelector(".tp-ref"));
  await same("finger place", top);
  // ... and the browser's own swipe, which has slid it off already: nothing slides again
  log().querySelector(".tp-ref").click(); await until("the task", onTask); await rest();
  let swiped = 1;        // the step the browser took, not the page's own after it
  Object.defineProperty(PopStateEvent.prototype, "hasUAVisualTransition", { configurable: true, get: () => swiped-- > 0 });
  const seen = await watch("ua", el(VIEW), el(TASKS), () => history.back(), () => log()?.querySelector(".tp-ref"));
  out.ua = seen.filter(f => f.moving).length;
  await same("ua place", top);
  await goHome();
  out.home = { at: document.body.classList.contains("at-home"), views: document.querySelectorAll(".detail").length, x: x($("section.home")) };

  // The same over a task's page in Tasks: Tasks slides over the conversation whole, and stays under it after
  tell("open-task", { number: 4101 }); await until("a task", () => TITLE().includes("Release notes")); await rest();
  top = await session(); was = $(VIEW);
  await watch("over tasks in", () => was, el(TASKS), () => log().querySelector(".tp-ref").click(), onTask);
  await watch("over tasks back", el(VIEW), el(TASKS), back, () => log()?.querySelector(".tp-ref"));
  await same("over tasks place", top);
  out.under = TITLE();
  // A notification's session in the place of one open
  was = $(VIEW);
  await watch("session in", () => was, () => [...document.querySelectorAll(VIEW)].find(v => v !== was), () => tell("open-session", { id: "demo-deck" }), () => $(VIEW) !== was);
  await goHome();

  // Inbox's button
  $('.tile[data-app="inbox"]').click();
  await until("the messages", () => $(".irows [data-id]"));
  await rest();
  const button = () => [...document.querySelectorAll(".ibtn")].find(b => b.textContent.includes("#3187"));
  [...document.querySelectorAll(".irows [data-id]")].find(r => r.textContent.includes("#3187")).click();
  await until("its button", button);
  await rest();
  was = $(VIEW);
  await watch("inbox in", () => was, el(TASKS), () => button().click(), () => document.body.classList.contains("app-tasks"));
  out.inboxGone = !$(".detail");
  await goHome();
  // A task's notification tapped with Inbox open
  $('.tile[data-app="inbox"]').click(); await rest(); was = $(VIEW);
  await watch("notified in", () => was, el(TASKS), () => tell("open-task", { number: 4102 }), onTask);
  out.notifiedGone = !$(".detail");
  await goHome();

  // A row of Today, and back to it
  $('.tile[data-app="today"] .tile-title, .tile[data-app="today"]').click();
  await until("Today's tasks", () => $('.detail.today .tv-open[data-part="tasks"]')); await rest();
  was = $(VIEW);
  await watch("today in", () => was, el(TASKS), () => $('.detail.today .tv-open[data-part="tasks"]').click(), () => TITLE());
  await watch("today back", el(VIEW), el(TASKS), back, () => $(".detail.today:not(.leaving)"));
  out.today = { views: document.querySelectorAll(".detail").length, x: x($(VIEW)) };
  await goHome();

  // After review. By Inbox over Today: Today's picture is the one for the swipe back, not the message's
  const today = async () => { $('.tile[data-app="today"]').click(); await until("Today", () => $('.detail.today .tv-open[data-part="tasks"]')); await rest(); };
  await today();
  (await import("/inbox.js")).openInbox("20261120-101500-a3f1");
  await until("its button", button); await rest();
  button().click(); await until("Tasks", () => document.body.classList.contains("app-tasks")); await rest();
  const { overPicture } = await import("/home.js");
  out.over = overPicture()?.el?.className || "";
  await goHome();
  // Another row tapped while Tasks still slides off Today
  await today();
  $('.detail.today .tv-open[data-part="tasks"]').click(); await until("a task", TITLE); await rest();
  back(); await until("Today", () => $(".detail.today:not(.leaving)") && sliding()); await sleep(150);
  out.tapped = await watch("tapped in", el(".detail.today:not(.vs-ghost)"), el(TASKS), () => $('.detail.today .tv-open[data-part="tasks"]').click(), () => $(".detail.today.leaving") && TITLE());
  out.tappedPicture = overPicture()?.el?.className || "";
  await goHome();
  // By Sessions over Today, to a conversation there: Today goes under it, not off over it
  await today();
  const { openApp } = await import("/home.js");
  openApp("sessions"); await rest(); await session();
  log().querySelector(".tp-ref").click(); await until("the task", onTask); await rest();
  await watch("sessions back", el(VIEW + ":not(.today)"), el(TASKS), () => { back(); (function look() { const t = $(".detail.today:not(.vs-ghost)");
    if (t && x(t) > 20) out.todayOff = x(t); if (!out.looked) requestAnimationFrame(look); })(); }, () => log()?.querySelector(".tp-ref"));
  out.looked = true;
  await goHome();
  // A task's notification over what closes in more than one step: a recording, and a message's picture
  $('.tile[data-app="recorder"]').click(); await until("a recording", () => $(".detail.recorder [data-name], .detail.recorder [data-open], .detail.recorder .rc-row")); await rest();
  $(".detail.recorder [data-name], .detail.recorder [data-open], .detail.recorder .rc-row").click(); await until("it open", () => history.state?.rec); await rest();
  tell("open-task", { number: 4102 }); await until("the task", onTask); await rest();
  out.recorder = { views: document.querySelectorAll(".detail").length, steps: history.state?.app };
  await goHome();
  $('.tile[data-app="inbox"]').click(); await until("the messages", () => $(".irows [data-id]")); await rest();
  [...document.querySelectorAll(".irows [data-id]")].find(r => r.textContent.includes("#3187")).click(); await until("its button", button); await rest();
  await until("a picture", () => $(".imsg img")); $(".imsg img").click(); await until("the viewer", () => history.state?.lbox);
  tell("open-task", { number: 4102 }); await until("the task", onTask); await rest();
  out.viewer = { views: document.querySelectorAll(".detail").length, steps: history.state?.app };
  await goHome();

  // From Sessions in the column, a run's tile: its picture under Tasks
  $('.tile[data-app="sessions"]').click(); await rest();
  await watch("sessions in", () => $(".left > .covered:last-child"), el(TASKS), () => tell("open-task", { number: 4102 }), onTask);
  await goHome();
  // A row of the tile tapped before the tasks have come (the look kept from the last time): its page, not Tasks' first
  const { data } = await import("/taskdata.js"), row = $("section.home .tk-row");
  Object.assign(data, { loaded: false, tasks: [], version: "" });
  row.click(); await until("its page", TITLE); await rest();
  await goHome();
  out.end = { views: document.querySelectorAll(".detail").length, left: document.querySelectorAll(".swiping, .covered, .vs-ghost").length };
  return JSON.stringify(out);
"""


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class ViewCoverTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor() as pool:
            cls.seen = dict(zip((PHONE, IPAD), pool.map(lambda size: cls.drive(*size), (PHONE, IPAD))))

    @staticmethod
    def drive(width, height):
        state = server.State(True)
        log = state.sessions.log
        state.sessions.log = lambda sid, *a, **k: THREAD if sid == "run-demo" else log(sid, *a, **k)
        handler = type("Bound", (server.Handler,), {"state": state})
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        handler.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()
        cdp = free_port()
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                drive = os.path.join(tmp, "drive.mjs")
                with open(drive, "w") as f:
                    f.write(DRIVE.replace("width: 390, height: 600", f"width: {width}, height: {height}"))
                under = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run", "--touch-events=enabled",
                                          f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    p = subprocess.run([NODE, drive, str(handler.port), str(cdp), SCRIPT,
                                        "!!document.querySelector('[data-app=tasks]')"],
                                       capture_output=True, text=True, timeout=150)
                finally:
                    under.terminate()
                    under.wait(10)
        finally:
            httpd.shutdown()
            httpd.server_close()
        if p.returncode:
            raise AssertionError(p.stderr)
        return json.loads(json.loads(p.stdout.strip().splitlines()[-1]))

    def each(self, *names):
        return [(f"{name}, {size[0]} wide", seen[name]) for size, seen in self.seen.items() for name in names]

    def test_forward_the_one_before_stays_under(self):
        for at, frames in self.each("ref in", "over tasks in", "session in", "inbox in", "notified in", "today in", "sessions in"):
            places = [(f["under"], f["over"]) for f in frames]
            self.assertEqual([f for f in frames if f["under"] is not None and f["under"] > 20], [], f"{at}: it went to the right")
            moving = [f for f in frames if f["moving"]]
            self.assertGreater(len(moving), 3, (at, places))
            # both in sight, the new one on top, the old one on its way to the left, and no home behind them
            self.assertEqual([f for f in moving if f["under"] is None or f["over"] is None or not f["above"] or f["home"]], [], (at, places))
            self.assertLess(min(f["under"] for f in moving), -20, (at, places))
            over = [f["over"] for f in moving]
            self.assertEqual(over, sorted(over, reverse=True), at)           # from the right, all the way
            self.assertGreater(over[0], 200, at)

    def test_back_it_is_uncovered(self):
        for at, frames in self.each("ref back", "over tasks back", "today back", "sessions back"):
            places = [(f["under"], f["over"]) for f in frames]
            moving = [f for f in frames if f["moving"]]
            self.assertGreater(len(moving), 3, (at, places))
            self.assertEqual([f for f in moving if f["under"] is None or f["over"] is None or not f["above"] or f["home"]], [], (at, places))
            self.assertLess(moving[0]["under"], -20, (at, places))
            over = [f["over"] for f in moving]
            self.assertEqual(over, sorted(over), at)                          # off to the right
            self.assertGreater(over[-1], 200, at)

    def test_back_to_the_same_place(self):
        for at, s in self.each("ref place", "finger place", "ua place", "over tasks place"):
            self.assertGreater(s["was"], 100)
            self.assertAlmostEqual(s["is"], s["was"], delta=2, msg=at)
            self.assertEqual(s["open"], 1)
        for seen in self.seen.values():
            self.assertIn("Release notes", seen["under"])                 # Tasks as it was, under the conversation
            self.assertEqual(seen["ua"], 0)
            self.assertTrue(seen["home"]["at"])
            self.assertEqual(seen["home"]["views"], 0)

    def test_the_finger_uncovers_it(self):
        for at, s in self.each("finger"):
            self.assertTrue(s["words"], s)
            self.assertLess(s["under"], 0)
            self.assertGreater(s["over"], 200)
            self.assertAlmostEqual(s["top"], s["was"], delta=2, msg=at)

    def test_after_review(self):
        for size, seen in self.seen.items():
            self.assertIn("today", seen["over"], size)
            self.assertIn("today", seen["tappedPicture"], size)
            moving = [f for f in seen["tapped"] if f["moving"]][3:]         # the slide back it came into, then its own
            self.assertGreater(len(moving), 3, size)
            self.assertEqual([f for f in moving if f["under"] is None or f["home"]], [], size)
            self.assertNotIn("todayOff", seen, size)
            self.assertEqual(seen["recorder"], {"views": 0, "steps": "tasks"}, size)
            self.assertEqual(seen["viewer"], {"views": 0, "steps": "tasks"}, size)

    def test_nothing_is_left(self):
        for seen in self.seen.values():
            self.assertTrue(seen["inboxGone"] and seen["notifiedGone"])
            self.assertEqual(seen["today"]["views"], 1)
            self.assertEqual(seen["end"], {"views": 0, "left": 0})


if __name__ == "__main__":
    unittest.main()
