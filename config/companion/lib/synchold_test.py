"""The page doesn't draw the app's copy half way through its Hub sync (web/synchold.js, #5239): while the answer says
`sync.syncing`, the Tasks view's data keeps what it shows and its version, and takes the copy once the pull is through.
A page with nothing yet, a read asked for whole (after a change made here) and a hold past its most are taken at once.

    .github/ci/check.py --test config/companion/lib/synchold_test.py
"""
import json
import os
import shutil
import subprocess
import unittest

NODE = shutil.which("node")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

# Answers in order from a fake fetch; each step prints what the data holds after a load. Date.now is the script's own
PROG = r"""
let now = 1000000;
Date.now = () => now;
const answers = [];
globalThis.fetch = async (url) => {
  const a = answers.shift();
  return { ok: true, json: async () => ({ ...a, asked: url }) };
};
const D = await import(process.argv[1] + "/taskdata.js");
const task = n => ({ uid: "u" + n, number: n, title: "t" + n, list: "l", done: false });
const answer = (version, n, syncing) => ({ version, tasks: [...Array(n).keys()].map(task), lists: [], today: "",
                                           source: "app", sync: { reach: "reachable", pending: 0, syncing } });
const out = [];
const step = async (name, a, after = 0) => {
  now += after;
  answers.push(a);
  await D.load();
  out.push({ name, tasks: D.data.tasks.length, version: D.data.version, syncing: !!D.data.sync?.syncing });
};
await step("first", answer("v1", 2, true));                 // nothing shown yet: as it is
await step("half", answer("v2", 3, true), 1000);            // held
await step("more", answer("v3", 4, true), 1000);            // still held
await step("through", answer("v4", 5, false), 1000);        // the synced copy at once
await step("again", answer("v5", 6, true), 1000);           // held again
D.data.version = "";                                        // a change made here: the next read is asked whole
await step("whole", answer("v6", 7, true), 1000);           // never held
await step("long", answer("v7", 8, true), 1000);            // held ...
await step("long2", answer("v8", 9, true), 19000);          // ... 19 s on: still
await step("long3", answer("v9", 10, true), 2000);          // past 20 s: shown, for a long sync's progress
await step("old app", { ...answer("v10", 11, false), sync: { reach: "reachable", pending: 0 } }, 1000);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class SyncHoldTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = subprocess.run([NODE, "--input-type=module", "-e", PROG, WEB], capture_output=True, text=True, timeout=60)
        if run.returncode:
            raise AssertionError(run.stderr)
        cls.steps = {s["name"]: s for s in json.loads(run.stdout)}

    def shown(self, name):
        s = self.steps[name]
        return s["tasks"], s["version"]

    def test_first_answer_is_shown_while_syncing(self):
        self.assertEqual(self.shown("first"), (2, "v1"))

    def test_copy_half_synced_is_held_with_its_version(self):
        self.assertEqual(self.shown("half"), (2, "v1"))
        self.assertEqual(self.shown("more"), (2, "v1"))
        # the line still learns the sync runs: the Tasks view says Syncing…
        self.assertTrue(self.steps["half"]["syncing"])

    def test_synced_copy_is_shown_once_through(self):
        self.assertEqual(self.shown("through"), (5, "v4"))
        self.assertEqual(self.shown("again"), (5, "v4"))

    def test_read_asked_whole_is_never_held(self):
        self.assertEqual(self.shown("whole"), (7, "v6"))

    def test_long_hold_shows_progress(self):
        self.assertEqual(self.shown("long"), (7, "v6"))
        self.assertEqual(self.shown("long2"), (7, "v6"))
        self.assertEqual(self.shown("long3"), (10, "v9"))

    def test_app_without_the_field_holds_nothing(self):
        self.assertEqual(self.shown("old app"), (11, "v10"))


if __name__ == "__main__":
    unittest.main()
