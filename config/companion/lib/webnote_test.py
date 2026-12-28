"""What is written on the page's notes isn't lost (#4778), the page's modules run in node with the DOM and the server made
up: a tapped box ticks the line it was drawn from, a task's and a note's (web/notebox.js), and a note's text not saved yet
outlives a failed save, the page gone and a reload (web/notepage.js, notedraft.js).

    .github/ci/check.py --test config/companion/lib/webnote_test.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

NODE = shutil.which("node")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
REAL = ("markdown.js", "weblinks.js", "notebox.js", "notemd.js", "tasknote.js", "taskrefs.js", "notepage.js", "notedraft.js", "notedata.js", "drafts.js",
        "taskdata.js", "synchold.js", "stepticks.js", "taskbusy.js")
STUBS = {
    "api.js": """
export const toasts = [];
export const toast = text => toasts.push(text);
export const esc = s => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
export const ask = async () => true;
""",
    "glyph.js": "export const glyph = () => '';",
    "icons.js": "export const icon = () => '';",
    "copy.js": "export const copyButton = () => '';",
    "region.js": "export const clock = () => ''; export const hhmm = String;",
    "off.js": "export const inApp = false;",
    "taskrow.js": "export const taskRow = () => '';",
    "keepselection.js": "export const holds = () => false, selecting = () => false, letGo = () => {};",
    "package.json": '{"type": "module"}',
}

BOXES = r"""
const dir = process.argv[1];
const { noteHtml } = await import(dir + "/notemd.js"), { noteSide } = await import(dir + "/tasknote.js");
const { toggledBox } = await import(dir + "/notebox.js");
// The words of each box drawn, and the lines a tap on it changed
const taps = (html, note) => [...html.matchAll(/data-box="(\d+)"[^>]*><\/button>\s*([^<]*)/g)].map(([, at, words]) => {
  const was = note.split("\n"), now = toggledBox(note, +at).split("\n");
  return [words.trim(), now.filter((l, i) => l !== was[i])];
});
const out = JSON.parse(process.argv[2]).map(note => [
  taps(noteSide({ id: "t", note }, { rows: [], lists: [], states: {} }), note), taps(noteHtml(note, ""), note)]);
console.log(JSON.stringify(out));
process.exit(0);
"""

# A server with one folder of notes; `net` says how it answers: ok, off (no answer), lost (saved, the answer lost)
PAGES = r"""
const dir = process.argv[1], out = {};
const on = {}, listen = (k, fn) => (on[k] ||= []).push(fn), fire = k => (on[k] || []).forEach(fn => fn());
globalThis.document = { visibilityState: "visible", addEventListener: listen };
globalThis.addEventListener = listen;
const ticks = [];
globalThis.setInterval = fn => { ticks.push(fn); };
globalThis.localStorage = Object.defineProperties({}, Object.fromEntries(Object.entries({
  getItem: function (k) { return Object.hasOwn(this, k) ? this[k] : null; },
  setItem: function (k, v) { this[k] = String(v); },
  removeItem: function (k) { delete this[k]; } }).map(([k, value]) => [k, { value }])));
