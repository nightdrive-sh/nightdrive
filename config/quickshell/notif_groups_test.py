#!/usr/bin/env python3
"""NotifGroups.js (#4763), how the popups and the menu group notifications: units puts each still-pending pinned one on
its own first, then a stack per app (or app and group) in the order of its newest row; trim keeps at most `max` units
and `perStack` cards a stack, dropping the oldest, never a pinned one.

The library is QML's JavaScript with no QML in it, so node runs it.

    .github/ci/check.py --test config/quickshell/notif_groups_test.py
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent / "NotifGroups.js"
NODE = shutil.which("node")

LOAD = """
const fs = require("fs")
const src = fs.readFileSync(process.argv[1], "utf8").replace(/^\\.pragma library$/m, "")
const G = new Function(src + "; return { key, label, units, trim }")()
const input = JSON.parse(fs.readFileSync(0, "utf8"))
"""


def node(body, data=None):
    p = subprocess.run([NODE, "-e", LOAD + body, str(LIB)], input=json.dumps(data), capture_output=True, text=True,
                       timeout=30)
    if p.returncode != 0:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout)


def row(uid, app, group="", pinned=False):
    return {"uid": uid, "app": app, "group": (app + "\n" + group) if group else "", "pinned": pinned}


@unittest.skipUnless(NODE, "needs node to run the library")
class Units(unittest.TestCase):
    def units(self, rows, pending=None):
        # alone(row): the pinned rows still pending; all of them when not given
        got = node("const p = input.pending\n"
                   "const us = G.units(input.rows, r => p === null || p.indexOf(r.uid) >= 0)\n"
                   "console.log(JSON.stringify(us.map(u => [u.key, u.pinned, u.rows.map(r => r.uid)])))",
                   {"rows": rows, "pending": pending})
        return [tuple(u) for u in got]

    def test_stacks_in_the_order_of_their_newest(self):
        rows = [row(5, "Mail"), row(4, "Ferry"), row(3, "Mail"), row(2, "Claude", "sessions"), row(1, "Ferry")]
        self.assertEqual(self.units(rows), [("Mail", False, [5, 3]), ("Ferry", False, [4, 1]),
                                            ("Claude\nsessions", False, [2])])

    def test_a_group_apart_from_its_app(self):
        rows = [row(3, "Claude", "sessions"), row(2, "Claude"), row(1, "Claude", "sessions")]
        self.assertEqual(self.units(rows), [("Claude\nsessions", False, [3, 1]), ("Claude", False, [2])])

    def test_pinned_first_each_on_its_own(self):
        rows = [row(4, "Mail"), row(3, "Claude", pinned=True), row(2, "Claude", pinned=True), row(1, "Claude")]
        self.assertEqual(self.units(rows), [("pin\n3", True, [3]), ("pin\n2", True, [2]),
                                            ("Mail", False, [4]), ("Claude", False, [1])])

    def test_a_pinned_one_no_longer_pending_joins_its_stack(self):
        rows = [row(3, "Claude", pinned=True), row(2, "Claude", pinned=True), row(1, "Claude")]
        self.assertEqual(self.units(rows, pending=[2]), [("pin\n2", True, [2]), ("Claude", False, [3, 1])])

    def test_no_app(self):
        self.assertEqual(self.units([{"uid": 1, "pinned": False}]), [("", False, [1])])

    def test_key_and_label(self):
        self.assertEqual(node('console.log(JSON.stringify([G.key("Claude", "sessions"), G.key("Mail", ""), '
                              'G.label("Claude\\nsessions"), G.label(undefined)]))'),
                         ["Claude\nsessions", "Mail", "Claude · sessions", ""])


@unittest.skipUnless(NODE, "needs node to run the library")
class Trim(unittest.TestCase):
    def trim(self, rows, max_units, per_stack):
        popups = [{"uid": r["uid"], "entry": r} for r in rows]
        return node("console.log(JSON.stringify(G.trim(input.popups, input.max, input.per).map(p => p.uid)))",
                    {"popups": popups, "max": max_units, "per": per_stack})

    def test_the_oldest_stacks_go(self):
        rows = [row(4, "A"), row(3, "B"), row(2, "C"), row(1, "A")]
        self.assertEqual(self.trim(rows, 2, 5), [4, 3, 1])

    def test_a_stack_keeps_its_newest_cards(self):
        rows = [row(5, "A"), row(4, "A"), row(3, "A"), row(2, "B"), row(1, "A")]
        self.assertEqual(self.trim(rows, 3, 2), [5, 4, 2])

    def test_pinned_never_go_and_take_room(self):
        rows = [row(5, "A"), row(4, "X", pinned=True), row(3, "B"), row(2, "X", pinned=True), row(1, "C")]
        self.assertEqual(self.trim(rows, 3, 3), [5, 4, 2])
        self.assertEqual(self.trim(rows, 1, 3), [4, 2], "more pinned than room: all of them, nothing else")

    def test_nothing(self):
        self.assertEqual(self.trim([], 3, 3), [])


if __name__ == "__main__":
    unittest.main()
