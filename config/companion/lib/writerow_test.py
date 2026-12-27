"""The row for writing to Claude (web/writerow.js, fieldmic.js, #4990): the microphone inside the field while it is
empty, Send once it has words or a picture; a tap on the microphone dictates into the field (a second tap stops it,
nothing sent), held it sends when let go, as Answer did. A session's field (writebar.js) is always there and
keeps its words while its view is closed (#6027). A listening whose button left the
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
    "returnto.js": "export const returningToo = () => {};",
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
  prepend() {} append() {} before() {} setAttribute() {} focus() { document.activeElement = this; } blur() { document.activeElement = null; }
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

// Untouched it is one row; focused, or with words, it opens
row.el.parts["textarea"].value = ""; row.el.parts["textarea"].fire("input");
const rests = () => row.el.classList.contains("rest");
out.rest = [rests()];
area.focus(); area.fire("focus"); out.rest.push(rests());
area.blur(); area.fire("blur"); out.rest.push(rests());
row.put("words"); out.rest.push(rests());
row.put("");

// A session's field (writebar.js): there from the start, nothing focused; hidden only while something is asked, its
// words kept; closed and opened again it has them, each session its own
const { writeBar } = await import(dir + "/writebar.js");
const C = await import(dir + "/compose.js");
const at = { atEnd: () => true, toEnd() {} };
const open = (id, opts = {}) => { const el = new El(); let made; el.append = e => { made = e; }; const bar = writeBar(el, id, { ...at, ...opts });
                       return { bar, el: made, area: made.parts["textarea"], go: made.parts[".wr-go"] }; };
document.activeElement = null;
const one = open("s");
out.there = [one.el.hidden, document.activeElement === null];
one.area.value = "half written"; one.area.fire("input");
one.bar.shown(false);
out.asked = one.el.hidden;
one.bar.shown(true);
out.answered = [one.el.hidden, one.area.value];
const again = open("s"), other = open("t");
out.again = [again.area.value, other.area.value];
again.go.fire("click"); await wait(10);
out.sentOnce = [C.sent.length, open("s").area.value];
// The send fails after the view closed: its words are there when it opens again, but never over newer ones
const fails = {}; const late = () => new Promise(r => { fails.now = () => r(false); });
const gone1 = open("f", { to: late });
gone1.area.value = "lost words"; gone1.area.fire("input"); gone1.go.fire("click");
fails.now(); await wait(10);
out.failed = open("f").area.value;
const gone2 = open("f", { to: late });
gone2.area.value = "old"; gone2.area.fire("input"); gone2.go.fire("click");
const newer = open("f"); newer.area.value = "newer"; newer.area.fire("input");
fails.now(); await wait(10);
out.newer = open("f").area.value;
// ... and into one opened before it failed, where they stay as that is touched
const gone3 = open("g", { to: late });
gone3.area.value = "back"; gone3.area.fire("input"); gone3.go.fire("click");
const seen = open("g"); fails.now(); await wait(10); seen.area.fire("blur");
out.failedOpen = [seen.area.value, open("g").area.value];
// Opened again while its picture was on its way: once sent, the words aren't there to send twice
const slowPic = open("h");
slowPic.area.value = "look"; slowPic.area.fire("input");
const twin = open("h");
slowPic.go.fire("click"); await wait(10);
out.twice = [twin.area.value, open("h").area.value];
// The view's Stop is the same button through every redraw; the microphone keeps a mouse that slides off it
let writes = 0;
Object.defineProperty(slowPic.el.querySelector(".wr-tools"), "innerHTML", { set() { writes++; }, get: () => "as the browser writes it" });
slowPic.bar.tools("<b/>"); slowPic.bar.tools("<b/>"); slowPic.bar.tools("");
out.tools = writes;
let caught = null; mic.setPointerCapture = p => { caught = p; };
mic.fire("pointerdown", { pointerId: 7 }); area.fire("input");
out.capture = caught;
// Held to talk, the words go as dictated (Ask Claude's unsure mark, #3122); sent by Send they don't
const how = [];
const ask = open("", { to: async (w, f, c, dictated) => { how.push([w, dictated]); return true; } });
ask.area.value = "typed"; ask.area.fire("input"); ask.go.fire("click"); await wait(10);
const askMic = ask.el.parts[".wr-mic"];
askMic.fire("pointerdown"); S.recs.at(-1).say("spoken");
Date.now = () => now() + 1000; askMic.fire("pointerup"); Date.now = now;
await wait(500);
out.how = how;

// One rule for what the field says, in the desktop's words
const { messageHint } = await import(dir + "/messagehint.js");
out.hints = [{}, { started: false }, { done: true }, { pm: true }, { pm: true, started: false }].map(messageHint);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class WriteRow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            for name in ("writerow.js", "fieldmic.js", "writebar.js", "messagehint.js"):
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

    def test_one_row_until_touched(self):
        self.assertEqual(self.got["rest"], [True, False, True, False])

    def test_the_field_is_always_there(self):
        self.assertEqual(self.got["there"], [False, True])       # shown, and no keyboard by itself
        self.assertTrue(self.got["asked"])
        self.assertEqual(self.got["answered"], [False, "half written"])

    def test_words_are_there_when_opened_again(self):
        self.assertEqual(self.got["again"], ["half written", ""])
        self.assertEqual(self.got["sentOnce"], [1, ""])

    def test_a_failed_sends_words_after_the_view_closed(self):
        self.assertEqual(self.got["failed"], "lost words")
        self.assertEqual(self.got["newer"], "newer")
        self.assertEqual(self.got["failedOpen"], ["back", "back"])

    def test_sent_words_are_not_left_in_a_newer_field(self):
        self.assertEqual(self.got["twice"], ["", ""])

    def test_presses_are_not_lost(self):
        self.assertEqual(self.got["tools"], 2)
        self.assertEqual(self.got["capture"], 7)

    def test_only_held_words_are_dictated(self):
        self.assertEqual(self.got["how"], [["typed", False], ["spoken", True]])

    def test_the_hint_is_the_desktops(self):
        app = os.path.join(WEB, "../../../plugins/tasks/app")
        desktop = "".join(open(os.path.join(app, f)).read() for f in ("PmPane.qml", "Thread.qml"))
        for hint in self.got["hints"]:
            with self.subTest(hint):
                self.assertIn(f'"{hint}"', desktop)


if __name__ == "__main__":
    unittest.main()
