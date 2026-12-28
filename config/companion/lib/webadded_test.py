"""A thread's Task added card (web/addedcard.js, #4484) struck through only for a task that is done or no longer there:
the card comes in the thread at once and the Tasks view's data only with its next look, and a just added task showed
struck until then (#4985). addedcard.js and taskdata.js run in node with api.js and the DOM made up; GET /api/tasks
answers with the tasks the test gives.

    .github/ci/check.py --test config/companion/lib/webadded_test.py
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
export const toast = () => {};
export const post = async () => true;
export const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
""",
    "glyph.js": "export const glyph = () => '';",
    "region.js": "export const hhmm = s => s;",
    "package.json": '{"type": "module"}',
}

PROG = r"""
globalThis.document = { addEventListener() {}, querySelectorAll: () => [] };
let tasks = [], gets = 0;
globalThis.fetch = async path => {
  if (path.startsWith("/api/tasks")) gets++;
  return { ok: true, status: 200, json: async () => ({ tasks, lists: [], version: String(gets) }) };
};
const soon = () => new Promise(r => setTimeout(r, 20));
const dir = process.argv[2], out = {};
const { addedHTML } = await import(dir + "/addedcard.js");
const { load } = await import(dir + "/taskdata.js");
const card = n => ({ kind: "added", from: { kind: "added", tasks: [{ id: "u" + n, number: n, title: "T" + n, undo: "s" + n }] } });
const struck = html => /ad-title[^"]*gone/.test(html);
const t = (n, more = {}) => ({ uid: "u" + n, number: n, title: "T" + n, done: false, ...more });

tasks = [t(8), t(9, { done: true })];
await load();
out.before = gets;
out.justAdded = struck(addedHTML(card(10)));        // not in the data yet: newer than it
await soon();
out.askedAgain = gets > out.before;
tasks = [t(8), t(9, { done: true }), t(10)];
await load();
out.added = struck(addedHTML(card(10)));
out.done = struck(addedHTML(card(9)));
out.open = struck(addedHTML(card(8)));
out.gone = struck(addedHTML(card(5)));              // older than the newest the data has, and not there
tasks = [t(8), t(9, { done: true })];
await load();
out.renamed = addedHTML({ ...card(8), from: { kind: "added", tasks: [{ id: "u8", number: 8, title: "Cut off here", undo: "" }] } });
out.undone = struck(addedHTML(card(10)));           // seen once, then gone
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class AddedCard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        for name in ("addedcard.js", "taskdata.js", "synchold.js", "stepticks.js", "taskbusy.js"):
            shutil.copy(os.path.join(WEB, name), cls.tmp)
        for name, text in STUBS.items():
            with open(os.path.join(cls.tmp, name), "w") as f:
                f.write(text)
        prog = os.path.join(cls.tmp, "prog.mjs")
        with open(prog, "w") as f:
            f.write(PROG)
        run = subprocess.run([NODE, prog, cls.tmp], capture_output=True, text=True, timeout=30)
        if run.returncode:
            raise AssertionError(run.stderr)
        cls.out = json.loads(run.stdout.strip().splitlines()[-1])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_a_just_added_task_is_not_struck_before_the_data_has_it(self):
        self.assertFalse(self.out["justAdded"])
        self.assertTrue(self.out["askedAgain"])

    def test_an_open_task_is_not_struck(self):
        self.assertFalse(self.out["added"])
        self.assertFalse(self.out["open"])

    def test_a_done_task_is_struck(self):
        self.assertTrue(self.out["done"])

    def test_its_title_is_the_tasks_own_now(self):
        self.assertIn(">T8<", self.out["renamed"])
        self.assertNotIn("Cut off", self.out["renamed"])

    def test_a_task_no_longer_there_is_struck(self):
        self.assertTrue(self.out["gone"])
        self.assertTrue(self.out["undone"])


if __name__ == "__main__":
    unittest.main()
