#!/usr/bin/env python3
"""A project archived (#3945): `.github/ci/check.py --test plugins/tasks/lib/archive_test.py`. The mark is a file in
the list's folder (so the Hub syncs it), archiving unpins, an archived list can't be pinned, its tasks leave Today and
Upcoming but not the list's own view, and `tasks restore` undoes it all."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
NODE = shutil.which("node")


def status(calls):
    """Each [function, args…] of app/Status.js, run under Node: their results in order"""
    src = (HERE.parent / "app/Status.js").read_text(encoding="utf-8").replace(".pragma library", "")
    prog = src + "\nconst calls = " + json.dumps(calls) + ";\n" \
        + "process.stdout.write(JSON.stringify(calls.map(c => eval(c[0])(...c.slice(1)))))\n"
    p = subprocess.run([NODE, "-"], input=prog, capture_output=True, text=True, timeout=30)
    if p.returncode:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout)


class Archive(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        self.data = home / "tasks"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(self.data), XDG_STATE_HOME=str(home / "state"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1")
        for name in ("Alpha", "Beta"):
            self.ok("list-new", name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env=self.env, timeout=30)

    def ok(self, *argv):
        p = self.run_cli(argv[0], "--json", *argv[1:])
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def lists(self):
        return {l["name"]: (l["archived"], l["pinned"]) for l in self.ok("lists")}

    def test_archive_is_a_file_and_unpins(self):
        self.ok("list-pin", "Alpha")
        r = self.ok("list-archive", "Alpha")
        self.assertTrue(r["archived"])
        self.assertEqual((self.data / "alpha/archived").read_text().strip(), date.today().isoformat())
        self.assertEqual(self.lists(), {"Alpha": (True, 0), "Beta": (False, 0)})
        self.ok("list-archive", "--off", "Alpha")
        self.assertEqual(self.lists()["Alpha"], (False, 0))

    def test_undo_gives_the_pin_back(self):
        self.ok("list-pin", "Alpha")
        r = self.ok("list-archive", "Alpha")
        self.ok("restore", r["undo"])
        self.assertEqual(self.lists()["Alpha"], (False, 1))

    def test_the_day(self):
        self.ok("list-archive", "Alpha")
        day = lambda: {l["name"]: l["archived_at"] for l in self.ok("lists")}
        self.assertEqual(day(), {"Alpha": date.today().isoformat(), "Beta": ""})
        # Archived all the same when the file holds something else
        (self.data / "alpha/archived").write_bytes(b"\xff yes")
        self.assertEqual(day()["Alpha"], "")
        self.assertTrue(self.lists()["Alpha"][0])

    def test_archived_cant_be_pinned(self):
        self.ok("list-archive", "Beta")
        self.assertEqual(self.run_cli("list-pin", "Beta").returncode, 1)
        self.assertEqual(self.run_cli("list-look", "--pinned", "yes", "Beta").returncode, 1)
        # Back from the archive and pinned in one change (Claude's tasks_list_look)
        r = self.ok("list-look", "--archived", "no", "--pinned", "yes", "Beta")
        self.assertEqual((r["archived"], r["pinned"]), (False, 1))
        r = self.ok("list-look", "--archived", "yes", "Beta")
        self.assertEqual((r["archived"], r["pinned"]), (True, 0))

    def test_tasks_leave_today_and_upcoming(self):
        self.ok("add", "--list", "Alpha", "--due", "today", "One")
        self.ok("add", "--list", "Beta", "--due", "today", "Two")
        self.ok("list-archive", "Alpha")
        titles = lambda *a: [t["title"] for t in self.ok("list", *a)["tasks"]]
        self.assertEqual(titles("--view", "today"), ["Two"])
        self.assertEqual(titles("--view", "upcoming"), ["Two"])
        self.assertEqual(titles("--list", "Alpha", "--view", "today"), ["One"])
        self.assertEqual(sorted(titles()), ["One", "Two"])



@unittest.skipUnless(NODE, "needs node to run app/Status.js")
class Window(unittest.TestCase):
    """The window's side (app/Status.js): the sidebar and Today leave an archived project out"""

    LISTS = [{"id": f"p{i}", "name": f"P{i}", "pinned": 1 if i == 0 else 0, "archived": i == 6, "open": 1}
             for i in range(7)]

    def ids(self, fold):
        return [r.get("id", r["kind"]) for r in status([["projectRows", self.LISTS, fold]])[0]]

    def test_sidebar(self):
        # Six not archived: over FOLD_OVER, so the rest fold; the archived one counts for nothing and shows nowhere
        self.assertEqual(self.ids({"open": True, "keep": ""}), ["p0", "more", "p1", "p2", "p3", "p4", "p5"])
        # ⌘K went to it: it shows last, until another view is picked
        self.assertEqual(self.ids({"open": False, "keep": "p6"}), ["p0", "more", "p6"])
        few = [dict(l, archived=l["id"] != "p0") for l in self.LISTS]
        self.assertEqual([r["id"] for r in status([["projectRows", few, None]])[0]], ["p0"])

    def test_the_row_and_its_page(self):
        lists = [dict(l, archived=l["id"] in ("p2", "p5", "p6"), archived_at={"p5": "2026-12-01", "p6": "2026-12-20"}.get(l["id"], ""))
                 for l in self.LISTS]
        tasks = [{"id": "a", "list_id": "p6", "done": False}, {"id": "b", "list_id": "p6", "done": False, "parent": "a"},
                 {"id": "c", "list_id": "p1", "done": False}]
        now = ["2026-12-24", "2026-12-24T09:30", None]
        some, none, page, own = status([["sources", tasks, lists, {}, *now],
                                        ["sources", tasks, [dict(l, archived=False) for l in lists], {}, *now],
                                        ["archivedRows", lists, tasks],
                                        ["shown", {"kind": "archived"}, tasks, {}, *now[:2], lists]])
        # Last of the projects, before Done; none archived, no row
        self.assertEqual([(r["kind"], r["count"]) for r in some[-2:]], [("archived", 3), ("done", "")])
        # With a More: the last under it, out of sight while it is closed but for its own page on show
        many = [dict(l, id=f"q{i}", archived=False) for i, l in enumerate(self.LISTS[1:])] + lists
        folds = [{"open": True, "keep": ""}, {"open": False, "keep": ""}, {"open": False, "keep": ".archived"}]
        rows = [[r["kind"] for r in x][-3:] for x in status([["sources", tasks, many, {}, *now[:2], f] for f in folds])]
        self.assertEqual(rows, [["list", "archived", "done"], ["list", "more", "done"], ["more", "archived", "done"]])
        self.assertNotIn("archived", [r["kind"] for r in none])
        # The latest first, one without its day last; the count is its page's own rows (#5850)
        self.assertEqual([(r["id"], r["at"], r["count"]) for r in page], [("p6", "2026-12-20", 1), ("p5", "2026-12-01", 0), ("p2", "", 0)])
        self.assertEqual(own, [])

    def test_today(self):
        tasks = [{"id": "a", "list_id": "p6", "done": False, "due": "2026-11-30"},
                 {"id": "b", "list_id": "p1", "done": False, "due": "2026-11-30"},
                 {"id": "c", "list_id": "p6", "done": False, "due": None}]
        rows = status([["sources", tasks, self.LISTS, {}, "2026-11-30", "2026-11-30T09:30", None],
                       ["shown", {"kind": "today"}, tasks, {}, "2026-11-30", "2026-11-30T09:30", self.LISTS],
                       ["shown", {"kind": "list", "id": "p6"}, tasks[2:], {}, "2026-11-30", "2026-11-30T09:30",
                        self.LISTS]])
        self.assertEqual(next(r["count"] for r in rows[0] if r["kind"] == "today"), 1)
        self.assertEqual([t["id"] for t in rows[1]], ["b"])
        # Its own view still has its tasks (the one without a due here, as dayLabel isn't a function under Node)
        self.assertEqual([t["id"] for t in rows[2]], ["c"])


if __name__ == "__main__":
    unittest.main()