const files = { "Plan.md": "# Plan\n\none\n" };
let net = "ok", posts = [], hold = null;
const title = t => (/^#+ +(.*)/.exec(t) || [])[1] || "Untitled";
const note = id => ({ id, title: title(files[id]), folder: "", modified: "", text: files[id], md5: "m:" + files[id] });
globalThis.fetch = async (url, opts = {}) => {
  const u = new URL(url, "http://x"), body = opts.body && JSON.parse(opts.body);
  if (net === "off") throw new Error("No connection");
  const answer = (status, v) => ({ ok: status < 300, status, json: async () => v });
  if (u.pathname === "/api/notes") return answer(200, { version: "", notes: Object.keys(files).map(note) });
  if (u.pathname === "/api/notes/note") {
    const id = u.searchParams.get("id");
    return id in files ? answer(200, { note: note(id) }) : answer(404, { error: "gone" });
  }
  if (u.pathname === "/api/notes/refile") return answer(200, { note: note(body.id) });
  posts.push({ text: body.text, keepalive: !!opts.keepalive });
  if (hold) await hold;
  let id = body.id;
  if (!id) for (let n = 1; (id = title(body.text) + (n > 1 ? " " + n : "") + ".md") in files; n++);
  else if (!(id in files)) return answer(400, { error: "gone" });
  else if (body.expect !== "m:" + files[id]) return answer(409, { error: "changed", note: note(id) });
  files[id] = body.text;
  if (net === "lost") throw new Error("No connection");
  return answer(200, { note: note(id) });
};
const part = () => ({ value: "", innerHTML: "", textContent: "", classList: { toggle() {} }, focus() {}, setSelectionRange() {} });
// Each a page of its own: the modules afresh, localStorage the same
let n = 0, A;
async function page() {
  for (const k in on) delete on[k];
  ticks.length = 0;
  const d = `${dir}/p${++n}`;
  const fs = await import("node:fs");
  fs.cpSync(dir + "/web", d, { recursive: true });
  A = await import(d + "/api.js");
  const P = await import(d + "/notepage.js"), parts = {}, h = {};
  P.initNotePage({ innerHTML: "", addEventListener: (k, fn) => { h[k] = fn; },
                   querySelector: q => parts[q] ||= part() }, {});
  const tap = (cls, dataset = {}) => h.click({ target: { closest: q => q.split(", ").includes(cls) ? { dataset } : null } });
  const type = text => { parts[".ntext"].value = text; h.input({ target: { matches: () => true } }); };
  return { ...P, tap, type };
}
const soon = () => new Promise(r => setTimeout(r, 30));
const drafts = () => Object.keys(localStorage).length;
const hide = () => { document.visibilityState = "hidden"; fire("visibilitychange"); fire("pagehide"); document.visibilityState = "visible"; };

// Out of sight before the pause that saves
let p = await page();
await p.openNote("Plan.md");
p.tap(".nedit");
p.type("# Plan\n\ntwo\n");
hide();
await soon();
out.hidden = [files["Plan.md"], posts.splice(0), drafts()];

// No answer, then one: tried again by itself
net = "off";
p.type("# Plan\n\nthree\n");
hide();
await soon();
const kept = drafts();
net = "ok";
ticks.forEach(fn => fn());
await soon();
out.again = [kept, files["Plan.md"], drafts()];

// No answer until the page is gone: the next one saves it
net = "off";
p.type("# Plan\n\nfour\n");
hide();
await soon();
net = "ok";
p = await page();
await soon();
out.reload = [files["Plan.md"], drafts()];

// The same, changed elsewhere meanwhile: both stay
await p.openNote("Plan.md");
p.tap(".nedit");
net = "off";
p.type("# Plan\n\nmine\n");
await p.leave();
out.left = [A.toasts.splice(0), drafts()];
files["Plan.md"] = "# Plan\n\ntheirs\n";
net = "ok";
p = await page();
await soon();
out.conflict = [files["Plan.md"], files["Plan (not saved).md"], drafts()];

// A new note saved, its answer lost: the next save goes into it, none is made twice
p.newNote("");
net = "lost";
p.type("# Trip\n\nbags\n");
hide();
await soon();
net = "ok";
p.type("# Trip\n\nbags, shoes\n");
hide();
await soon();
await p.leave();
out.lost = [Object.keys(files).filter(f => f.startsWith("Trip")), files["Trip.md"], drafts()];

// A second box ticked while the first is being saved
files["Boxes.md"] = "# Boxes\n- [ ] a\n- [ ] b";
await p.openNote("Boxes.md");
let go;
hold = new Promise(r => { go = r; });
p.tap(".tp-box", { box: "1" });
await soon();
p.tap(".tp-box", { box: "2" });
go();
hold = null;
await soon();
out.boxes = [files["Boxes.md"], drafts()];
console.log(JSON.stringify(out));
process.exit(0);
"""


def node(prog, *args):
    with tempfile.TemporaryDirectory() as d:
        web = os.path.join(d, "web")
        os.mkdir(web)
        for name in REAL:
            shutil.copy(os.path.join(WEB, name), web)
        for name, text in STUBS.items():
            with open(os.path.join(web, name), "w") as f:
                f.write(text)
        p = subprocess.run([NODE, "--input-type=module", "-e", prog, web if args else d, *args], capture_output=True,
                           text=True, timeout=60)
    if p.returncode:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout)


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class Boxes(unittest.TestCase):
    def test_a_tap_ticks_its_own_line(self):
        cases = {
            "1. [ ] first\n- [ ] second": [["first", ["1. [x] first"]], ["second", ["- [x] second"]]],
            "> - [ ] quoted\n\n- [ ] next": [["quoted", ["> - [x] quoted"]], ["next", ["- [x] next"]]],
            "text\n\n> > 2) [x] deep": [["deep", ["> > 2) [ ] deep"]]],
            "~~~\n```\n- [ ] code\n~~~\n- [ ] after": [["after", ["- [x] after"]]],
            "\n\n# Head\n\n- [x] a\n  - [ ] b\r\n* [ ] c": [["a", ["- [ ] a"]], ["b", ["  - [x] b\r"]], ["c", ["* [x] c"]]],
            "# Pics\n![a](x.png)\n- [ ] d": [["d", ["- [x] d"]]],
        }
        for (note, want), got in zip(cases.items(), node(BOXES, json.dumps(list(cases)))):
            self.assertEqual(got, [want, want], note)       # the task's page and the Notes view


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class Unsaved(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.got = node(PAGES)

    def test_saved_as_the_page_goes_out_of_sight(self):
        text = "# Plan\n\ntwo\n"
        self.assertEqual(self.got["hidden"], [text, [{"text": text, "keepalive": True}], 0])

    def test_tried_again(self):
        self.assertEqual(self.got["again"], [1, "# Plan\n\nthree\n", 0])

    def test_the_next_page_saves_it(self):
        self.assertEqual(self.got["reload"], ["# Plan\n\nfour\n", 0])

    def test_left_with_no_answer_and_changed_elsewhere(self):
        self.assertEqual(self.got["left"], [["Not saved yet: kept on this device until it can be"], 1])
        self.assertEqual(self.got["conflict"], ["# Plan\n\ntheirs\n", "# Plan (not saved)\n\nmine\n", 0])

    def test_a_lost_answer_makes_no_second_note(self):
        self.assertEqual(self.got["lost"], [["Trip.md"], "# Trip\n\nbags, shoes\n", 0])

    def test_two_boxes_one_after_another(self):
        self.assertEqual(self.got["boxes"], ["# Boxes\n- [x] a\n- [x] b", 0])


if __name__ == "__main__":
    unittest.main()
