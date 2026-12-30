"""A task's #N in a conversation is a link to the task, as in the desktop's Tasks (#6058): what is one and what isn't
(code, an address, a colour, a word's end), by the rule the desktop's thread and notes read (kit/TaskNumber.js); in a
headless Chromium at a phone's and an iPad's width a tap opens the task and Back comes to the same place in the
conversation, from a project manager's page, a task's and a run's session view. REFS_SHOTS=DIR keeps pictures.

    .github/ci/check.py --test config/companion/lib/webtaskrefs_test.py
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer

LIB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LIB)
import server  # noqa: E402
import sharedjs  # noqa: E402
import taskruns  # noqa: E402

CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)
NODE = shutil.which("node")
WEB = os.path.join(os.path.dirname(LIB), "web")
STUBS = {
    "api.js": 'export const esc = s => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")'
              '.replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/\'/g, "&#39;");',
    "copy.js": "export const copyButton = () => '';",
    "keepselection.js": "export const selecting = () => false;",
    "package.json": '{"type": "module"}',
}
PROG = r"""
const { markdown } = await import(process.argv[1] + "/markdown.js"), { linked } = await import(process.argv[1] + "/taskrefs.js");
const { linkAddresses } = await import(process.argv[1] + "/weblinks.js");
const { esc } = await import(process.argv[1] + "/api.js");
console.log(JSON.stringify(JSON.parse(process.argv[2]).map(t => [linked(markdown(t)), linked(linkAddresses(esc(t)))])));
"""

LONG = "\n\n".join(f"Paragraph {i} of a long report, with words enough to fill more than one line of a phone's screen."
                   for i in range(30))
THREAD = [
    {"role": "user", "kind": "text", "text": "Where is #4102? And (#4103), not #719800"},
    {"role": "assistant", "kind": "text", "text": "Before it.\n\n" + LONG},
    {"role": "user", "kind": "text", "text": "And now?"},
    {"role": "assistant", "kind": "text", "text":
     "**#4102** is running (#4103): see #99999 too, and `#4101`, https://example.com/#4101, #719800.\n\n"
     "- #4103 waits\n- #4111 is done\n- #3900 long ago\n\n" + LONG},
]

DRIVE = r"""
import { writeFileSync } from "node:fs";
const [, , PORT, CDP, W, H, SHOTS] = process.argv;
let list = [];
for (let i = 0; i < 100 && !list.some(t => t.type === "page"); i++) {
  try { const j = await (await fetch(`http://127.0.0.1:${CDP}/json/list`)).json(); if (Array.isArray(j)) list = j; } catch {}
  await new Promise(r => setTimeout(r, 100));
}
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map();
ws.onmessage = m => { const d = JSON.parse(m.data); if (wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); }
  if (d.method === "Runtime.exceptionThrown") console.error("page:", d.params.exceptionDetails.exception?.description); };
