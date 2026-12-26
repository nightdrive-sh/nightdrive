"""The Today view on the page (#6026): the tile opens it with the desktop's parts in its order, side by side on an iPad; a
tap on each kind of row opens its own thing and Back comes back to where the view was; a light day, an empty one, and the
computer off. And with the real `tasks` and `today` on made-up tasks in a throwaway home: one marked done, one moved and
one moved back here are so in the desktop's Today.

The demo's server in a headless Chromium driven through DevTools; SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webtoday_test.py
"""
import datetime as dt
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
TMP = tempfile.TemporaryDirectory(prefix="webtoday-", ignore_cleanup_errors=True)
unittest.addModuleCleanup(TMP.cleanup)
HOME = Path(TMP.name)
# Tasks' folders before its library is imported: store.py reads them once
os.environ.update(HOME=TMP.name, NIGHTDRIVE_TASKS_DIR=str(HOME / "tasks"), XDG_STATE_HOME=str(HOME / "state"),
                  XDG_CONFIG_HOME=str(HOME / "config"), XDG_CACHE_HOME=str(HOME / "cache"))
sys.path.insert(0, str(HERE))
import server  # noqa: E402
import taskruns  # noqa: E402
import taskview  # noqa: E402
import todayview  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")
EMPTY = {"tasks": [], "needs": [], "quick": [], "suggestions": [], "sessions": [], "mail": {"total": 0, "threads": []},
         "inbox": {"unread": 0, "messages": []}}


class App(server.Handler):
    """The page as the iOS app serves it (protocol.md): its files always, the tasks and Inbox from the app's own copies, the
    rest of /api/ only while the computer is on. /test/<case> makes the day: full, light, empty, bare (no Today
    plugin), broken (Calendar's trouble), off"""
    case = "full"
    streams = []

    def _events(self, device=None):
        App.streams.append(self.connection)
        return super()._events(device)

    def do_GET(self):
        if self.path.startswith("/test/"):
            App.case = self.path.rsplit("/", 1)[1]
            while App.case == "off" and App.streams:        # the computer gone takes the page's stream with it
                try:
                    App.streams.pop().shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            return self._send(200, {})
        if App.case == "off" and self.path.startswith("/api/") and not self.path.startswith(("/api/tasks", "/api/inbox")):
            return self._send(503, {"error": "testbox isn't on"})
        return super().do_GET()

    def _send(self, code, body, *rest):
        path = self.path.partition("?")[0]
        if path == "/api/calendar/today" and App.case == "broken":
            code, body = 500, {"error": "no calendars"}
        if code == 200 and path == "/api/today":
            if App.case == "bare":
                body = {"installed": False}
            elif App.case in ("empty", "broken"):
                body = body | EMPTY
            elif App.case == "light":
                body = body | EMPTY | {"tasks": body["tasks"][:2], "mail": body["mail"] | {"total": 1, "threads": body["mail"]["threads"][:1]}}
        if code == 200 and path == "/api/calendar/today" and App.case in ("light", "empty"):
            body = body | {"events": [e for e in body["events"] if App.case == "light" and e["start"][:10] > body["from"]]}
        return super()._send(code, body, *rest)


