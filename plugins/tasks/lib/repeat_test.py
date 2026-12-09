#!/usr/bin/env python3
"""Repeating tasks (#4181): `check.py --test plugins/tasks/lib/repeat_test.py`. The rules' next days, the month's end
(31 → February → 31 again), a leap day, and the command: the user's Done leaves the done time in Done and adds the next
with the same title, list and note, Claude's done makes none, Undo takes the next away, --repeat "" stops it."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import repeat  # noqa: E402
from ics import Task  # noqa: E402


class Rules(unittest.TestCase):
    def test_parse(self):
        due = date(2026, 12, 24)    # a Thursday
        self.assertEqual(repeat.parse("monthly:1"), "monthly:1")
        self.assertEqual(repeat.parse("Weekly: Monday"), "weekly:mon")
        self.assertEqual(repeat.parse("yearly:12-24"), "yearly:12-24")
        self.assertEqual(repeat.parse("yearly:2-29"), "yearly:02-29")
        self.assertEqual(repeat.parse("monthly", due), "monthly:24")
        self.assertEqual(repeat.parse("weekly", datetime(2026, 12, 24, 9, 0)), "weekly:thu")
        self.assertEqual(repeat.parse("yearly", due), "yearly:12-24")
        self.assertEqual(repeat.parse(""), "")
        for bad in ("monthly:0", "monthly:32", "weekly:xyz", "yearly:02-30", "yearly:13-01", "daily", "monthly:1st"):
            with self.assertRaises(ValueError, msg=bad):
                repeat.parse(bad)

    def test_monthly(self):
        self.assertEqual(repeat.next_due("monthly:1", date(2026, 12, 1)), date(2027, 1, 1))
        # Due before the rule's day in its month: later the same month
        self.assertEqual(repeat.next_due("monthly:15", date(2026, 12, 1)), date(2026, 12, 15))

    def test_month_end(self):
        d, seen = date(2027, 1, 31), []
        for _ in range(4):
            d = repeat.next_due("monthly:31", d)
            seen.append(d)
        self.assertEqual(seen, [date(2027, 2, 28), date(2027, 3, 31), date(2027, 4, 30), date(2027, 5, 31)])
        self.assertEqual(repeat.next_due("monthly:30", date(2028, 1, 30)), date(2028, 2, 29))    # a leap year
        self.assertEqual(repeat.next_due("monthly:29", date(2027, 2, 28)), date(2027, 3, 29))

    def test_weekly(self):
        self.assertEqual(repeat.next_due("weekly:mon", date(2026, 11, 30)), date(2026, 12, 7))     # Monday → Monday
        self.assertEqual(repeat.next_due("weekly:fri", date(2026, 11, 30)), date(2026, 12, 4))

    def test_yearly(self):
        self.assertEqual(repeat.next_due("yearly:12-24", date(2026, 12, 24)), date(2027, 12, 24))
        self.assertEqual(repeat.next_due("yearly:02-29", date(2027, 2, 28)), date(2028, 2, 29))
        self.assertEqual(repeat.next_due("yearly:02-29", date(2028, 2, 29)), date(2029, 2, 28))

    def test_time_kept(self):
        self.assertEqual(repeat.next_due("monthly:1", datetime(2026, 12, 1, 9, 30)), datetime(2027, 1, 1, 9, 30))

    def test_no_due(self):
        self.assertEqual(repeat.first_due("monthly:1", date(2026, 12, 1)), date(2026, 12, 1))
        self.assertEqual(repeat.first_due("monthly:1", date(2026, 12, 2)), date(2027, 1, 1))

    def test_labels(self):
        r = {"day": "d.M."}
        self.assertEqual(repeat.label("weekly:mon", r), "Every Monday")
        self.assertEqual(repeat.label("monthly:1", r), "Monthly on the 1st")
        self.assertEqual(repeat.label("monthly:22", r), "Monthly on the 22nd")
        self.assertEqual(repeat.label("monthly:11", r), "Monthly on the 11th")
        self.assertEqual(repeat.label("monthly:31", r), "Monthly on the last day")
        self.assertEqual(repeat.label("yearly:12-24", r), "Yearly on 24.12.")

    def test_copy(self):
        t = Task.new("Invoices")
        t.set("DESCRIPTION", "To every customer")
        t.set("X-NIGHTDRIVE-SESSION", "abc")
        t.set_time("DUE", date(2026, 12, 1))
        repeat.set_rule(t, "monthly:1")
        new = repeat.copy(t)
        self.assertEqual((new.get("SUMMARY"), new.get("DESCRIPTION"), repeat.of(new)),
                         ("Invoices", "To every customer", "monthly:1"))
        self.assertEqual(new.time("DUE"), date(2027, 1, 1))
        self.assertEqual(new.get("X-NIGHTDRIVE-SESSION"), "")
        self.assertNotEqual(new.get("UID"), t.get("UID"))
        self.assertEqual(repeat.of(t), "")     # the done one's rule went to the next
        self.assertIsNone(repeat.copy(Task.new("once")))


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(home / "tasks"), XDG_STATE_HOME=str(home / "state"),
                        XDG_RUNTIME_DIR=str(home / "run"), NIGHTDRIVE_TASKS_BY="user")

    def tearDown(self):
        self.tmp.cleanup()

    def tasks(self, *argv, by=None):
        env = dict(self.env, NIGHTDRIVE_TASKS_BY=by) if by else self.env
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True, env=env,
                           timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def rows(self):
        return self.tasks("list", "--json", "--view", "all")["tasks"]

    def test_done_adds_next(self):
        self.tasks("add", "--json", "--list", "Company", "--due", "2026-12-01", "--note", "Fennoa",
                   "--kind", "feature", "--repeat", "monthly:1", "--", "Receipts")
        done = self.tasks("done", "--json", "1")
        self.assertEqual((done["next"], done["next_due"], done["repeat"]), (2, "2027-01-01", ""))
        new = [r for r in self.rows() if r["number"] == 2][0]
        self.assertEqual((new["title"], new["list"], new["note"], new["kind"], new["repeat"], new["done"]),
                         ("Receipts", "Company", "Fennoa", "feature", "monthly:1", False))
        self.assertEqual([r["number"] for r in self.tasks("list", "--json", "--view", "done")["tasks"]], [1])
        # Undo takes the next away and opens the done one again, with its rule
        self.tasks("restore", "--json", done["undo"])
        rows = self.rows()
        self.assertEqual([(r["number"], r["done"], r["repeat"]) for r in rows], [(1, False, "monthly:1")])

    def test_claude_done_waits(self):
        self.tasks("add", "--json", "--due", "2026-12-01", "--repeat", "monthly:1", "--", "Receipts")
        self.tasks("done", "--json", "1", by="claude")
        self.assertEqual(len(self.rows()), 1)    # in Review, the next only after the user's Done

    def test_edit_and_stop(self):
        self.tasks("add", "--json", "--due", "2026-12-24", "--", "Gifts")
        r = self.tasks("edit", "--json", "--repeat", "yearly", "1")
        self.assertEqual((r["repeat"], r["repeat_label"][:9]), ("yearly:12-24", "Yearly on"))
        r = self.tasks("edit", "--json", "--repeat", "", "1")
        self.assertEqual(r["repeat"], "")
        self.assertEqual(self.tasks("done", "--json", "1")["next"], 0)

    def weekly_inside(self, top, n):
        return [self.tasks("add", "--json", "--parent", str(top), "--due", "2026-12-07", "--repeat", "weekly:mon",
                           "--", f"Report {i}")["number"] for i in range(n)]

    def test_next_times_of_tasks_done_together(self):
        # #4694: done --with-inner on a task with two weekly ones inside gave both next times #4, and left them open
        # inside the task just done
        top = self.tasks("add", "--json", "--", "Effort")["number"]
        self.weekly_inside(top, 2)
        self.tasks("done", "--json", "--with-inner", str(top))
        nexts = [r for r in self.rows() if not r["done"]]
        self.assertEqual(sorted(r["number"] for r in nexts), [4, 5])
        self.assertEqual([r["parent"] for r in nexts], ["", ""], "the top level, not inside the done one")

    def test_next_time_goes_to_the_nearest_open_one_above(self):
        outer = self.tasks("add", "--json", "--", "Outer")
        top = self.tasks("add", "--json", "--parent", "1", "--", "Effort")["number"]
        self.weekly_inside(top, 1)
        self.tasks("done", "--json", "--with-inner", str(top))
        nexts = [r for r in self.rows() if not r["done"] and r["number"] != 1]
        self.assertEqual([(r["number"], r["parent"]) for r in nexts], [(4, outer["id"])])
        self.assertFalse(self.tasks("show", "--json", "1")["ready"], "Outer waits for the next time")

    def test_its_next_time_keeps_the_task_above_open(self):
        # #4694: the only one inside repeats; its Done opens the next time in the same task, which isn't in Review
        top = self.tasks("add", "--json", "--", "Effort")
        kid = self.weekly_inside(top["number"], 1)[0]
        done = self.tasks("done", "--json", str(kid))
        self.assertEqual((done["next"], done["review"]), (3, 0))
        self.assertFalse(self.tasks("show", "--json", str(top["number"]))["ready"])
        self.assertEqual(self.tasks("show", "--json", "3")["parent"], top["id"])

    def test_window_json(self):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), "edit", "--json", "--stdin"], capture_output=True,
                           text=True, env=self.env, timeout=30,
                           input=json.dumps({"id": self.tasks("add", "--json", "--", "Report")["id"],
                                             "repeat": "weekly:fri"}))
        r = json.loads(p.stdout)
        self.assertEqual(r["repeat"], "weekly:fri")
        self.assertIsNotNone(r["due"])     # a rule without a due gets its first day


if __name__ == "__main__":
    unittest.main()
