#!/usr/bin/env python3
"""A list's own order (order.py, #3507): `python3 plugins/tasks/lib/order_test.py`. A move writes the moved task
alone, a list with no room is renumbered, `tasks move` keeps an undo, and two computers that reordered the same list
merge (merge.py) without a mess or a line in the notes. A task with a due moves only among those due at the same
time, of any list as Today shows them, and keeps its due (#3941); the window (app/Status.js, under Node) sorts them by
that order."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import order  # noqa: E402
from ics import Task  # noqa: E402
from merge import merge  # noqa: E402


def vtodo(uid, sort=None, created="20261120T100000Z", modified="20261123T080000Z"):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Test//EN", "BEGIN:VTODO", f"UID:{uid}",
             "DTSTAMP:20261123T080000Z", f"LAST-MODIFIED:{modified}", f"CREATED:{created}", f"SUMMARY:{uid}",
             "STATUS:NEEDS-ACTION"]
    if sort is not None:
        lines.append(f"X-APPLE-SORT-ORDER:{sort}")
    return "\r\n".join(lines + ["END:VTODO", "END:VCALENDAR"]) + "\r\n"


def tasks(*pairs):
    return [Task(vtodo(u, s)) for u, s in pairs]


class Key(unittest.TestCase):
    def test_without_a_value_by_when_it_was_made_in_utc(self):
        # 2001-01-02 00:00 UTC is a day after Apple's epoch, whatever this computer's zone
        self.assertEqual(order.key(Task(vtodo("a", created="20010102T000000Z"))), 86400)

    def test_its_own_value_first(self):
        self.assertEqual(order.key(Task(vtodo("a", sort=-7))), -7)

    def test_a_new_task_comes_last(self):
        old = Task(vtodo("old", sort=100))
        new = Task(vtodo("new", created="20261124T090000Z"))
        self.assertEqual([t.get("UID") for t in order.ordered([new, old])], ["old", "new"])


class Place(unittest.TestCase):
    def test_between_two_writes_the_moved_one_only(self):
        self.assertEqual(order.place(tasks(("a", 0), ("b", 10)), 1), {None: 5})

    def test_ends(self):
        others = tasks(("a", 0), ("b", 10))
        self.assertEqual(order.place(others, 0), {None: -order.STEP})
        self.assertEqual(order.place(others, 2), {None: 10 + order.STEP})

    def test_no_room_renumbers_what_has_to_change(self):
        others = tasks(("a", 0), ("b", 1), ("c", 2))
        out = order.place(others, 1)
        got = {(t.get("UID") if t else None): v for t, v in out.items()}
        self.assertEqual(got, {None: order.STEP, "b": 2 * order.STEP, "c": 3 * order.STEP})   # a stays at 0

    def test_target(self):
        rows = tasks(("a", 0), ("b", 10), ("c", 20))
        self.assertEqual(order.target(rows, "b", up=True), 0)
        self.assertEqual(order.target(rows, "b", down=True), 2)
        self.assertIsNone(order.target(rows, "a", up=True))
        self.assertIsNone(order.target(rows, "c", bottom=True))
        self.assertIsNone(order.target(rows, "a", before="b"))        # already just before it
        self.assertEqual(order.target(rows, "c", before="a"), 0)
        self.assertEqual(order.target(rows, "a", after="c"), 2)


class Cli(unittest.TestCase):
    """Three tasks in Home with their own places, and cli.py run in a throwaway home"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(home / "tasks"), XDG_STATE_HOME=str(home / "state"))
        self.ids = [self.run_cli("add", "--list", "Home", "--", t)["id"] for t in ("one", "two", "three")]
        # Made within a second: give them their own places, as a list someone has used for a while has
        for i, uid in enumerate(self.ids):
            p = next((home / "tasks").glob(f"*/{uid}.ics"))
            p.write_text(p.read_text().replace("END:VTODO", f"X-APPLE-SORT-ORDER:{i * 10}\r\nEND:VTODO"))
        self.home = home

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv, ok=True):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), argv[0], "--json", *argv[1:]], capture_output=True,
                           text=True, env=self.env, timeout=30)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)
        return p

    def titles(self):
        return [t["title"] for t in self.run_cli("list", "--list", "Home")["tasks"]]


