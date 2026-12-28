"""A step ticked on a task's page, without the page (web/taskdata.js tickStep, web/stepticks.js, #6032): quick taps, refused
or not, end as the computer has it; the step meant is the one drawn, though the task's have moved since; a tick on a task
that no look has (done long ago) is let go of in time, so the looks ask for changes only again. In node, the computer
made up. The page itself: webstepticks_test.py.

    .github/ci/check.py --test config/companion/lib/stepticks_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
NODE = shutil.which("node")

RUN = r"""
const asked = [];
let tasks = [], refuse = [], now = Date.now();
Date.now = () => now;
const S = (id, done = "") => ({ id, text: id, cmd: "", done });
globalThis.fetch = async (path, o) => {
  asked.push(path);
  const answer = (status, j) => ({ ok: status === 200, status, json: async () => structuredClone(j) });
  if (!path.endsWith("/step")) return answer(200, { version: "v1", source: "app", tasks: tasks.filter(t => !t.old) });
  await new Promise(r => setTimeout(r, 5));
  if (refuse.shift()) return answer(503, { error: "off" });
  const b = JSON.parse(o.body), t = tasks.find(t => t.uid === b.uid), s = t.steps.find(s => s.id === b.step.id);
  s.done = b.on ? "20261226T220000Z" : "";
  return answer(200, { task: t });
};
const d = await import("./taskdata.js");
const done = uid => [d.data.tasks, d.old].map(l => l.find(t => t.uid === uid)).find(Boolean).steps.map(s => !!s.done);
const fresh = async (...ids) => { tasks = [{ uid: "a", steps: ids.map(i => S(i)) }]; d.data.version = ""; await d.load(); };
const quick = async (...off) => {
  await fresh("x"); refuse = off;
  const first = d.tickStep("a", S("x"), 0, true).catch(() => {}), shown = done("a")[0];
  await Promise.all([first, d.tickStep("a", S("x"), 0, false).catch(() => {})]);
  return [shown, done("a")[0], !!tasks[0].steps[0].done];
};
const out = { both: await quick(true, true), second: await quick(false, true), first: await quick(true, false), none: await quick() };
// Drawn as A, B, C; A has gone since: B's box is B
now += 200000;
await fresh("B", "C");
await d.tickStep("a", S("B"), 1, true);
out.moved = done("a");
out.gone = await d.tickStep("a", S("A"), 0, true).catch(e => e.message);
// Done long ago: in no look
const long = { uid: "z", old: true, steps: [S("x")] };
tasks.push(long); d.old.push(structuredClone(long));
await d.tickStep("z", S("x"), 0, true);
out.old = done("z");
now += 121000;
await d.load();
asked.length = 0;
await d.load();
out.asked = asked;
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "needs node")
class StepTicks(unittest.TestCase):
    def test_ticks(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("taskdata.js", "region.js", "synchold.js", "stepticks.js", "taskbusy.js"):
                shutil.copy(WEB / name, d)
            (Path(d) / "package.json").write_text('{"type": "module"}')
            (Path(d) / "run.js").write_text(RUN)
            p = subprocess.run([NODE, "run.js"], cwd=d, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        s = json.loads(p.stdout)
        # [the first tap at once, what shows after both, what the computer has]
        self.assertEqual(s["both"], [True, False, False])
        self.assertEqual(s["second"], [True, True, True])
        self.assertEqual(s["first"], [True, False, False])
        self.assertEqual(s["none"], [True, False, False])
        self.assertEqual(s["moved"], [True, False])
        self.assertEqual(s["gone"], "That step isn't on the task any more")
        self.assertEqual(s["old"], [True])
        self.assertEqual(s["asked"], ["/api/tasks?since=v1"])


if __name__ == "__main__":
    unittest.main()
