#!/usr/bin/env python3
"""A task's due moved later takes its open tasks inside along (#4209, carry.py): `.github/ci/check.py --test
plugins/tasks/lib/carry_test.py`. Those due before the new day go to it, keeping their time; those due on it or later,
done or with no due stay; a due moved earlier moves none; one restore puts them all back."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent


def day(n):
    return (date.today() + timedelta(days=n)).isoformat()


class Carry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("XDG_", "NIGHTDRIVE_")) and k != "CLAUDECODE"}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env=self.env, timeout=30, stdin=subprocess.DEVNULL)

    def ok(self, *argv):
        p = self.run_cli(argv[0], "--json", *argv[1:])
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def add(self, title, due, parent=None):
        return self.ok("add", *(["--parent", str(parent["number"])] if parent else []), "--due", due, title)

    def dues(self):
        return {t["title"]: t["due"] for t in self.ok("list", "--view", "all")["tasks"]}

    def effort(self):
        """#2746's case: the effort due today, its pieces late, today, at a time, later, done, and one a level down"""
        top = self.add("Effort", day(0))
        self.add("Late", day(-1), top)
        self.add("Today", day(0), top)
        self.add("At ten", day(0) + " 10:00", top)
        self.add("Far", day(5), top)
        done = self.add("Done", day(-1), top)
        self.ok("done", str(done["number"]))
        mid = self.ok("add", "--parent", str(top["number"]), "Middle")
        self.ok("edit", "--no-due", str(mid["number"]))
        self.add("Deep", day(-2), mid)
        return top

    def test_moved_later_takes_those_due_before_along(self):
        top = self.effort()
        before = self.dues()
        r = self.ok("edit", "--due", day(2), str(top["number"]))
        self.assertEqual(r["carried"], 4)
        d = self.dues()
        self.assertEqual((d["Late"], d["Today"], d["Deep"]), (day(2),) * 3)
        self.assertEqual(d["At ten"], day(2) + "T10:00", "its own time is kept")
        self.assertEqual((d["Far"], d["Done"], d["Middle"]), (day(5), day(-1), None), "later, done and no due stay")
        # One undo puts every one back
        self.ok("restore", r["undo"])
        self.assertEqual(self.dues(), before)

    def test_shell_says_how_many(self):
        top = self.effort()
        self.assertIn("+4 tasks inside", self.run_cli("edit", "--due", day(1), str(top["number"])).stdout)

    def test_snooze_takes_them_along(self):
        top = self.effort()
        r = self.ok("snooze", "--until", "tomorrow", str(top["number"]))
        self.assertEqual(r["carried"], 4)
        self.assertEqual(self.dues()["Late"], day(1))

    def test_stdin_edit_as_due_panel(self):
        top = self.effort()
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), "edit", "--json", "--stdin"], capture_output=True,
                           text=True, env=self.env, timeout=30,
                           input=json.dumps({"id": top["id"], "day": day(3), "time": ""}))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["carried"], 4)
        self.assertEqual(self.dues()["Today"], day(3))

    def test_earlier_or_none_moves_nothing(self):
        top = self.effort()
        before = self.dues()
        self.assertEqual(self.ok("edit", "--due", day(-1), str(top["number"]))["carried"], 0)
        self.assertEqual(self.ok("edit", "--no-due", str(top["number"]))["carried"], 0)
        self.assertEqual({k: v for k, v in self.dues().items() if k != "Effort"},
                         {k: v for k, v in before.items() if k != "Effort"})

    def test_other_changes_say_none(self):
        top = self.effort()
        self.assertEqual(self.ok("edit", "--title", "Renamed", str(top["number"]))["carried"], 0)


if __name__ == "__main__":
    unittest.main()