# What every drive starts with. argv: the page's port, DevTools' port, width, height, shots folder or ""
LIB = r"""
import { writeFileSync } from "node:fs";
const [, , PORT, CDP, W, H, SHOTS] = process.argv;
let list = [];
for (let i = 0; i < 100 && !list.some(t => t.type === "page"); i++) {
  try { const j = await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json(); if (Array.isArray(j)) list = j; } catch { }
  await new Promise(r => setTimeout(r, 100));
}
if (!list.some(t => t.type === "page")) { console.error("no page from DevTools"); process.exit(2); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map(), out = { errors: [], never: [] };
process.on("SIGTERM", () => { console.error("too slow, so far: " + JSON.stringify(out)); process.exit(3); });
ws.onmessage = m => {
  const d = JSON.parse(m.data);
  if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); }
  if (d.method === "Runtime.exceptionThrown") out.errors.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
};
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async e => { const r = (await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result;
  if (r?.exceptionDetails) out.errors.push(e.slice(0, 80) + ": " + r.exceptionDetails.exception?.description); return r?.result?.value; };
// What didn't come ends the drive: the rest would only wait for it too
const never = async what => {
  out.never.push(what.slice(0, 200));
  out.at = await ev(`JSON.stringify([history.state, document.body.className, [...document.querySelectorAll(".detail")].map(d => d.className), document.querySelector(".toast")?.textContent])`);
  await shot("never");
  console.log(JSON.stringify(out));
  process.exit(0);
};
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return true; await sleep(100); }
  return never(e); };
const shot = async (name, whole = false) => {
  if (!SHOTS) return;
  if (whole) await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: 1900, deviceScaleFactor: 2, mobile: true });
  await sleep(400);
  writeFileSync(`${SHOTS}/${name}-${W}.png`, Buffer.from((await cmd("Page.captureScreenshot", { format: "png" })).result.data, "base64"));
  if (whole) await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 2, mobile: true });
};
// A real tap in the middle of what is seen there, so one covered by something else doesn't count
const tap = async s => {
  const at = JSON.parse(await ev(`(() => { const e = document.querySelector(${JSON.stringify(s)}); if (!e) return "null"; e.scrollIntoView({ block: "center" });
    const r = e.getBoundingClientRect(); return JSON.stringify([r.left + r.width / 2, r.top + r.height / 2]); })()`) || "null");
  if (!at) return never("tap " + s);
  for (const type of ["mousePressed", "mouseReleased"]) await cmd("Input.dispatchMouseEvent", { type, x: at[0], y: at[1], button: "left", clickCount: 1 });
  return true;
};
const text = s => ev(`document.querySelector(${JSON.stringify(s)})?.textContent.replace(/\\s+/g, " ").trim() || ""`);
const settle = () => ev(`new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))`);
const back = () => ev(`history.back()`);
// Each change's own toast, or Undo would be the one's before it
const told = w => until(`(document.querySelector(".toast.with-act")?.textContent || "").includes(${JSON.stringify(w)})`);
const V = ".detail.today:not(.leaving)", card = k => `${V} [data-card="${k}"]`;
const open = `!!document.querySelector("${V}")`;
const day = async kind => {
  await fetch(`http://127.0.0.1:${PORT}/test/${kind}`);
  await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
  await until(`!!document.querySelector('[data-tile="today"] .tile-body > *')`);
  await sleep(500);
};
const cards = async () => await settle() && ev(`[...document.querySelectorAll('${V} .tv-card')].map(c => { const r = c.getBoundingClientRect(); return {
  key: c.dataset.card, name: c.querySelector("h3")?.textContent, count: c.querySelector(".tv-count")?.textContent || "", rows: c.querySelectorAll(".tv-row, .td-row").length,
  more: [...c.querySelectorAll(".tv-more, .tv-note")].map(m => m.textContent.trim()), left: Math.round(r.left), wide: c.scrollWidth > c.clientWidth + 1 }; })`);
// A row by its words, and what in it is tapped
const row = async (part, w, what) => {
  const i = await ev(`[...document.querySelectorAll('${card(part)} .tv-row')].findIndex(r => r.textContent.includes(${JSON.stringify(w)}))`);
  return `${card(part)} .tv-row:nth-child(${i + 1}) ${what}`;
};
for (const d of ["Runtime", "Page"]) await cmd(d + ".enable");
await cmd("Emulation.setScrollbarsHidden", { hidden: true });
await cmd("Emulation.setFocusEmulationEnabled", { enabled: true });
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 2, mobile: true });
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
"""
END = "\nconsole.log(JSON.stringify(out));\nprocess.exit(0);\n"