const cmd = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ev = async e => {
  const r = (await cmd("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result;
  if (r?.exceptionDetails) { console.error(e, r.exceptionDetails.exception?.description); process.exit(3); }
  return r?.result?.value;
};
const shot = async name => {
  if (!SHOTS) return;
  const r = await cmd("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${SHOTS}/${name}-${W}.png`, Buffer.from(r.result.data, "base64"));
};
const until = async (e, ms = 8000) => { for (let t = 0; t < ms; t += 100) { if (await ev(e)) return; await sleep(100); }
  console.error("never came: " + e); await shot("missing"); process.exit(4); };
const tap = async (x, y) => { for (const type of ["mousePressed", "mouseReleased"])
  await cmd("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons: 1, clickCount: 1 }); };
const openTask = n => ev(`dispatchEvent(new CustomEvent("nightdrive:open-task", { detail: { number: ${n} }, cancelable: true }))`);
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 2, mobile: true });
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `localStorage.setItem("companion.side.here", "hidden");
  localStorage.setItem("companion.side.away", "hidden");` });
await cmd("Page.enable"); await cmd("Runtime.enable");
const home = async () => {
  await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/?${Math.random()}` });
  await until("!!document.querySelector('section.home .tk-row') && !!document.querySelector('section.home .td-row')");
  await sleep(300);
};
const out = {};
const TITLE = `document.querySelector(".tk-app.paged .tk-page .tp-title")?.textContent || ""`;
// The task's page has the view's column to itself: from its top to its bottom, the project manager's nowhere (#6201)
const alone = async () => JSON.parse(await ev(`(() => { const box = s => document.querySelector(s).getBoundingClientRect();
  const main = box(".tk-app .af-main"), page = box(".tk-page"), pad = getComputedStyle(document.querySelector(".tk-app .af-main"));
  return JSON.stringify({ pm: box(".tk-pm").height, over: Math.round(page.top - main.top - parseFloat(pad.paddingTop)),
    under: Math.round(main.bottom - parseFloat(pad.paddingBottom) - page.bottom), tall: page.height / innerHeight }); })()`));
// In the conversation log: read back to the newest answer's links, tap one, its task opens, Back: the same place
const there = async (name, log, back) => {
  await until(`document.querySelectorAll('${log} .msg.claude').length >= 2`);
  await sleep(400);
  const r = out[name] = {};
  r.links = JSON.parse(await ev(`JSON.stringify([...document.querySelectorAll('${log} .tp-ref')].map(a => a.textContent))`));
  await ev(`(l => { const a = [...l.querySelectorAll(".msg.claude")].at(-1).querySelector(".tp-ref");
    l.scrollTop += a.getBoundingClientRect().top - l.getBoundingClientRect().top - 60; })(document.querySelector('${log}'))`);
  await sleep(300);
  await shot(name);
  const at = () => ev(`(l => Math.round(l.scrollTop))(document.querySelector('${log}'))`);
  r.before = await at();
  const [x, y] = JSON.parse(await ev(`(l => { const b = [...l.querySelectorAll(".msg.claude")].at(-1).querySelector(".tp-ref").getBoundingClientRect();
    return JSON.stringify([b.left + b.width / 2, b.top - 4]); })(document.querySelector('${log}'))`));    // just over the word: its reach
  await tap(x, y);
  await until(`(${TITLE}).includes("Mail: threads lose")`);
  await sleep(300);
  r.back = await ev(`document.querySelector(".tp-back span").textContent`);
  await shot(name + "-task");
  r.alone = await alone();
  if (back) await ev("history.back()"); else await ev(`document.querySelector(".tk-page .tp-back").click()`);
  await until(`!(${TITLE}).includes("Mail: threads lose") && !!document.querySelector('${log} .msg.claude')?.getClientRects().length`);
  await sleep(700);
  r.after = await at();
  await sleep(name === "session" ? 2300 : 300);        // a session's is read again every 2 s
  r.later = await at();
};

// A project manager's page
await home();
await ev(`dispatchEvent(new CustomEvent("nightdrive:tasks-view", { detail: { view: "nightdrive" } }))`);
await sleep(300);
if (!await ev(`!!document.querySelector(".tk-pmbtn").getClientRects().length`)) await ev(`document.querySelector('.tk-app [data-view="nightdrive"]').click()`);
await until(`!!document.querySelector(".tk-pmbtn").getClientRects().length`);
await ev(`document.querySelector(".tk-pmbtn").click()`);
await there("pm", ".tk-pm .tt-log");
// Done long ago, asked from the computer, has a check for its #; open and unknown ones none; the text is as it was (#6369)
const looks = async () => JSON.parse(await ev(`JSON.stringify([...document.querySelector(".tk-pm .msg.claude:last-of-type")
  ? [...document.querySelectorAll(".tk-pm .msg.claude")].at(-1).querySelectorAll(".tp-ref") : []].map(a => ({ text: a.textContent,
  check: getComputedStyle(a.firstChild, "::before").content === '"\\ue06c"', clear: getComputedStyle(a.firstChild).color === "rgba(0, 0, 0, 0)",
  wide: a.getBoundingClientRect().width, tall: a.closest("p, li").offsetHeight })))`));
const checked = (n, on) => until(`(a => a && (getComputedStyle(a.firstChild, "::before").content === '"\\ue06c"') === ${on})([...document.querySelectorAll('.tk-pm .tp-ref[data-number="${n}"]')].at(-1))`);
await checked(3900, true);
out.marks = { first: await looks() };
await shot("open");
const uid = await ev(`fetch("/api/tasks/4103").then(r => r.json()).then(t => t.row.uid)`);
const tick = done => ev(`import("/taskdata.js").then(m => m.edit("${uid}", { done: ${done} }))`);
await tick(true);
await checked(4103, true);
out.marks.done = await looks();
await shot("done");
await tick(false);
await checked(4103, false);
out.marks.again = await looks();
out.marks.copied = JSON.parse(await ev(`(() => { const li = [...document.querySelectorAll('.tk-pm .tp-ref[data-number="3900"]')].at(-1).closest("li");
  getSelection().selectAllChildren(li);
  const e = new ClipboardEvent("copy", { clipboardData: new DataTransfer(), bubbles: true, cancelable: true });
  li.dispatchEvent(e); getSelection().removeAllRanges();
  return JSON.stringify([e.clipboardData.getData("text/plain").trim(), e.clipboardData.getData("text/html").trim()]); })()`));
out.pm.again = await ev(`document.querySelector(".tk-app").className`);
// with the keyboard up, as the PM's page is fitted to it (keyboardpage.js)
await ev(`(() => { document.documentElement.classList.add("moved"); document.querySelector(".tk-pm textarea").focus(); })()`);
out.kb = { fitted: await ev(`document.querySelector(".tk-pm").classList.contains("pm-kb")`) };
await ev(`[...document.querySelectorAll(".tk-pm .tp-ref")].at(-1).click()`);
await until(`(${TITLE}) === "Finished long ago"`);
await ev(`document.querySelector(".tk-pm").classList.add("pm-kb")`);
out.kb.pm = await ev(`document.querySelector(".tk-pm").getBoundingClientRect().height`);
await ev(`document.documentElement.classList.add("kb-low")`);
out.kb.low = await ev(`document.querySelector(".tk-pm").getBoundingClientRect().height`);
await ev(`document.documentElement.classList.remove("kb-low", "moved"); document.querySelector(".tk-pm").classList.remove("pm-kb"); document.activeElement.blur()`);
await ev("history.back()");
await until(`!document.querySelector(".tk-app.paged")`);
// sliding: each page whole in every frame, the conversation where it was read, in the picture under the task's page too
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
const slide = async act => JSON.parse(await ev(`(async () => {
  const log = document.querySelector(".tk-pm .tt-log"), seen = [], frame = () => new Promise(r => requestAnimationFrame(r));
  ${act};
  for (let i = 0, end = Date.now() + 5000; Date.now() < end; i++) {
    await frame();
    const g = document.querySelector(".tk-app .vs-ghost");
    if (!g) { if (seen.length) break; continue; }
    const main = document.querySelector(".tk-app .af-main:not(.vs-ghost)"), h = (m, s) => Math.round(m.querySelector(s).getBoundingClientRect().height);
    const of = m => ({ pm: h(m, ".tk-pm"), page: h(m, ".tk-page"), top: Math.round(m.querySelector(".tk-pm .tt-log").scrollTop) });
    seen.push({ picture: of(g), main: of(main) });
  }
  return JSON.stringify(seen); })()`));
await ev(`document.querySelector(".tk-pm .tt-log").scrollTop = 500`);
await sleep(300);
out.slide = { top: await ev(`Math.round(document.querySelector(".tk-pm .tt-log").scrollTop)`), pm: await ev(`Math.round(document.querySelector(".tk-pm").getBoundingClientRect().height)`) };
out.slide.on = await slide(`[...document.querySelectorAll(".tk-pm .tp-ref")].at(-1).click()`);
await sleep(300);
out.slide.off = await slide(`document.querySelector(".tk-page .tp-back").click()`);
await sleep(300);
out.slide.after = await ev(`Math.round(document.querySelector(".tk-pm .tt-log").scrollTop)`);
await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
// a number no task has: said, and nothing opens
await ev(`[...document.querySelectorAll(".tk-pm .tp-ref")].find(a => a.textContent === "#99999").click()`);
await sleep(600);
out.none = { toast: await ev(`document.body.innerText.includes("No task #99999 here.")`), paged: await ev(`!!document.querySelector(".tk-app.paged")`) };
// done long ago, so in no view: its page opens all the same
await ev(`[...document.querySelectorAll(".tk-pm .tp-ref")].find(a => a.textContent === "#3900").click()`);
await until(`(${TITLE}) === "Finished long ago"`);
await sleep(300);
out.old = await ev(`document.querySelector(".tk-page .tp-back span").textContent`);
await ev("history.back()");
await until(`!document.querySelector(".tk-app.paged")`);
// the line is as high as one without a link; the reach past the word; a selection over a link has its words
out.look = JSON.parse(await ev(`(() => { const a = document.querySelector(".tk-pm .msg.claude li .tp-ref"), li = a.closest("li"), h = li.offsetHeight;
  const css = getComputedStyle(a), box = getComputedStyle(a, "::after"), s = { color: css.color, line: css.textDecorationLine },
    reach = { tall: parseFloat(box.height), wide: parseFloat(box.width) }, md = document.createElement("a"); md.href = "https://x/";
  li.parentElement.append(md); const web = getComputedStyle(md).color; md.remove();
  getSelection().selectAllChildren(li);
  const words = String(getSelection()).trim();
  a.click();
  const opened = !!document.querySelector(".tk-app.paged");
  getSelection().removeAllRanges();
  const t = document.createTextNode(a.textContent); a.replaceWith(t);
  const r = { h, plain: li.offsetHeight, web: s.color === web, line: s.line, ...reach, words, opened };
  t.replaceWith(a); return JSON.stringify(r); })()`));
await ev("history.back()");
await sleep(400);
out.pm.list = await ev(`document.querySelector(".tk-app").className`);

// A task's page, its Claude side
await home();
await openTask(4101);
await until(`!!document.querySelector('.tk-page .tp-segs [data-pane="1"]')`);
await ev(`document.querySelector('.tk-page .tp-segs [data-pane="1"]').click()`);
await ev(`(async () => { const c = document.createElement("canvas"); c.width = c.height = 20;
  const d = new DataTransfer(); d.items.add(new File([await new Promise(r => c.toBlob(r))], "a.png", { type: "image/png" }));
  const f = document.querySelector('.tk-page .wr-field input[type=file]'); f.files = d.files; f.dispatchEvent(new Event("change")); })()`);
await until(`document.querySelectorAll('.tk-page .wr-field .tk-pic img').length === 1`);
await ev(`document.querySelector('.tk-page .wr-field textarea').value = "half written"`);
await there("task", ".tk-page .tt-log", true);
out.task.words = await ev(`document.querySelector('.tk-page .wr-field textarea').value`);
out.task.pics = await ev(`[...document.querySelectorAll('.tk-page .wr-field .tk-pic img')].filter(i => i.naturalWidth === 20).length`);
out.task.title = await ev(TITLE);

// A run's session view, over the home; a page left open in Tasks isn't what Back comes to
await ev(`import("/home.js").then(m => m.goHome())`);
await sleep(500);
await ev(`dispatchEvent(new CustomEvent("nightdrive:open-session", { detail: { id: "run-demo" }, cancelable: true }))`);
await there("session", "body > .detail .log");
await ev("history.back()");
await sleep(500);
out.session.home = await ev(`document.body.classList.contains("at-home") && !document.querySelector("body > .detail")`);
// a session of the terminal's has none, as on the desktop
await ev(`(async () => { const { line } = await import("/threadline.js"); window.plain = line({ role: "assistant", kind: "text", text: "#4102" }); })()`);
out.plain = await ev(`plain.includes("tp-ref")`);
console.log(JSON.stringify(out));
process.exit(0);
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class RuleTest(unittest.TestCase):
    def links(self, *texts):
        """For each text its links in Claude's Markdown and in your words"""
        with tempfile.TemporaryDirectory() as d:
            for name in ("markdown.js", "weblinks.js", "taskrefs.js"):
                shutil.copy(os.path.join(WEB, name), d)
            os.mkdir(os.path.join(d, "shared"))
            for name in ("TaskNumber.js", "WebAddress.js"):
                with open(os.path.join(d, "shared", name), "wb") as f:
                    f.write(sharedjs.served("shared/" + name))
            for name, text in STUBS.items():
                with open(os.path.join(d, name), "w") as f:
                    f.write(text)
            p = subprocess.run([NODE, "--input-type=module", "-e", PROG, d, json.dumps(texts)], capture_output=True,
                               text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.html = json.loads(p.stdout)
        return [[re.findall(r'data-number="(\d+)"><i>#</i>\1</a>', h) for h in both] for both in self.html]

    def test_what_is_a_link(self):
        for text in ("See #6051.", "(#6051): x", "**#6051**", "- #6051", "\"#6051\"", "| a |\n| --- |\n| #6051 |", "# On #6051"):
            for got in self.links(text)[0]:
                self.assertEqual(got, ["6051"], text)
        self.assertEqual(self.links("#1, #22 and #333")[0], [["1", "22", "333"]] * 2)

    def test_what_is_none(self):
        for text in ("#719800", "colour: #719800;", "#fff", "#12ab", "page#12", "https://a.b/#14", "https://a.b/c?d=1&e#15",
                     "it's", "#", "#1234567"):
            self.assertEqual(self.links(text)[0], [[], []], text)
        # Code, in Claude's; your own words are plain on the desktop too, backticks and all
        for text in ("`#12`", "```\n#12\n```", "[#13](https://a.b/#14)"):
            self.assertEqual(self.links(text)[0][0], [], text)

    def test_an_address_keeps_its_number(self):
        """A bare address is a link of its own (#6205), and its #N no task's"""
        self.assertEqual(self.links("https://a.b/#14 and #15")[0], [["15"], ["15"]])
        self.assertIn('<a href="https://a.b/#14"', self.html[0][0])
        self.assertIn('<a href="https://a.b/#14"', self.html[0][1])

    def test_the_rest_stays_as_it_was(self):
        self.links("<b> & 'x' #7 `a<b`")
        md, words = self.html[0]
        self.assertIn("&lt;b&gt; &amp; &#39;x&#39; <a", words)
        self.assertIn("<code>a&lt;b</code>", md)


@unittest.skipUnless(CHROMIUM and NODE, "needs Chromium and Node for a headless page")
class PageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.was = taskruns.DEMO_PM, taskruns.DEMO_THREADS
        taskruns.DEMO_PM = THREAD
        taskruns.DEMO_THREADS = {**taskruns.DEMO_THREADS, 4101: THREAD}
        server.Handler.state = server.State(True)
        ses = server.Handler.state.sessions
        log = ses.log
        ses.log = lambda sid, *a, **k: THREAD if sid == "run-demo" else log(sid, *a, **k)
        view = server.Handler.state.taskview
        gone = view.path("demo-winter").read_bytes().decode().replace("UID:demo-winter", "UID:demo-gone")
        gone = re.sub(r"SUMMARY:.*?\r\n", "SUMMARY:Finished long ago\r\nCOMPLETED:20250101T100000Z\r\n", gone)
        gone = re.sub(r"STATUS:.*?\r\n", "STATUS:COMPLETED\r\n", gone)
        gone = re.sub(r"X-NIGHTDRIVE-NUMBER:\d+", "X-NIGHTDRIVE-NUMBER:3900", gone)
        (view.root / "home" / "demo-gone.ics").write_text(gone, encoding="utf-8", newline="")
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.httpd.daemon_threads = True
        server.Handler.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        threading.Thread(target=server.Handler.state.loop, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        taskruns.DEMO_PM, taskruns.DEMO_THREADS = cls.was
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def drive(self, width, height):
        cdp = free_port()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            browser = subprocess.Popen([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run",
                                        f"--user-data-dir={tmp}", f"--remote-debugging-port={cdp}", "about:blank"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                script = os.path.join(tmp, "drive.mjs")
                with open(script, "w") as f:
                    f.write(DRIVE)
                p = subprocess.run([NODE, script, str(server.Handler.port), str(cdp), str(width), str(height),
                                    os.environ.get("REFS_SHOTS", "")], capture_output=True, text=True, timeout=150)
            finally:
                browser.terminate()
                browser.wait(10)
                time.sleep(0.2)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("page:", p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def check(self, seen):
        for name in ("pm", "task", "session"):
            with self.subTest(name):
                s = seen[name]
                self.assertEqual(s["links"], ["#4102", "#4103", "#4102", "#4103", "#99999", "#4103", "#4111", "#3900"])
                self.assertGreater(s["before"], 100)
                self.assertAlmostEqual(s["after"], s["before"], delta=2)
                self.assertAlmostEqual(s["later"], s["before"], delta=2)
        self.assertEqual(seen["pm"]["back"], "Nightdrive PM")
        for name in ("pm", "task"):        # the task's page alone, over the whole column (#6201)
            alone = seen[name]["alone"]
            self.assertEqual((alone["pm"], alone["over"], alone["under"]), (0, 0, 0), name)
            self.assertGreater(alone["tall"], 0.7, name)
        self.assertEqual(seen["kb"], {"fitted": True, "pm": 0, "low": 0})
        slide = seen["slide"]
        self.assertGreater(slide["top"], 100)
        self.assertAlmostEqual(slide["after"], slide["top"], delta=2)
        for way, pm, page in (("on", "picture", "main"), ("off", "main", "picture")):
            self.assertTrue(slide[way], way)
            for f in slide[way]:
                self.assertEqual((f[pm]["pm"], f[pm]["page"]), (slide["pm"], 0), way)
                self.assertEqual((f[page]["pm"], f[page]["page"]), (0, slide["pm"]), way)
                self.assertAlmostEqual(f[pm]["top"], slide["top"], delta=2, msg=way)
        self.assertIn("pmed", seen["pm"]["again"])
        self.assertNotIn("pmed", seen["pm"]["list"])
        self.assertEqual(seen["task"]["back"], "#4101")
        self.assertEqual(seen["task"]["words"], "half written")
        self.assertEqual(seen["task"]["pics"], 1)
        self.assertIn("Release notes", seen["task"]["title"])
        self.assertTrue(seen["session"]["home"], seen["session"])
        self.assertEqual(seen["old"], "Nightdrive PM")
        self.assertEqual(seen["none"], {"toast": True, "paged": False})
        marks = seen["marks"]
        for step, done in (("first", {"#3900"}), ("done", {"#3900", "#4103"}), ("again", {"#3900"})):
            self.assertEqual({m["text"] for m in marks[step] if m["check"]}, done, step)
            self.assertTrue(all(m["clear"] for m in marks[step]), "the # is under its icon")
            self.assertEqual([(m["text"], m["wide"], m["tall"]) for m in marks[step]],
                             [(m["text"], m["wide"], m["tall"]) for m in marks["first"]], "no line moves")
        self.assertEqual(marks["copied"], ["#3900 long ago"] * 2)
        look = seen["look"]
        self.assertEqual(look["h"], look["plain"])
        self.assertTrue(look["web"])
        self.assertEqual(look["line"], "none")
        self.assertGreaterEqual(look["tall"], 28)
        self.assertGreaterEqual(look["wide"], 44)
        self.assertEqual(look["words"], "#4103 waits")
        self.assertFalse(look["opened"])
        self.assertFalse(seen["plain"])

    def test_on_a_phone(self):
        self.check(self.drive(390, 844))

    def test_on_an_ipad(self):
        self.check(self.drive(1024, 768))


if __name__ == "__main__":
    unittest.main()
