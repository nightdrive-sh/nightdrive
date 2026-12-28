"""The page's list is in the desktop's order (#4896, #4871's): within a due group high first and low last, each in the
user's order, a task moved by hand (X-NIGHTDRIVE-PLACED) in the tier it was dropped in, a tie by number; inside a task
the order alone. The desktop's side is Tasks' own `list --json` (cli.py's by_due) over the files; the page's is
web/taskdata.js's rows() over taskview's /api/tasks answer for the same files, and over that answer without `rank`, as
an older app's copy sends it (by priority alone).

    .github/ci/check.py --test config/companion/lib/taskorder_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = tempfile.mkdtemp(prefix="taskorder-test-")
os.environ["NIGHTDRIVE_TASKS_DIR"] = os.path.join(TMP, "tasks")
sys.path.insert(0, str(HERE))
import taskview  # noqa: E402

NODE = shutil.which("node")
CLI = str(HERE.parents[2] / "plugins/tasks/lib/cli.py")

PROG = r"""
import { readFileSync } from "node:fs";
const D = await import(process.argv[1] + "/taskdata.js");
const api = JSON.parse(readFileSync(process.argv[2], "utf8"));
const order = tasks => {
  Object.assign(D.data, { tasks, lists: api.lists, today: api.today, loaded: true });
  return D.rows("home", new Set(["p"])).map(r => r.task.uid);
};
const old = api.tasks.map(t => { const c = { ...t }; delete c.rank; return c; });
console.log(JSON.stringify({ page: order(api.tasks), old: order(old) }));
"""

# uid: its lines (SUMMARY the uid); X-APPLE-SORT-ORDER is the user's order within a tier
TASKS = {
    "n1": ["PRIORITY:0", "X-APPLE-SORT-ORDER:10", "X-NIGHTDRIVE-NUMBER:1"],
    "l1": ["PRIORITY:9", "X-APPLE-SORT-ORDER:5", "X-NIGHTDRIVE-NUMBER:2"],
    "h1": ["PRIORITY:1", "X-APPLE-SORT-ORDER:30", "X-NIGHTDRIVE-NUMBER:3"],
    "n2": ["PRIORITY:5", "X-APPLE-SORT-ORDER:10", "X-NIGHTDRIVE-NUMBER:4"],     # n1's value: by number after it
    "h2": ["PRIORITY:2", "X-APPLE-SORT-ORDER:20", "X-NIGHTDRIVE-NUMBER:5"],
    # Due tomorrow: a due comes before those without one, whatever its priority
    "d1": ["PRIORITY:9", "DUE;VALUE=DATE:20261211", "X-NIGHTDRIVE-NUMBER:6"],
    # A low one moved among the high ones on the desktop: it stays there, last of them by its value
    "p": ["PRIORITY:9", "X-NIGHTDRIVE-PLACED:high", "X-APPLE-SORT-ORDER:40", "X-NIGHTDRIVE-NUMBER:7"],
    # Inside p: the order alone, the high one after
    "i1": ["PRIORITY:9", "RELATED-TO;RELTYPE=PARENT:p", "X-APPLE-SORT-ORDER:1", "X-NIGHTDRIVE-NUMBER:8"],
    "i2": ["PRIORITY:1", "RELATED-TO;RELTYPE=PARENT:p", "X-APPLE-SORT-ORDER:2", "X-NIGHTDRIVE-NUMBER:9"],
}


def write(path, uid, props):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Test//EN", "BEGIN:VTODO", f"UID:{uid}",
             "DTSTAMP:20261201T080000Z", "CREATED:20261201T080000Z", f"SUMMARY:{uid}", *props,
             "END:VTODO", "END:VCALENDAR"]
    path.write_text("\r\n".join(lines) + "\r\n")


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class PageOrderIsTheDesktops(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(os.environ["NIGHTDRIVE_TASKS_DIR"])
        (root / "home").mkdir(parents=True)
        (root / "home/displayname").write_text("Home\n")
        for uid, props in TASKS.items():
            write(root / f"home/{uid}.ics", uid, props)
        env = {k: v for k, v in os.environ.items() if k not in ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "DISPLAY")}
        env.update(HOME=os.path.join(TMP, "home"), XDG_STATE_HOME=os.path.join(TMP, "state"),
                   XDG_CONFIG_HOME=os.path.join(TMP, "config"))
        p = subprocess.run([sys.executable, CLI, "list", "--json", "--list", "Home"], capture_output=True,
                           text=True, env=env, timeout=60)
        if p.returncode:
            raise AssertionError(p.stderr)
        # The desktop's top level: inside p goes under it there too
        cls.desktop = [t["id"] for t in json.loads(p.stdout)["tasks"] if not t["parent"]]
        web = Path(TMP, "web")
        web.mkdir()
        for name in ("taskdata.js", "region.js", "synchold.js", "stepticks.js", "taskbusy.js"):
            shutil.copy(HERE.parent / "web" / name, web)
        (web / "package.json").write_text('{"type": "module"}')
        api = Path(TMP, "api.json")
        api.write_text(json.dumps(taskview.Files(root).read(now=datetime(2026, 12, 10, 12, 0))))
        p = subprocess.run([NODE, "--input-type=module", "-e", PROG, str(web), str(api)], capture_output=True,
                           text=True, timeout=60)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.got = json.loads(p.stdout)

    def test_the_desktops_order(self):
        self.assertEqual(self.desktop, ["d1", "h2", "h1", "p", "n1", "n2", "l1"])
        top = [u for u in self.got["page"] if u not in ("i1", "i2")]
        self.assertEqual(top, self.desktop)

    def test_inside_a_task_by_the_order_alone(self):
        page = self.got["page"]
        self.assertEqual(page[page.index("p") + 1:page.index("p") + 3], ["i1", "i2"])

    def test_an_old_copy_without_rank_goes_by_priority(self):
        """p, low and placed among the high ones, goes among the low ones: an old app's copy can't know"""
        top = [u for u in self.got["old"] if u not in ("i1", "i2")]
        self.assertEqual(top, ["d1", "h2", "h1", "n1", "n2", "l1", "p"])


if __name__ == "__main__":
    unittest.main()