FULL = LIB + r"""
await day("full");
await shot("home");
await tap('[data-tile="today"] .tile-title');
out.open = await until(open);
await until(`!!document.querySelector('${card("mail")}')`);
out.title = await text(V + " .af-head");
out.cards = await cards();
out.side = await ev(`[...document.querySelectorAll("${V} .af-rows .af-row span")].filter(x => !x.className).map(x => x.textContent)`);
out.mail = await ev(`document.querySelectorAll('${card("mail")} .tv-rows :is(button, a, [role="button"])').length`);
out.mailWords = await text(card("mail") + " .tv-row");
out.joins = await ev(`document.querySelectorAll('${card("events")} a.td-join').length`);
await shot("full");
await shot("full-whole", true);

// An event: its sheet over the view
await tap(card("events") + ' .td-row[data-i="2"] .td-title');
await until(`!!document.querySelector(".td-sheet .td-s-title")`);
out.event = await text(".td-sheet .td-s-title");
await shot("event");
await ev(`document.querySelector(".td-sheet .close").click()`);
await until(`!document.querySelector(".td-sheet")`);

// A task in Tasks, and Back to where the view was
const page = `document.querySelector(".tk-page:not([hidden])")?.textContent || ""`;
const visit = async (part, title, name, words = title) => {
  const at = await row(part, title, ".tv-open");
  const top = await ev(`(document.querySelector('${at}').scrollIntoView({ block: "center" }), document.querySelector("${V} .tv-list").scrollTop)`);
  await tap(at);
  await until(`!document.querySelector(".detail.today") && (${page}).includes(${JSON.stringify(words)})`);
  if (part === "tasks") await shot("task");
  out[name] = (await ev(page)).includes(words);
  if (name === "suggest") await ev(`[...document.querySelectorAll(".tk-page:not([hidden]) button")].find(b => /Today|Back/.test(b.getAttribute("aria-label") + b.textContent)).click()`);
  else await back();
  out[name + "Back"] = await until(open) && await until(`Math.abs(document.querySelector("${V} .tv-list").scrollTop - ${top}) < 3`);
};
await visit("tasks", "Release notes", "task");
await visit("needs", "Which garage", "needs");
await visit("quick", "Restart Quickshell", "step", "The Hub's merge cases");
await visit("suggest", "Return the library books", "suggest");

// A message, a session: over the view
await tap(card("inbox") + " .tv-open");
await until(`/have a look/.test(document.querySelector(".detail.inbox")?.textContent || "")`);
out.message = await text(".detail.inbox .imsg");
await shot("message");
await back();
await until(`!document.querySelector(".detail.inbox:not(.leaving)")`);
out.inboxBack = await ev(open);
out.read = await until(`document.querySelector('${card("inbox")} .tv-count').textContent === "1"`);
// … and unread again elsewhere: news
await ev(`fetch("/api/inbox").then(r => r.json()).then(a => fetch("/api/inbox/" + a.messages.find(m => /have a look/.test(m.title)).id + "/unread",
  { method: "POST", headers: { "Content-Type": "application/json", "X-Companion": "1" }, body: "{}" }))`);
out.news = await until(`document.querySelector('${card("inbox")} .tv-count').textContent === "2"`, 12000);
const named = await text(card("sessions") + " .tv-open b");
await tap(card("sessions") + " .tv-open");
out.session = await until(`(document.querySelector(".detail:not(.today):not(.inbox)")?.textContent || "").includes(${JSON.stringify(named)})`);
await back();
await until(`!document.querySelector(".detail:not(.today)")`);
out.sessionBack = await ev(open);

// A part whole, with tomorrow's events; Back is Overview
await tap(card("events") + " .tv-more");
await until(`/Tomorrow/.test(document.querySelector("${V} .tv-card.whole")?.textContent || "")`);
out.tomorrow = await ev(`document.querySelectorAll("${V} .tv-card.whole .td-sec + .tv-rows .td-row").length`);
await back();
out.overview = await until(`!!document.querySelector('${card("tasks")}')`);
// … also from a task opened in a part: the part as it was, Overview under it
await tap(card("tasks") + " .tv-more");
await until(`document.querySelectorAll("${V} .tv-card.whole .tv-row").length === 7`);
await tap(V + ' .tv-card.whole .tv-open[data-i="6"]');
await until(`!document.querySelector(".detail.today")`);
await back();
out.partBack = await until(`!!document.querySelector("${V} .af-app.deep") && document.querySelectorAll("${V} .tv-card.whole .tv-row").length === 7`);
await back();
out.partOver = await until(`!!document.querySelector('${card("tasks")}') && !document.querySelector("${V} .af-app.deep")`);

// Done, undone; moved, moved back; a suggestion put on today
const has = (part, w) => `[...document.querySelectorAll('${card(part)} .tv-row')].some(r => r.textContent.includes(${JSON.stringify(w)}))`;
const total = () => text(card("tasks") + " .tv-count");
const undo = async () => await until(`!!document.querySelector(".toast .toast-act")`) && ev(`document.querySelector(".toast .toast-act").click()`);
await tap(await row("tasks", "Buy coffee", ".tk-tick"));
out.done = await until(`!${has("tasks", "Buy coffee")}`) && await total();
await until(`/is done/.test(document.querySelector(".toast")?.textContent || "")`);
await shot("done");
await undo();
out.undone = await until(has("tasks", "Buy coffee")) && await total();
await tap(await row("tasks", "Buy coffee", ".tv-act"));
await until(`!!document.querySelector(".tv-days")`);
out.days = await ev(`[...document.querySelectorAll(".tv-days span:last-of-type")].map(x => x.textContent.trim())`);
await shot("move");
await ev(`document.querySelector('.tv-days [data-day="0"]').click()`);
out.moved = await until(`!${has("tasks", "Buy coffee")} && !!document.querySelector(".toast .toast-act")`) && await text(".toast");
await undo();
out.unmoved = await until(has("tasks", "Buy coffee"));
await tap(await row("suggest", "library books", ".tv-put"));
out.put = await until(`!${has("suggest", "library books")} && Number(document.querySelector('${card("tasks")} .tv-count').textContent) === 8`);
await undo();
out.unput = await until(has("suggest", "library books"));
await back();
out.left = await until(`!document.querySelector(".detail.today")`);
out.tileEvent = await tap('[data-tile="today"] .td-row .td-title') && await until(`!!document.querySelector(".td-sheet")`);
out.tileEventView = await ev(open);
""" + END

