#!/usr/bin/env python3
"""tasks_list's short form (#4717, brief.py): run with `.github/ci/check.py --test plugins/tasks/lib/brief_test.py`.
A project's 160 open tasks came to over 100 000 characters with no note, past what Claude Code takes from a tool. A list
of 200 tasks in the short form stays under 30 000 characters (a quarter of the whole form), each row keeps what says
where it stands, the whole form is as it was, and note_chars 0 and last_chars cut what they say."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import brief  # noqa: E402

TASKS = 200
BRIEF_MAX = 30_000      # 150 characters a task: the PM's real list was 150 on average (24 842 for 166)

# 200 tasks as a project has them: titles of 40 to 120 characters (80 on average), with Finnish letters; half inside
# another, every one due, a kind on each and a priority on a third, a few waiting or with a step of the user's own
MAKE = r"""
import sys
import cli
for i in range(int(sys.argv[1])):
    title = ("Tehtävä %d: " % i + "korjaa näkymä, joka ylittää rajan ja jättää rivit näkymättä " * 3)[:40 + (i * 7) % 81]
    argv = ["add", "--json", "--list", "Nightdrive", "--due", "2026-12-%02d" % (8 + i % 20),
            "--kind", ("bug", "feature", "idea")[i % 3]]
    if i % 3 == 0:
        argv += ["--priority", "high"]
    if i % 2 and i > 1:
        argv += ["--parent", "1"]
    if i % 25 == 0:
        argv += ["--waiting", "a test on the Mac before it lands"]
    argv += ["--note", "A long plan. " * 80, title]
    cli.main(argv)