class Command(Cli):
    def test_move_and_undo(self):
        one, two, three = self.ids
        before = {p: p.read_text() for p in self.home.glob("tasks/*/*.ics")}
        moved = self.run_cli("move", "--before", one, three)
        self.assertEqual(self.titles(), ["three", "one", "two"])
        changed = [p for p in before if p.read_text() != before[p]]
        self.assertEqual([p.stem for p in changed], [three])          # the moved one's file alone
        self.run_cli("restore", moved["undo"])
        self.assertEqual(self.titles(), ["one", "two", "three"])

    def test_up_down_and_the_ends(self):
        one, two, three = self.ids
        self.run_cli("move", "--to", "down", one)
        self.assertEqual(self.titles(), ["two", "one", "three"])
        self.run_cli("move", "--to", "top", three)
        self.assertEqual(self.titles(), ["three", "two", "one"])
        self.assertEqual(self.run_cli("move", "--to", "up", three)["order"], 10 - order.STEP)   # stays: no write
        self.assertEqual(self.titles(), ["three", "two", "one"])

    def test_a_done_task_has_no_place(self):
        self.run_cli("done", self.ids[0])
        p = self.run_cli("move", "--to", "down", self.ids[0], ok=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("is done", p.stderr)


class Dated(Cli):
    """Today's tasks (#3941): the same day's, of two lists, in the user's order; another day's stay where they are"""

    def setUp(self):
        super().setUp()
        self.a = self.run_cli("add", "--list", "Home", "--due", "2026-11-30", "--", "a")["id"]
        self.b = self.run_cli("add", "--list", "Work", "--due", "2026-11-30", "--", "b")["id"]
        self.c = self.run_cli("add", "--list", "Home", "--due", "2026-11-30", "--", "c")["id"]
        self.late = self.run_cli("add", "--list", "Home", "--due", "2026-11-29", "--", "late")["id"]
        for i, uid in enumerate((self.a, self.b, self.c, self.late)):
            p = next(self.home.glob(f"tasks/*/{uid}.ics"))
            p.write_text(p.read_text().replace("END:VTODO", f"X-APPLE-SORT-ORDER:{i * 10}\r\nEND:VTODO"))

    def today(self):
        return [t["title"] for t in self.run_cli("list", "--view", "today")["tasks"]]

    def dues(self):
        return {t["title"]: t["due"] for t in self.run_cli("list", "--view", "all")["tasks"]}

    def test_up_and_before_a_task_of_another_list(self):
        dues = self.dues()
        self.assertEqual(self.today(), ["late", "a", "b", "c"])
        self.run_cli("move", "--before", self.a, self.c)              # dragged over the first of the day
        self.assertEqual(self.today(), ["late", "c", "a", "b"])
        self.run_cli("move", "--before", self.c, self.b)              # Work's before Home's
        self.assertEqual(self.today(), ["late", "b", "c", "a"])
        self.assertEqual(self.dues(), dues)                           # no due changed
        # Kept in the files: read again, as the window does when it opens
        self.assertEqual([t["title"] for t in self.run_cli("list", "--list", "Home")["tasks"]][:3], ["late", "c", "a"])

    def test_up_stays_in_its_day(self):
        self.run_cli("move", "--to", "up", self.c)                    # ⌥↑ in its list: over a, not over late
        self.run_cli("move", "--to", "up", self.c)
        self.assertEqual(self.today(), ["late", "c", "a", "b"])

    def test_another_day_is_refused(self):
        p = self.run_cli("move", "--before", self.late, self.a, ok=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("never changes the due", p.stderr)

    def test_without_a_due_among_those_without(self):
        one, two, three = self.ids
        self.run_cli("move", "--to", "top", three)
        self.assertEqual([t["title"] for t in self.run_cli("list", "--list", "Home")["tasks"]],
                         ["late", "a", "c", "three", "one", "two"])


class Priority(Cli):
    """#4871: in a due group high first, then normal, then low, each in the user's order; a task moved by hand stays
    where it was put until its priority changes"""

    def setUp(self):
        super().setUp()
        self.low = self.run_cli("add", "--list", "Home", "--priority", "low", "--", "low")["id"]
        self.high = self.run_cli("add", "--list", "Home", "--priority", "high", "--", "high")["id"]

    def test_high_first_and_low_last(self):
        self.assertEqual(self.titles(), ["high", "one", "two", "three", "low"])

    def test_a_dragged_one_stays_until_its_priority_changes(self):
        self.run_cli("move", "--to", "top", self.low)                  # dragged over the high one
        self.assertEqual(self.titles(), ["low", "high", "one", "two", "three"])
        self.run_cli("add", "--list", "Home", "--priority", "high", "--", "high2")     # a new high comes after it
        self.assertEqual(self.titles()[0], "low")
        self.run_cli("edit", "--priority", "normal", self.low)          # freed: among the normal ones
        self.assertNotIn("low", self.titles()[:2])
        self.assertEqual(self.titles()[:2], ["high", "high2"])
        p = next(self.home.glob(f"tasks/*/{self.low}.ics"))
        self.assertNotIn(order.PLACED, p.read_text())

    def test_between_the_tiers_and_back(self):
        one, two, three = self.ids
        self.run_cli("move", "--after", three, self.high)               # a high one put among the normal ones
        self.assertEqual(self.titles(), ["one", "two", "three", "high", "low"])
        self.run_cli("move", "--before", one, self.low)                 # a low one at the normal ones' top
        self.assertEqual(self.titles(), ["low", "one", "two", "three", "high"])
        self.run_cli("move", "--to", "top", self.high)                  # among its own again: nothing kept
        self.assertEqual(self.titles(), ["high", "low", "one", "two", "three"])
        p = next(self.home.glob(f"tasks/*/{self.high}.ics"))
        self.assertNotIn(order.PLACED, p.read_text())

    def test_the_same_priority_kept_by_hand(self):
        self.run_cli("move", "--to", "top", self.low)
        self.run_cli("edit", "--priority", "low", self.low)             # no change: it stays where it was put
        self.assertEqual(self.titles()[0], "low")

    def test_rank(self):
        rows = {t["title"]: t["rank"] for t in self.run_cli("list", "--list", "Home")["tasks"]}
        self.assertEqual((rows["high"], rows["one"], rows["low"]), (0, 1, 2))


NODE = shutil.which("node")


@unittest.skipUnless(NODE, "needs node to run app/Status.js")
class Window(unittest.TestCase):
    """Status.shown: Today and a project by due, the same due by rank (priority, #4871), then in the user's order"""

    def shown(self, view, rows):
        src = (HERE.parent / "app/Status.js").read_text(encoding="utf-8").replace(".pragma library", "")
        prog = src + f"\nprocess.stdout.write(JSON.stringify(shown({json.dumps(view)}, {json.dumps(rows)}, {{}}, " \
            + "'2026-11-30', 0).map(t => t.title)))\n"
        p = subprocess.run([NODE, "-"], input=prog, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def row(self, title, due, order, number, priority="", rank=1):
        return {"id": title, "title": title, "due": due, "order": order, "number": number, "priority": priority,
                "rank": rank, "done": False, "list_id": "home", "overdue": False}

    def test_same_day_by_order(self):
        rows = [self.row("x", "2026-11-30", 30, 1), self.row("y", "2026-11-30", 10, 2),
                self.row("t", "2026-11-30T09:00", 0, 3), self.row("z", "2026-11-30", 20, 4),
                self.row("n", None, 5, 5)]
        self.assertEqual(self.shown({"kind": "today"}, rows), ["y", "z", "x", "t"])
        self.assertEqual(self.shown({"kind": "list", "id": "home"}, rows), ["y", "z", "x", "t", "n"])

    def test_same_day_by_rank_first(self):
        """#4871: rank (lib/order.py) before the order, in its due group only"""
        rows = [self.row("lo", "2026-11-30", 0, 1, "low", 2), self.row("n", "2026-11-30", 10, 2),
                self.row("hi", "2026-11-30", 30, 3, "high", 0), self.row("t", "2026-11-30T09:00", 0, 4, "low", 2),
                self.row("x", None, 5, 5, "high", 0)]
        self.assertEqual(self.shown({"kind": "list", "id": "home"}, rows), ["hi", "n", "lo", "t", "x"])

    def test_day_headings_are_english_weekdays(self):
        """#4989: Upcoming's headings are Today, Tomorrow and the weekday's whole English name, whatever the locale
        (Companion's page showed the Finnish "ke"), Later past the week. 2026-11-30 is a Monday"""
        rows = [self.row(d, d, 0, i) for i, d in enumerate(
            ["2026-11-30", "2026-12-01", "2026-12-02", "2026-12-05", "2026-12-06", "2026-12-07"])]
        src = (HERE.parent / "app/Status.js").read_text(encoding="utf-8").replace(".pragma library", "")
        prog = src + f"\nprocess.stdout.write(JSON.stringify(shown({{kind: 'upcoming'}}, {json.dumps(rows)}, {{}}, " \
            + "'2026-11-30', 0).map(t => t.section)))\n"
        env = dict(os.environ, LANG="fi_FI.UTF-8", LC_ALL="fi_FI.UTF-8", TZ="Europe/Helsinki")
        p = subprocess.run([NODE, "-"], input=prog, capture_output=True, text=True, timeout=30, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), ["Today", "Tomorrow", "Wednesday", "Saturday", "Sunday", "Later"])


class TwoComputers(unittest.TestCase):
    """Each side moved a task of the same list before they synced: per file, as Hub merges them"""

    def test_different_tasks_both_moves_stay(self):
        base = {"a": vtodo("a", 0), "b": vtodo("b", 10)}
        mine = {"a": vtodo("a", 20, modified="20261124T100000Z"), "b": base["b"]}      # a to the end here
        theirs = {"a": base["a"], "b": vtodo("b", -10, modified="20261124T110000Z")}   # b to the top there
        out = {u: Task(merge(base[u], mine[u], theirs[u]).text) for u in base}
        self.assertEqual(order.key(out["a"]), 20)
        self.assertEqual(order.key(out["b"]), -10)

    def test_same_task_newer_wins_without_a_note(self):
        base = vtodo("a", 0)
        m = merge(base, vtodo("a", 5, modified="20261124T120000Z"), vtodo("a", -5, modified="20261124T110000Z"))
        t = Task(m.text)
        self.assertEqual(order.key(t), 5)
        self.assertEqual(m.lost, [])
        self.assertEqual(t.get("DESCRIPTION"), "")


if __name__ == "__main__":
    unittest.main()
