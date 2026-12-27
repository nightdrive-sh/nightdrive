"""Companion's question panel (web/question.js) sends a multiple choice with nothing picked as "None of these" (#5737),
as the desk's card does (kit/ClaudePermit.qml), and a single choice left open keeps Send off. The module runs in node
with what it imports made up.

    .github/ci/check.py --test config/companion/lib/webquestion_test.py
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
    "api.js": """
export const store = { state: null }, posts = [];
export const post = async (path, body) => { posts.push(body); return false; };   // refused: no timer left running
export const esc = String, toast = () => {}, sheet = () => {}, subscribe = () => {};
""",
    "icons.js": "export const icon = () => '';",
    "compose.js": "export const compose = () => {};",
    "namedpics.js": "export const namedHTML = () => '';",
    "taskrefs.js": "export const linked = String;",
    "returnto.js": "export const returning = () => {}, returningToo = () => {};",
    "markdown.js": "export const markdown = String, liftCommands = String;",
    "package.json": '{"type": "module"}',
}

PROG = r"""
globalThis.CSS = { escape: String };
globalThis.document = { querySelector: () => null, querySelectorAll: () => [] };
const dir = process.argv[1], out = {};
const A = await import(dir + "/api.js"), Q = await import(dir + "/question.js");
const opts = (...l) => l.map(label => ({ label }));
const s = { id: "s", question: { request: "R", questions: [
  { question: "One?", options: opts("A", "B") }, { question: "Any?", multiSelect: true, options: opts("X", "Y") }] } };
A.store.state = { sessions: [s] };
const box = { dataset: { id: "s", request: "R" }, scrollTop: 0, parentElement: document };
const tap = dataset => Q.questionClick({ target: { closest: q => q === ".qs" ? box : { dataset } } });
const off = () => / disabled>/.test(Q.questionHTML(s).split('data-send="1"')[1]);
out.open = off();
tap({ q: "0", o: "1" });
out.picked = off();
tap({ send: "1" });
await new Promise(r => setTimeout(r, 5));
tap({ q: "1", o: "0" }); tap({ q: "1", o: "1" });
tap({ send: "1" });
out.sent = A.posts.map(p => p.answers);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class EmptyMultipleChoice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(os.path.join(WEB, "question.js"), d)
            for name, text in STUBS.items():
                with open(os.path.join(d, name), "w") as f:
                    f.write(text)
            p = subprocess.run([NODE, "--input-type=module", "-e", PROG, d], capture_output=True, text=True, timeout=30)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.got = json.loads(p.stdout)

    def test_send_waits_for_the_single_choice_only(self):
        self.assertEqual((self.got["open"], self.got["picked"]), (True, False))

    def test_nothing_picked_is_said_in_words(self):
        self.assertEqual(self.got["sent"], [{"One?": "B", "Any?": "None of these"}, {"One?": "B", "Any?": "X, Y"}])


if __name__ == "__main__":
    unittest.main()
