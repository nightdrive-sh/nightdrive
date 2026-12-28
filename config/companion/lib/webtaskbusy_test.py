"""A task's Land, Done, Accept plan and Later in Companion, pressed (#6199, web/taskbusy.js, busypill.js): the button turns,
says what came of it and gives way to the new state, never an ordinary button in between, with a slow answer, a slow look
after it and a look that still has the old state. Refused, or with no answer, it is itself again. On a task's page, a list's
row, a run's view and an Inbox message, at a phone's and an iPad's size, on the demo: nothing is landed anywhere.

    .github/ci/check.py --test config/companion/lib/webtaskbusy_test.py

Pictures of the states: TASKBUSY_SHOTS=FOLDER (one the test may write in, under /tmp) before it.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webnewtask_test as base  # noqa: E402  (a module, so its own tests aren't run again from here)

SHOTS = os.environ.get("TASKBUSY_SHOTS") or "-"

START = base.DRIVE[:base.DRIVE.index("const out = {};")] + r"""
import { writeFileSync } from "node:fs";
const out = {};
const shot = async name => {
  if (TITLE === "-") return;
  const r = await cmd("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${TITLE}/${name}-${W}.png`, Buffer.from(r.result.data, "base64"));
};
const need = async (e, what = e) => { if (!await until(e, 15000)) { console.error("never: " + what + " " + JSON.stringify(out)); process.exit(4); } };
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 2, mobile: +W < 700 });
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await need(`!!document.querySelector("html.ready .tile[data-app=tasks] .tk-row")`);
// slow: how long a change's answer and a look take; no: a change is refused, "hang" gets none; stale: looks that still
// have what they had before the press; a message's Land, which the demo has none of
await ev(`(real => {
  const wait = ms => new Promise(r => setTimeout(r, ms)), json = (v, status = 200) => new Response(JSON.stringify(v), { status });
  Object.assign(window, { timeouts: AbortSignal.timeout, slow: 0, no: "", stale: 0, had: {}, landed: 0, pressed: [] });
  window.fetch = async (u, o) => {
    u = String(u);
    const path = u.split("?")[0], act = /^\\/api\\/tasks\\/(edit|\\d+\\/(land|accept|later|done|undone))$/.test(path);
    if (act) {
      pressed.push(path);
      if (no === "hang") return new Promise((_, bad) => o.signal.addEventListener("abort", () => bad(o.signal.reason)));
      await wait(slow);
      if (no === "reason") return json({ landed: false, reason: "Nothing to land" });
      return no ? json({ error: "Tasks said no" }, 400) : real(u, o);
    }
    if (path === "/api/tasks" || path === "/api/tasks/live") {
      if (stale > 0 && had[path]) { stale--; await wait(slow); return json(had[path]); }
      const got = await real(path, o).then(r => r.json());
      had[path] = got;
      await wait(slow);
      return json(got);
    }
    if (path.endsWith("/press")) {
      const b = JSON.parse(o.body);
      if (no === "hang") return new Promise((_, bad) => o.signal.addEventListener("abort", () => bad(o.signal.reason)));
      await wait(slow);
      if (!b.yes) return json({ ask: true, base: "dev", commits: ["One", "Two"] });
      return no ? json({ landed: false, reason: "Nothing to land" }) : json({ landed: true, base: "dev" });
    }
    const got = await real(u, o);
    if (!path.startsWith("/api/inbox/2026") || o?.method === "POST") return got;
    return json({ ...await got.json(), actions: [{ kind: "land", label: "Land in dev", task: 4104 }] });
  };
})(window.fetch), 0`);
// What a button is at every change of the page, each once: its state and its words
await ev(`window.watch = (q, all = false) => {
  window.eye?.disconnect(); window.seen = [];
  const look = () => {
    const e = [...document.querySelectorAll(q)].find(e => !e.closest(".vs-ghost") && e.checkVisibility());
    const now = !e ? "gone" : (["busy", "did"].find(c => e.classList.contains(c)) || (e.disabled ? "off" : "plain")) + " " + e.textContent.replace(/\\p{Co}/gu, "").trim();
    if (seen.at(-1) !== now) seen.push(now);
  };
  look();
  (window.eye = new MutationObserver(look)).observe(document.body, { childList: true, subtree: true, attributes: true });
}, 0`);
const watch = s => ev(`watch(${JSON.stringify(s)}), 0`), saw = () => ev("seen"), set = o => ev(`Object.assign(window, ${JSON.stringify(o)}), 0`);
const is = s => need(`seen.at(-1) === ${JSON.stringify(s)}`, s);
const has = s => need(`seen.some(x => x.startsWith(${JSON.stringify(s)}))`, s);
const open = async (n, b) => {
  await ev(`dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: ${n} }, cancelable: true })), 0`);
  await need(`!!document.querySelector(".tk-page ${b}:not(.off)") && !!document.querySelector(".tk-page .tp-title")`, `#${n} ${b}`);
  await sleep(400);
};
const PAGE = ".tk-page ";
const others = () => ev(`[...document.querySelectorAll(".tk-page .tp-btns :is(.tp-later, .tp-done)")].map(b => b.disabled)`);

