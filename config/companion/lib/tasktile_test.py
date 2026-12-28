"""The home's Tasks tile lists what the desktop's Needs you lists (#4283): the same tasks in the same order, for the
demo's tasks. The desktop's side is Tasks' own `list --json` over the demo's files with its window's Status.js
(shell.qml: innerCounts, state, shown on Needs you); the page's is web/taskstatus.js's needsRows over the demo's
/api/tasks answer (taskview_demo) and its computer's part (tasklive.Demo), as the tile draws it. With the computer off
(no live part) the tile still has what the files say: waiting for you, Ready, a plan. Its Today lists Today's top
rows (#4987), the same as the window's.

    .github/ci/check.py --test config/companion/lib/tasktile_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sharedjs  # noqa: E402
import tasklive  # noqa: E402
import taskview_demo  # noqa: E402

NODE = shutil.which("node")
LIB = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(LIB), "web")
CLI = os.path.join(sharedjs.REPO, "plugins/tasks/lib/cli.py")

# Both sides in one node run: argv[1] the folder with the page's modules, argv[2] the inputs' JSON file
PROG = r"""
import { readFileSync } from "node:fs";
const dir = process.argv[1], input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const S = await import(dir + "/shared/Status.js");
const N = await import(dir + "/shared/Nest.js");
const D = await import(dir + "/taskdata.js"), P = await import(dir + "/taskstatus.js");
const out = {};

// The desktop's Needs you (shell.qml): cli.py's rows, with what its sessions and branches say as cli.py would have
// them (its last line, the branch to land), here from the demo's live part
function desktop(live) {
  const rows = input.cli.tasks.map(t => {
    const land = live.lands[String(t.number)];
    return { ...t, last: live.last[t.id] || t.last, last_before: live.last_before[t.id] || t.last_before,
             seen: live.seen[t.id] || t.seen, to_land: land ? land.to_land : 0, land_word: land ? land.land_word : "",
             land_at: land ? land.land_at : 0 };
  });
  const counts = S.innerCounts(rows), states = {};
  for (const t of rows) states[t.id] = S.state(t, live.sessions, live.runs, counts);
  const needs = S.shown({ kind: "needs", name: "Needs you" }, rows, states, input.cli.now.slice(0, 10),
                        input.cli.now, input.cli.lists).map(t => [t.number, S.labelWith(states[t.id])]);
  // Today's top rows, as its window shows them with nothing opened: what the tile has on Today (#4987)
  const td = { kind: "today", name: "Today" };
  const today = N.nest(S.shown(td, rows, states, input.cli.now.slice(0, 10), input.cli.now, input.cli.lists),
                       td, rows, {}).filter(t => !t.depth).map(t => t.number);
  return { needs, today };
}

// The page's: the tile's rows from the view's data, with the computer's part fetched as the page does
async function page(live) {
  Object.assign(D.data, { tasks: input.api.tasks, lists: input.api.lists, today: input.api.today, loaded: true });
  globalThis.fetch = async () => live ? { ok: true, json: async () => live } : { ok: false, status: 502 };
  await P.loadLive();
  // the computer gone, not one look that failed: its last answer stays a while (#5890)
  if (!live) { const now = Date.now; Date.now = () => now() + 11000; await P.loadLive(); Date.now = now; }
  const m = P.model();
  return { needs: P.needsRows(m).map(t => [t.number, S.labelWith(m.states[t.id])]), today: P.todayRows(m).map(t => t.number) };
}

const none = { sessions: [], runs: {}, seen: {}, last: {}, last_before: {}, lands: {} };
out.desktop = desktop({ ...none, ...input.live });
out.page = await page(input.live);
out.desktopOff = desktop(none);
out.pageOff = await page(null);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class TileMatchesNeedsYou(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = cls.tmp.name
        demo = taskview_demo.Demo()
        cls.addClassCleanup(demo.dir.cleanup)
        # The page's modules as served, beside the desktop's shared ones under shared/
        web = os.path.join(tmp, "web")
        os.makedirs(os.path.join(web, "shared"))
        for name in ("taskdata.js", "taskstatus.js", "region.js", "synchold.js", "stepticks.js", "taskbusy.js"):
            shutil.copy(os.path.join(WEB, name), web)
        for name in sharedjs.FILES:
            with open(os.path.join(web, name), "wb") as f:
                f.write(sharedjs.served(name))
        with open(os.path.join(web, "package.json"), "w") as f:
            f.write('{"type": "module"}')
        # The desktop's list over the same files, in a throwaway home
        home = os.path.join(tmp, "home")
        os.makedirs(home)
        env = {k: v for k, v in os.environ.items() if k not in ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "DISPLAY")}
        env.update(HOME=home, NIGHTDRIVE_TASKS_DIR=str(demo.root))
        p = subprocess.run([sys.executable, CLI, "list", "--json", "--view", "all"], capture_output=True,
                           text=True, env=env, timeout=60)
        if p.returncode:
            raise AssertionError(p.stderr)
        inputs = {"cli": json.loads(p.stdout), "api": demo.read(), "live": tasklive.Demo(demo).read()}
        path = os.path.join(tmp, "in.json")
        with open(path, "w") as f:
            json.dump(inputs, f)
        p = subprocess.run([NODE, "--input-type=module", "-e", PROG, web, path], capture_output=True, text=True,
                           timeout=60)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.got = json.loads(p.stdout)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_same_tasks_in_the_same_order(self):
        desk = [n for n, _ in self.got["desktop"]["needs"]]
        self.assertTrue(desk, "the demo has tasks in Needs you")
        self.assertEqual([n for n, _ in self.got["page"]["needs"]], desk)
        # and in the same states, by the window's words (the tile's rows are the Tasks view's, which says them)
        self.assertEqual(self.got["page"]["needs"], self.got["desktop"]["needs"])

    def test_states(self):
        # 4108 a terminal's session said waits, 4104 a branch to land, 4111 Ready, 4107 a plan, 4101 a reply
        # unread, 4105 a permission asked
        self.assertEqual(dict(map(tuple, self.got["page"]["needs"])), {4108: "", 4104: "Land?", 4111: "Review", 4107: "Plan ready",
                                                             4101: "Your turn", 4105: "Wants permission"})

    def test_computer_off(self):
        off = [n for n, _ in self.got["pageOff"]["needs"]]
        self.assertEqual(off, [n for n, _ in self.got["desktopOff"]["needs"]])
        # what the files say stays: waiting, Ready (4104's own ready too), the plan; the sessions' go
        self.assertEqual(set(off), {4108, 4104, 4111, 4107})
        self.assertEqual(dict(map(tuple, self.got["pageOff"]["needs"])), {4108: "", 4104: "Review", 4111: "Review", 4107: "Plan ready"})

    def test_today(self):
        # The tile's Today (#4987) lists Today's top rows: the window's, in its order, live or not
        desk = self.got["desktop"]["today"]
        self.assertTrue(desk, "the demo has tasks due today")
        self.assertEqual(self.got["page"]["today"], desk)
        self.assertEqual(self.got["pageOff"]["today"], self.got["desktopOff"]["today"])


if __name__ == "__main__":
    unittest.main()
