"""The row for writing to Claude (web/writerow.js, fieldmic.js, #4990): the microphone inside the field while it is
empty, Send once it has words or a picture; a tap on the microphone dictates into the field (a second tap stops it,
nothing sent), held it sends when let go, as Answer did. A session's field (writebar.js) docked while away is there
without Write, and back at the computer stays open only while it holds words. A listening whose button left the
page stops by itself, and a second Send while one is on its way sends nothing. The page's modules run in node with
the DOM and the speech recognition made up.

    .github/ci/check.py --test config/companion/lib/writerow_test.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

NODE = shutil.which("node")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

STUBS = {
    "api.js": "export const toasts = []; export const toast = t => toasts.push(t); export const esc = s => String(s);",
    "icons.js": "export const icon = name => `<i>${name}</i>`;",
    "compose.js": "export const sent = []; export const send = async (id, w) => { sent.push([id, w]); return true; };",
    "msgpics.js": """
export const withPictures = (w, f) => [w, ...f.map(x => `[Image: ${x.path}]`)].join("\\n\\n");
export const shelf = { n: 0 };
export function messagePictures(row, btn, field, { changed }) {
  shelf.changed = changed;
  return { count: () => shelf.n, busy: () => false, send: async () => [], clear() { shelf.n = 0; } };
}""",
    # A recognizer that says what the test gives it, and ends when stopped
    "speech.js": """
export const recs = [];
export class Recognition {
  constructor() { recs.push(this); this.started = false; }
  start() { this.started = true; }
  stop() { this.stopped = true; this.onend?.(); }
  abort() { this.aborted = true; }
  say(text) { this.onresult?.({ results: [[{ transcript: text }]] }); }
}
export const lang = () => "en";""",
    "package.json": '{"type": "module"}',
}

PROG = r"""
class El {
  constructor() { this.on = {}; this.parts = {}; this.value = ""; this.hidden = false; this.readOnly = false;
                  this.style = {}; this.offsetHeight = this.clientHeight = this.scrollHeight = 0; this.dataset = {};
                  const set = this.cls = new Set();
                  this.classList = { add: c => set.add(c), remove: c => set.delete(c), contains: c => set.has(c),
                                     toggle: (c, on) => (on ?? !set.has(c)) ? set.add(c) : set.delete(c) }; }
  addEventListener(k, fn) { (this.on[k] ||= []).push(fn); }
  fire(k, e = {}) { for (const fn of this.on[k] || []) fn({ preventDefault() {}, stopPropagation() {}, target: this, ...e }); }
  querySelector(q) { return this.parts[q] ||= new El(); }
  prepend() {} append() {} before() {} focus() { document.activeElement = this; } blur() { document.activeElement = null; }
}
globalThis.document = { createElement: () => new El(), activeElement: null };
globalThis.getComputedStyle = () => ({ lineHeight: "22", paddingTop: "0", paddingBottom: "0" });
const wait = ms => new Promise(r => setTimeout(r, ms));
const dir = process.argv[1], out = {};
const S = await import(dir + "/speech.js");
const P = await import(dir + "/msgpics.js");
const { writeRow } = await import(dir + "/writerow.js");
const shows = r => (r.el.parts[".wr-mic"].hidden ? "" : "mic") + (r.el.parts[".wr-go"].hidden ? "" : "send");

const sent = [];
const row = writeRow({ send: async w => { sent.push(w); return true; }, pictures: () => "x" });
const area = row.el.parts["textarea"], mic = row.el.parts[".wr-mic"];
out.empty = shows(row);
area.value = "hello"; area.fire("input");
out.words = shows(row);
area.value = "  "; area.fire("input");
out.blank = shows(row);
P.shelf.n = 1; P.shelf.changed();
out.picture = shows(row);
P.shelf.n = 0; P.shelf.changed();

// A tap: listening, the words come into the field, the microphone stays (lit) to stop it; a second tap stops it and
// the words wait for Send
mic.fire("pointerdown"); mic.fire("pointerup");
const rec = S.recs.at(-1);
out.tapStarted = [rec.started, mic.classList.contains("on")];
rec.say("land it");
out.tapHeard = [area.value, shows(row)];
mic.fire("pointerdown");
await wait(500);
out.tapStopped = [rec.stopped, mic.classList.contains("on"), area.value, shows(row), sent.length];

// Held: let go and what was heard goes, after the words already in the field
area.value = "Looks good."; area.fire("input");
const now = Date.now;
mic.fire("pointerdown");
const held = S.recs.at(-1);
held.say("ship it");
Date.now = () => now() + 1000;
mic.fire("pointerup");
Date.now = now;
await wait(500);
out.held = [sent.slice(), area.value, shows(row)];

// Typing stops the listening, the words kept
area.value = ""; area.fire("input");
mic.fire("pointerdown"); mic.fire("pointerup");
const typed = S.recs.at(-1);
typed.say("half");
area.value = "half typed"; area.fire("input");
out.typed = [typed.aborted, mic.classList.contains("on"), shows(row)];

