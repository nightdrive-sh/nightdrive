"""The page answers what it showed and nothing newer (#4777): a tile's Allow or Deny sends the request its button was drawn
with, though the state has another by then (web/act.js), and a confirmation card's answer closes that card alone, though
the state closed it and opened the next one before the POST came back (web/card.js). The page's modules run in node with
api.js and the DOM made up.

    .github/ci/check.py --test config/companion/lib/webanswer_test.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

NODE = shutil.which("node")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

# What act.js and card.js import, made up: each POST waits until the test settles it
STUBS = {
    "api.js": """
export const store = { state: null }, posts = [], toasts = [];
let subs = [];
export const subscribe = fn => { subs.push(fn); };
export const state = s => { store.state = s; for (const fn of subs) fn(s); };
export const post = (path, body) => new Promise(settle => posts.push({ path, body, settle }));
export const get = async path => ({ title: path.split("/").pop(), fields: [], until: Date.now() + 60000 });
export const toast = text => toasts.push(text);
export const esc = String;
export const ask = async () => true;
""",
    "icons.js": "export const icon = () => '';",
    "front.js": "export const inFront = () => {};",
    "compose.js": "export const compose = () => {};",
    "permission.js": "export const openPermission = () => {}; export const KIND_SAID = '';",
    "package.json": '{"type": "module"}',
}

PROG = r"""
const up = [];                                      // the cards on the page
class El {
  constructor() { this.on = {}; this.parts = {}; this.scrollTop = this.clientHeight = this.scrollHeight = 0; }
  addEventListener(k, fn) { this.on[k] = fn; }
  querySelector(q) { return this.parts[q] ||= new El(); }
  querySelectorAll() { return []; }
  remove() { up.splice(up.indexOf(this), 1); }
}
globalThis.document = { createElement: () => new El(), body: { append: el => up.push(el) } };
globalThis.requestAnimationFrame = () => {};
globalThis.addEventListener = () => {};
const dir = process.argv[1], out = {};
const A = await import(dir + "/api.js"), { act } = await import(dir + "/act.js");
await import(dir + "/card.js");
const soon = () => new Promise(r => setTimeout(r, 5));
const shown = () => up.map(el => /aria-label="(\w+)"/.exec(el.innerHTML)[1]);
const card = id => ({ id, until: Date.now() + 60000 });
const tap = what => up[0].on.click({ target: { closest: () => ({ disabled: false, dataset: { answer: what } }) } });

// A tile drawn with request A, the state at B
A.store.state = { sessions: [{ id: "s", permission: { request: "B", review: true } }] };
for (const what of ["allow", "session", "deny"]) act("s", what, { dataset: { request: "A" } });
out.tile = A.posts.splice(0).map(p => [p.path, p.body]);

// The state without card A comes before the answer's own reply
A.state({ cards: [card("A"), card("B")] });
await soon();
out.first = shown();
tap("allow");
A.state({ cards: [card("B")] });
await soon();
out.next = shown();
A.posts.shift().settle(true);
await soon();
out.after = shown();
out.toasts = A.toasts.splice(0);

// A refused answer leaves the card, which then goes as one answered at the computer
tap("deny");
A.posts.shift().settle(false);
await soon();
out.refused = shown();
A.state({ cards: [] });
out.gone = [shown(), A.toasts.splice(0)];
console.log(JSON.stringify(out));
process.exit(0);
"""


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class AnswersWhatItShowed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            for name in ("act.js", "card.js"):
                shutil.copy(os.path.join(WEB, name), d)
            for name, text in STUBS.items():
                with open(os.path.join(d, name), "w") as f:
                    f.write(text)
            p = subprocess.run([NODE, "--input-type=module", "-e", PROG, d], capture_output=True, text=True, timeout=30)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.got = json.loads(p.stdout)

    def test_a_tile_sends_the_request_it_was_drawn_with(self):
        self.assertEqual(self.got["tile"], [["/api/sessions/s/allow", {"request": "A"}],
                                            ["/api/sessions/s/session", {"request": "A"}],   # Allow for this session (#4980)
                                            ["/api/sessions/s/deny", {"request": "A"}]])

    def test_buttons_carry_their_request(self):
        for name in ("sessions.js", "askcard.js"):
            with open(os.path.join(WEB, name)) as f:
                buttons = [x for x in f.read().split("<button")[1:] if 'data-act="allow"' in x or 'data-act="deny"' in x]
            self.assertEqual(len(buttons), 2, name)
            for b in buttons:
                self.assertIn('data-request="${esc(p.request)}"', b.split("</button>")[0], name)
        with open(os.path.join(WEB, "askcard.js")) as f:
            self.assertIn("sessionButton(p)", f.read())     # act.js's, with its request (#4980)

    def test_an_answer_closes_its_own_card_only(self):
        self.assertEqual((self.got["first"], self.got["next"], self.got["after"]), (["A"], ["B"], ["B"]))
        self.assertEqual(self.got["toasts"], ["Allowed"])       # not "answered at the computer"

    def test_a_refused_answer_leaves_the_card(self):
        self.assertEqual(self.got["refused"], ["B"])
        self.assertEqual(self.got["gone"], [[], ["The card was answered at the computer"]])


if __name__ == "__main__":
    unittest.main()