DAYS = LIB + r"""
const seen = async (name, ready) => {
  await tap('[data-tile="today"] .tile-title');
  await until(open);
  await until(ready);
  const all = { tile: await text('[data-tile="today"] .tile-body'), cards: await cards(), words: await text(V + " .tv-list") };
  await shot(name);
  return all;
};
for (const kind of ["light", "empty", "bare"]) {
  await day(kind);
  await until(kind === "light" ? `/unread/.test(document.querySelector('[data-tile="today"]').textContent)` : kind === "empty"
    ? `/Nothing today/.test(document.querySelector('[data-tile="today"]').textContent)` : `!!document.querySelector('[data-tile="today"] .td-row')`);
  if (kind === "light") await shot("light-home");
  out[kind] = await seen(kind, `document.querySelectorAll("${V} .tv-card, ${V} .tv-clear").length > 0 && !/Reading/.test(document.querySelector("${V}").textContent)`);
}
// Calendar doesn't answer: said, not taken for a day with nothing
await day("broken");
out.broken = await seen("broken", `/no calendars/.test(document.querySelector('${V}').textContent)`);
// The computer goes off with the view open, and comes back
await day("full");
out.on = await seen("on", `!!document.querySelector('${card("mail")}')`);
await fetch(`http://127.0.0.1:${PORT}/test/off`);
await until(`document.body.classList.contains("machine-off")`, 40000);
await until(`!!document.querySelector("${V} .tv-card.old")`);
out.off = { cards: await cards(), words: await text(V + " .tv-list") };
await shot("off");
await shot("off-whole", true);
await tap(await row("tasks", "Buy coffee", ".tk-tick"));
out.offDone = await until(`!/Buy coffee/.test(document.querySelector('${card("tasks")}').textContent)`);
await fetch(`http://127.0.0.1:${PORT}/test/full`);
out.again = await until(`!!document.querySelector('${card("mail")}') && !document.querySelector("${V} .tv-card.old")`, 40000);
""" + END