// Its button gone from the page (the view closed, the row hidden): the listening stops by itself
mic.fire("pointerdown"); mic.fire("pointerup");
const gone = S.recs.at(-1);
mic.isConnected = false;
await wait(700);
out.gone = [gone.aborted, mic.classList.contains("on")];
mic.isConnected = undefined;

// One Send at a time: a second tap while the first is on its way sends nothing
let release;
const slow = writeRow({ send: w => new Promise(r => { sent.push(w); release = r; }), pictures: () => "x" });
sent.length = 0;
slow.el.parts["textarea"].value = "once"; slow.el.parts["textarea"].fire("input");
slow.el.parts[".wr-go"].fire("click");
P.shelf.n = 1;
slow.el.parts[".wr-go"].fire("click");
await wait(10);
release(true);
await wait(10);
out.once = sent.slice();
P.shelf.n = 0;

// A session's field: docked (away) it is there without Write; back at the computer it stays while it holds words
const { writeBar } = await import(dir + "/writebar.js");
const made = [];
const create = document.createElement;
document.createElement = () => { const e = create(); made.push(e); return e; };
const view = new El();
const bar = writeBar(view, "s", { atEnd: () => true, toEnd() {} });
const barEl = made[0], barArea = made.find(e => e.parts[".wr-go"]).parts["textarea"];
out.closed = barEl.hidden;
bar.dock(true);
out.docked = [barEl.hidden, view.classList.contains("docked"), view.classList.contains("writing")];
barArea.value = "half written";
bar.dock(false);
out.undockedWords = [barEl.hidden, barArea.value, view.classList.contains("writing")];
bar.dock(true); barArea.value = ""; document.activeElement = null;
bar.dock(false);
out.undockedEmpty = barEl.hidden;
// Behind Write: a tap on the conversation puts it away with its words kept, but not one on something in it, nor the
// one that ends selecting its text
const talk = view.parts[".log"], plain = { closest: () => null };
// something in it by its tag or attribute, as the bar's own selector names it
const thing = name => ({ closest: q => q.split(",").some(x => x.trim() === name) ? {} : null });
let picked = "";
globalThis.getSelection = () => picked;
bar.open(); barArea.value = "half";
out.tapThings = ["a", "button", "img", "audio", "[role=button]", "[data-from]", "[data-added]"]
  .filter(n => { talk.fire("click", { target: thing(n) }); return barEl.hidden; });
// Hidden while a permission waits: a tap then doesn't close it, and it comes back with its words
bar.shown(false); talk.fire("click", { target: plain }); bar.shown(true);
out.tapWhileAsked = [barEl.hidden, barArea.value];
picked = "some words"; talk.fire("click", { target: plain });
out.tapSelecting = barEl.hidden;
picked = ""; talk.fire("click", { target: plain });
out.tapLog = [barEl.hidden, barArea.value];
bar.dock(true); talk.fire("click", { target: plain });
out.tapDocked = barEl.hidden;
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class WriteRow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            for name in ("writerow.js", "fieldmic.js", "writebar.js"):
                shutil.copy(os.path.join(WEB, name), d)
            for name, text in STUBS.items():
                with open(os.path.join(d, name), "w") as f:
                    f.write(text)
            p = subprocess.run([NODE, "--input-type=module", "-e", PROG, d], capture_output=True, text=True, timeout=30)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.got = json.loads(p.stdout)

    def test_microphone_while_empty_send_with_words(self):
        self.assertEqual(self.got["empty"], "mic")
        self.assertEqual(self.got["words"], "send")
        self.assertEqual(self.got["blank"], "mic")
        self.assertEqual(self.got["picture"], "send")

    def test_tap_dictates_into_the_field(self):
        self.assertEqual(self.got["tapStarted"], [True, True])
        self.assertEqual(self.got["tapHeard"], ["land it", "mic"])     # lit, to stop it

    def test_second_tap_stops_and_sends_nothing(self):
        self.assertEqual(self.got["tapStopped"], [True, False, "land it", "send", 0])

    def test_held_sends_when_let_go(self):
        self.assertEqual(self.got["held"], [["Looks good. ship it"], "", "mic"])

    def test_typing_stops_dictation(self):
        self.assertEqual(self.got["typed"], [True, False, "send"])

    def test_listening_stops_when_its_button_is_gone(self):
        self.assertEqual(self.got["gone"], [True, False])

    def test_one_send_at_a_time(self):
        self.assertEqual(self.got["once"], ["once"])

    def test_docked_field_is_there_without_write(self):
        self.assertTrue(self.got["closed"])
        self.assertEqual(self.got["docked"], [False, True, False])

    def test_back_at_the_computer_keeps_words(self):
        self.assertEqual(self.got["undockedWords"], [False, "half written", True])
        self.assertTrue(self.got["undockedEmpty"])

    def test_tap_on_the_conversation_puts_the_field_away(self):
        self.assertEqual(self.got["tapLog"], [True, "half"])
        self.assertEqual([self.got[k] for k in ("tapSelecting", "tapDocked")], [False, False])
        self.assertEqual(self.got["tapThings"], [])
        self.assertEqual(self.got["tapWhileAsked"], [False, "half"])


if __name__ == "__main__":
    unittest.main()