cli.main(["edit", "--json", "--step", "Restart Quickshell once it lands", "--cmd", "nightdrive restart", "2"])
"""


class Size(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(home / "tasks"), XDG_STATE_HOME=str(home / "state"),
                        XDG_CONFIG_HOME=str(home / "config"), NIGHTDRIVE_TASKS_NO_SIGNALS="1")

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *argv):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                           env=self.env, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_two_hundred(self):
        made = subprocess.run([sys.executable, "-c", MAKE, str(TASKS)], capture_output=True, text=True, cwd=HERE,
                              env=dict(self.env, PYTHONPATH=str(HERE)), timeout=120)
        self.assertEqual(made.returncode, 0, made.stderr)
        out = self.cli("list", "--json", "--brief", "--list", "Nightdrive")
        whole = self.cli("list", "--json", "--list", "Nightdrive", "--note-chars", "0")
        data = json.loads(out)
        self.assertEqual(data["count"], TASKS)
        self.assertLess(len(out), BRIEF_MAX, "%d characters for %d tasks" % (len(out), TASKS))
        self.assertLess(len(out) * 4, len(whole), "a quarter of the whole form")
        self.assertEqual(out.count("\n"), 1, "one line, without the indent")
        rows = {r["number"]: r for r in data["tasks"]}
        self.assertEqual(set(rows), set(range(1, TASKS + 1)))
        self.assertEqual(rows[4]["parent"], 1, "the parent by its number")
        r = rows[2]
        self.assertEqual(r["steps"], ["Restart Quickshell once it lands"])
        self.assertEqual(r["kind"], "feature")
        self.assertNotIn("list", r, "one list listed: its name once, not on each row")
        self.assertNotIn("note", r)
        self.assertNotIn("id", r)
        self.assertNotIn("overdue", rows[1], "due and now tell it: the size can't grow with the date (#5476)")
        self.assertEqual(rows[1]["waiting"], "a test on the Mac before it lands")
        self.assertEqual(rows[1]["priority"], "high")
        long = max(data["tasks"], key=lambda t: len(t["title"]))
        self.assertEqual(len(long["title"]), brief.TITLE_CHARS + 1, "cut, with its …")
        self.assertEqual(data["lists"], [{"name": "Nightdrive", "open": TASKS}])
        # Every list: each row says its list
        everywhere = json.loads(self.cli("list", "--json", "--brief"))
        self.assertEqual({t.get("list") for t in everywhere["tasks"]}, {"Nightdrive"})
        # The whole form is as it was: the id, the note cut to none, the session's fields
        first = json.loads(whole)["tasks"][0]
        for key in ("id", "list_id", "session", "last", "last_before", "created", "order", "seen", "outside"):
            self.assertIn(key, first)
        self.assertEqual(first["note"], "", "note_chars 0: no note at all")


class Row(unittest.TestCase):
    FULL = {"id": "8957cf4c-9e8d-40c6-83a9-fcd168449a29", "number": 7, "title": "Ship it", "note": "plan",
            "list": "Work", "list_id": "work", "due": "2026-12-08", "due_label": "Today", "overdue": False,
            "priority": "", "kind": "bug", "done": False, "parent": "", "session": "s1", "last": "x" * 600,
            "last_before": "y" * 600, "waiting": "", "ready": True, "plan_ready": False, "accepted": False,
            "uncommitted": {"count": 3, "folder": "/f", "files": ["a", "b", "c"]}, "seen": None, "waits_for": [42],
            "steps": [{"text": "Run it", "cmd": "x", "done": ""}, {"text": "Done one", "cmd": "", "done": "2026"}],
            "to_land": 2, "land_word": "Land in dev"}

    def test_row(self):
        r = brief.row(self.FULL, {}, {"s1": {"running": False, "status": "done", "at": 5}})
        self.assertEqual(r, {"number": 7, "title": "Ship it", "list": "Work", "due": "2026-12-08", "kind": "bug",
                             "ready": True, "waits_for": [42], "steps": ["Run it"], "land": "Land in dev",
                             "uncommitted": 3, "run": "replied", "last": "x" * brief.LAST_CHARS + "…"})
        self.assertEqual(brief.row(self.FULL, {}, {}, last_chars=0).get("last"), None)

    def test_run_state(self):
        self.assertEqual(brief.run_state(None, None), "")
        self.assertEqual(brief.run_state({"running": True, "ask": None}, None), "working")
        self.assertEqual(brief.run_state({"running": True, "ask": {"tool": "AskUserQuestion"}}, None), "asks")
        self.assertEqual(brief.run_state({"running": True, "ask": {"tool": "Bash"}}, None), "permission")
        self.assertEqual(brief.run_state({"running": False, "queued": 1, "status": "done"}, None), "queued")
        self.assertEqual(brief.run_state({"status": "error"}, None), "failed")
        self.assertEqual(brief.run_state({"status": "cancelled"}, None), "stopped")
        self.assertEqual(brief.run_state({"status": "done", "at": 10}, {"at": 5}), "replied", "read before it ended")
        self.assertEqual(brief.run_state({"status": "done", "at": 10}, {"at": 10}), "", "its reply read")
        st = {"s": {"running": False, "status": "done", "at": 10, "waits": True}}
        run = lambda **kw: brief.row(dict({"number": 1, "title": "T", "session": "s", "last": "Reading"}, **kw), {}, st).get("run")
        self.assertEqual(run(), "background")
        for kw in ({"last": "✅ Valmis: #1"}, {"waiting": "a choice"}, {"ready": True}, {"plan_ready": True}, {"to_land": 1}):
            self.assertEqual(run(**kw), "replied", kw)

    def test_last_chars_whole_form(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        with tempfile.TemporaryDirectory() as tmp:
            env.update(HOME=tmp, NIGHTDRIVE_TASKS_DIR=tmp + "/tasks", XDG_STATE_HOME=tmp + "/state",
                       XDG_CONFIG_HOME=tmp + "/config", NIGHTDRIVE_TASKS_NO_SIGNALS="1")
            run = lambda *a: subprocess.run([sys.executable, str(HERE / "cli.py"), *a], capture_output=True,
                                            text=True, env=env, timeout=30)
            self.assertEqual(run("add", "--note", "a plan", "One").returncode, 0)
            p = run("list", "--json", "--last-chars", "5", "--note-chars", "3")
            self.assertEqual(p.returncode, 0, p.stderr)
            t = json.loads(p.stdout)["tasks"][0]
            self.assertEqual((t["note"], t["last"], t["last_before"]), ("a p…", "", ""))


if __name__ == "__main__":
    unittest.main()