DESK = LIB + r"""
await day("full");
await tap('[data-tile="today"] .tile-title');
await until(`document.querySelectorAll('${card("tasks")} .tv-row').length === 2 && !!document.querySelector('${card("needs")} .tv-row')`);
await tap(await row("tasks", "Paint", ".tk-tick"));
await until(`!/Paint/.test(document.querySelector('${card("tasks")}').textContent)`);
await told("is done");
await tap(await row("tasks", "Water", ".tv-act"));
await until(`!!document.querySelector(".tv-days")`);
await ev(`document.querySelector('.tv-days [data-day="0"]').click()`);
await until(`!/Water/.test(document.querySelector('${card("tasks")}')?.textContent || "")`);
await told("moved to tomorrow");
await tap(await row("needs", "Post", ".tk-tick"));
await until(`document.querySelector(".sheet .yes")?.textContent === "Done anyway"`);
await ev(`document.querySelector(".sheet .yes").click()`);
await until(`!document.querySelector('${card("needs")}')`);
await told("is done");
await ev(`document.querySelector(".toast .toast-act").click()`);
await until(`/Post/.test(document.querySelector('${card("needs")}')?.textContent || "")`);
await sleep(2500);
out.rows = await ev(`document.querySelectorAll('${card("needs")} .tv-row').length`);
""" + END