"""

END = r"""
console.log(JSON.stringify(out));
process.exit(0);
"""

# What only the computer does, on a task's page
PAGE = START + r"""
// Land: refused, not landed, no answer in time, then through with a look after it that still has the branch
await open(4104, ".tp-land");
await shot("1-before");
for (const how of ["refused", "reason", "hang"]) {
  await set({ no: how, slow: 200 });
  if (how === "hang") await ev(`AbortSignal.timeout = () => timeouts.call(AbortSignal, 400), 0`);
  await watch(PAGE + ".tp-land"); await click(PAGE + ".tp-land");
  await has("busy"); await need(`seen.length === 3`, how); out[how] = await saw();
  out[how + "Said"] = await ev(`document.querySelector(".toast").textContent`);
}
await ev(`AbortSignal.timeout = timeouts, 0`);
await sleep(700);
await set({ no: "", slow: 700, stale: 3, pressed: [] });
await watch(PAGE + ".tp-land"); await click(PAGE + ".tp-land"); await has("busy");
out.others = await others(); await click(PAGE + ".tp-land"); await shot("2-landing");
await has("did"); await sleep(150); await shot("3-landed"); await is("gone"); await sleep(2500);
out.land = await saw(); out.once = await ev("pressed.length"); out.after = await others(); await shot("4-after");
await set({ slow: 300 });
await open(4108, ".tp-later");
await set({ stale: 4, slow: 500 });
const due = () => ev(`document.querySelector(".tk-page .tp-due").textContent`), before = await due();
await watch(PAGE + ".tp-later"); await click(PAGE + ".tp-later"); await has("did"); await is("plain Later"); out.later = await saw(); out.due = [before, await due()];
// Accept plan, in Done's place
await open(4107, ".tp-accept");
await set({ slow: 700, stale: 2 });
await watch(PAGE + ".tp-accept"); await click(PAGE + ".tp-accept"); await is("gone"); await sleep(1500); out.accept = await saw();
""" + END

# Done, everywhere it is, and a message's Land
DONE = START + r"""
// Done on the page: refused, no answer, then through
await open(4113, ".tp-done");
await set({ no: "refused", slow: 200, stale: 0 });
await watch(PAGE + ".tp-done"); await click(PAGE + ".tp-done"); await need(`seen.length === 3`, "Done refused"); out.doneRefused = await saw();
await set({ no: "hang" });
await ev(`AbortSignal.timeout = () => timeouts.call(AbortSignal, 400), 0`);
await watch(PAGE + ".tp-done"); await click(PAGE + ".tp-done"); await need(`seen.length === 3`, "Done hung"); out.doneHang = await saw();
await ev(`AbortSignal.timeout = timeouts, 0`);
await set({ no: "", slow: 700, stale: 2 });
await watch(PAGE + ".tp-done"); await click(PAGE + ".tp-done"); await has("busy"); await shot("5-done");
// A look under way meanwhile, with the task as it was
await ev(`document.dispatchEvent(new Event("visibilitychange")), 0`);
await has("did"); await sleep(2000); out.done = await saw();
// A row's Done in its list, its branch landed (in the demo) before
await set({ slow: 0, stale: 0 });
await ev(`fetch("/api/tasks/4104/land", { method: "POST", body: "{}", headers: { "Content-Type": "application/json", "X-Companion": "1" } }).then(r => r.status)`);
await ev(`dispatchEvent(new CustomEvent("nightdrive:tasks-view", { detail: { view: "needs", from: "x" } })), 0`);
const ROW = `.af-list .tk-row[data-uid="${await ev(`fetch("/api/tasks").then(r => r.json()).then(j => j.tasks.find(t => t.number === 4104).uid)`)}"]`;
await need(`!!document.querySelector(${JSON.stringify(ROW + " .tk-done")})`, "the row's Done"); await sleep(400);
await set({ no: "refused", slow: 300 });
await watch(ROW + " .tk-done"); await click(ROW + " .tk-done"); await need(`seen.length === 3`, "row refused"); out.rowRefused = await saw();
await set({ no: "", slow: 700, stale: 2 });
await watch(ROW + " .tk-done"); await click(ROW + " .tk-done"); await has("busy"); await shot("6-row");
await ev(`document.dispatchEvent(new Event("visibilitychange")), 0`);
await has("did");
// A tap on its words, sent on by WebKit to what is around the button, opens nothing again
out.sent = await ev("pressed.length");
await ev(`document.querySelector(${JSON.stringify(ROW + " .tk-done span")}).dispatchEvent(new MouseEvent("click", { bubbles: true })), 0`);
await is("gone"); await sleep(1500); out.row = await saw(); out.sentAfter = await ev("pressed.length");
// A run's own view: its Done, drawn again by the sessions' state meanwhile
await set({ slow: 0, stale: 0 });
await ev(`dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id: "run-demo" }, cancelable: true })), 0`);
const RUN = ".dhead [data-task-done]";
await need(`!!document.querySelector("${RUN}")`, "the run's Done"); await sleep(400);
await set({ no: "refused", slow: 300 });
await watch(RUN); await click(RUN); await need(`seen.length === 3`, "run refused"); out.runRefused = await saw();
await set({ no: "", slow: 2500 });
await watch(RUN); await click(RUN); await is("plain Not done"); out.run = await saw();
await click(".dhead [data-back]"); await sleep(600);
// An Inbox message's Land: its commits first, then the landing, and Landed stays
await ev(`import("/inbox.js").then(m => m.openInbox("20261120-101500-a3f1")), 0`);
const BOX = ".ibuttons .ibtn[data-btn='0'], .ibuttons .ibtn:is(.busy, .did)";
await need(`!!document.querySelector(".ibuttons .ibtn[data-btn='0']")`, "the message's Land"); await sleep(400);
await set({ slow: 500, no: "refused" });
await watch(BOX); await click(".ibuttons .ibtn[data-btn='0']"); await need(`!!document.querySelector(".sheet .yes")`);
await click(".sheet .yes"); await has("busy Landing"); await is("plain Land in dev"); out.boxRefused = await saw();
out.boxSaid = await ev(`document.querySelector(".toast").textContent`);
await set({ no: "hang" }); await ev(`AbortSignal.timeout = () => timeouts.call(AbortSignal, 400), 0`);
await watch(BOX); await click(".ibuttons .ibtn[data-btn='0']"); await need(`seen.length === 3`, "the message's Land hung"); out.boxHang = await saw();
await ev(`AbortSignal.timeout = timeouts, 0`);
await set({ no: "" });
await click(".ibuttons .ibtn[data-btn='0']"); await need(`!!document.querySelector(".sheet .yes")`);
await watch(BOX); await click(".sheet .yes"); await has("busy Landing"); await shot("7-inbox"); await is("plain Landed in dev"); out.box = await saw();
""" + END


class TaskBusyTest(base.NewTaskSheetTest):
    test_phone = test_ipad = None       # the sheet's own

    def page(self, width, height):
        s, land = self.drive(width, height, PAGE, SHOTS), "plain Land"
        for how in ("refused", "reason", "hang"):
            self.assertEqual(s[how], [land, "busy Landing…", land], how)
        self.assertEqual((s["refusedSaid"], s["reasonSaid"], s["hangSaid"]),
                         ("Tasks said no", "Nothing to land", "No answer from the computer"))
        self.assertEqual(s["land"], [land, "busy Landing…", "did Landed", "gone"])
        self.assertEqual((s["others"], s["once"], s["after"]), ([True, True], 1, [False, False]))
        self.assertEqual(s["later"], ["plain Later", "busy Moving…", "did Moved", "plain Later"])
        self.assertNotEqual(*s["due"])                        # an ordinary button only once the new due shows
        self.assertEqual(s["accept"], ["plain Accept plan", "busy Accepting…", "did Accepted", "gone"])

    def done(self, width, height):
        s, no = self.drive(width, height, DONE, SHOTS), ["plain Done", "busy Saving…", "plain Done"]
        for how in ("doneRefused", "doneHang", "rowRefused", "runRefused"):
            self.assertEqual(s[how], no, how)
        self.assertEqual(s["done"], ["plain Done", "busy Saving…", "did Done", "gone"])         # the page has gone back
        self.assertEqual(s["row"], ["plain Done", "busy Saving…", "did Done", "gone"])
        self.assertEqual(s["sent"], s["sentAfter"])
        self.assertEqual((s["boxSaid"], s["boxHang"]),
                         ("Nothing to land", ["plain Land in dev", "busy Checking…", "plain Land in dev"]))
        self.assertEqual(s["run"], ["plain Done", "busy Saving…", "did Done", "plain Not done"])
        self.assertEqual(s["boxRefused"][-2:], ["busy Landing…", "plain Land in dev"])
        self.assertEqual(s["box"], ["plain Land in dev", "busy Landing…", "plain Landed in dev"])

    def test_page_phone(self):
        self.page(390, 844)

    def test_page_ipad(self):
        self.page(1180, 820)

    def test_done_phone(self):
        self.done(390, 844)

    def test_done_ipad(self):
        self.done(1180, 820)


if __name__ == "__main__":
    unittest.main()