NAMES = ["Calendar", "Tasks", "Needs you", "Quick tasks", "Claude suggests", "Mail", "Inbox", "Sessions"]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class TodayPageTest(unittest.TestCase):
    maxDiff = None

    def serve(self, state):
        App.state, App.case = state, "full"
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), App)
        httpd.daemon_threads = True
        App.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        threading.Thread(target=state.loop, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)

    def drive(self, script, width, height):
        shots = os.environ.get("SHOTS", "")
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
            path = Path(prof) / "drive.mjs"
            path.write_text(script)
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                        f"--user-data-dir={prof}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                p = subprocess.Popen([NODE, str(path), str(App.port), str(cdp), str(width), str(height), shots],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                stop = threading.Timer(120, p.terminate)
                stop.start()
                said, err = p.communicate()
                stop.cancel()
            finally:
                browser.terminate()
                browser.wait(10)
        self.assertEqual(p.returncode, 0, err)
        out = json.loads(said.strip().splitlines()[-1])
        self.assertEqual((out["errors"], out["never"]), ([], []), json.dumps(out, indent=1))
        return out

    def full(self, width, height):
        self.serve(server.State(True))
        out = self.drive(FULL, width, height)
        by = {c["key"]: c for c in out["cards"]}
        self.assertEqual([c["name"] for c in out["cards"]], NAMES)
        self.assertEqual(out["side"], ["Overview", *NAMES])
        self.assertFalse([c["key"] for c in out["cards"] if c["wide"]])
        self.assertEqual((by["tasks"]["count"], by["tasks"]["rows"], by["tasks"]["more"]), ("7", 5, ["Show all 7"]))
        self.assertEqual((by["mail"]["count"], by["mail"]["more"]), ("5", ["2 more in Mail, on the computer"]))
        self.assertIn("Tomorrow: 2 events", by["events"]["more"])
        self.assertEqual((out["mail"], out["mailWords"][:25]), (0, "The offer for the kitchen"))       # no link
        for k in ("task", "needs", "step", "suggest"):
            self.assertTrue(out[k] and out[k + "Back"], k)
        self.assertIn("have a look", out["message"])
        for k in ("read", "news", "partBack", "partOver", "session", "sessionBack", "inboxBack", "overview", "undone", "unmoved", "put", "unput", "left", "tileEvent"):
            self.assertTrue(out[k], k)
        self.assertEqual((out["tomorrow"], out["done"], out["undone"]), (2, "6", "7"))
        self.assertEqual(out["days"], ["Tomorrow", "Next Monday", "In a week", "No due"])
        self.assertIn("moved to tomorrow", out["moved"])
        self.assertFalse(out["tileEventView"])
        return out

    def test_phone(self):
        out = self.full(440, 956)
        self.assertEqual(len({c["left"] for c in out["cards"]}), 1)

    def test_ipad(self):
        out = self.full(1180, 820)
        self.assertEqual(len({c["left"] for c in out["cards"]}), 2)

    def days(self, width, height):
        self.serve(server.State(True))
        out = self.drive(DAYS, width, height)
        keys = {k: [c["key"] for c in out[k]["cards"]] for k in ("light", "empty", "bare", "off")}
        self.assertIn("2 tasks · 1 unread", out["light"]["tile"])
        self.assertEqual(keys["light"], ["events", "tasks", "mail"])
        self.assertIn("Nothing today", out["empty"]["tile"])
        self.assertEqual(keys["empty"], [])
        self.assertIn("A clear day", out["empty"]["words"])
        self.assertEqual(out["broken"]["cards"][0]["more"], ["Couldn't read it: no calendars"])
        self.assertNotIn("clear day", out["broken"]["words"])
        # Without the Today plugin: what the page has itself, by the same rules
        own = ["events", "tasks", "needs", "quick", "inbox", "sessions"]
        self.assertEqual(keys["bare"], own)
        self.assertEqual([c["count"] for c in out["bare"]["cards"]], [c["count"] for c in out["on"]["cards"] if c["key"] in own])
        # Off: the app's own copies with their time, and one line for the rest
        self.assertEqual(keys["off"], ["events", "tasks", "needs", "inbox"])
        self.assertEqual(out["off"]["words"].count("As it was at"), 4)
        self.assertRegex(out["off"]["words"], r"\w+ is off\. Quick tasks, Mail and Sessions show once it is on\.")
        self.assertNotIn("kitchen", out["off"]["words"])
        self.assertTrue(out["offDone"] and out["again"])

    def test_days_phone(self):
        self.days(390, 844)

    def test_days_ipad(self):
        self.days(1180, 820)

    def test_reaches_the_desktop(self):
        """The page's changes through the real `tasks`, seen by the real `today show`"""
        tasks = REPO / "plugins/tasks/bin/tasks"
        local = HOME / ".local/bin"
        local.mkdir(parents=True, exist_ok=True)
        (local / "tasks").symlink_to(tasks)
        plugins = HOME / "plugins"
        plugins.write_text("tasks\ntoday\n")
        for patch in (mock.patch.dict(os.environ, PATH=f"{local}:/usr/bin:/bin"), mock.patch.object(taskruns, "TASKS", str(tasks))):
            patch.start()
            self.addCleanup(patch.stop)
        for title in ("Paint the fence", "Water the plants", "Post the letter"):
            subprocess.run([tasks, "add", title, "--due", "today"], check=True, capture_output=True, stdin=subprocess.DEVNULL)
        # Its Done adds the next one and takes away what it waits for: Undo is to put both back
        subprocess.run([tasks, "edit", "3", "--waiting", "Which stamp?", "--repeat", "weekly"], check=True, capture_output=True, stdin=subprocess.DEVNULL)
        state = server.State(True)
        state.tasks, state.taskview, state.todayview = taskruns, taskview.Computer(), todayview.Computer(plugins)
        self.serve(state)
        self.assertEqual(self.drive(DESK, 440, 956)["rows"], 1)
        review = json.loads(subprocess.run([todayview.TODAY, "show", "--json"], check=True, capture_output=True, text=True).stdout)
        self.assertEqual((review["tasks"], [(t["title"], t["why"]) for t in review["needs"]]), ([], [("Post the letter", "Which stamp?")]))
        self.assertEqual(len(state.taskview.read()["tasks"]), 3, "the repeat's next one went with the Undo")
        kept = {t["title"]: t for t in state.taskview.read()["tasks"]}
        tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
        self.assertTrue(kept["Paint the fence"]["done"])
        self.assertEqual((kept["Water the plants"]["due"], kept["Post the letter"]["done"]), (tomorrow, False))


if __name__ == "__main__":
    unittest.main()
