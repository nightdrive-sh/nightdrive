#!/usr/bin/env python3
"""A task's number (numbering.py): the next free one, and after_pull, which the Hub's rule runs on what a sync
fetched (#4072): a task without a number gets one, and of two tasks with one number the newer moves.
`.github/ci/check.py --test plugins/tasks/lib/numbering_test.py`."""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="tasks-numbering-")
# Before the store is imported: it reads where its folder is once
os.environ.update(NIGHTDRIVE_TASKS_DIR=os.path.join(HOME, "tasks"), XDG_STATE_HOME=os.path.join(HOME, "state"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numbering  # noqa: E402
import store  # noqa: E402
from ics import Task  # noqa: E402


def put(uid, created, number=None, notes=""):
    """A task file in the list "home", as Companion (no number) or Tasks wrote it; returns its path"""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Test//EN", "BEGIN:VTODO", f"UID:{uid}",
             f"CREATED:{created}", "LAST-MODIFIED:20261201T100000Z", f"SUMMARY:{uid}"]
    lines += [f"X-NIGHTDRIVE-NUMBER:{number}"] * (number is not None) + [f"DESCRIPTION:{notes}"] * bool(notes)
    path = store.DATA / "home" / f"{uid}.ics"
    store.write(path, "\r\n".join(lines + ["END:VTODO", "END:VCALENDAR"]) + "\r\n")
    return path


def read(path):
    return Task(path.read_text(encoding="utf-8"))


class Numbering(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(HOME, ignore_errors=True)

    def test_next_free_counts_the_trash(self):
        put("a", "20261101T100000Z", 4)
        self.assertEqual(numbering.highest(), 4)
        store.trash(put("b", "20261102T100000Z", 9))
        self.assertEqual(numbering.highest(), 9)

    def test_fetched_without_a_number_gets_the_next_free_oldest_first(self):
        put("old", "20261101T100000Z", 41)
        late, early = put("late", "20261202T100000Z"), put("early", "20261201T100000Z")
        mine = put("mine", "20261203T100000Z")         # not fetched: the old window's, numbered when it needs one
        self.assertEqual(numbering.after_pull([late, early]), sorted([str(late), str(early)]))
        self.assertEqual([numbering.number(read(p)) for p in (early, late, mine)], [42, 43, None])
        # A number given isn't an edit: the task reads as last changed where it was written
        self.assertEqual(read(early).get("LAST-MODIFIED"), "20261201T100000Z")
        self.assertEqual(numbering.after_pull([late, early]), [])       # once only

    def test_two_tasks_with_one_number_the_newer_moves(self):
        put("x", "20261101T100000Z", 50)
        mine = put("mine", "20261202T100000Z", 51, notes="Mine")
        theirs = put("theirs", "20261201T100000Z", 51)
        self.assertEqual(numbering.after_pull([theirs]), [str(mine)])
        t = read(mine)
        self.assertEqual(numbering.number(t), 52)
        self.assertEqual(t.get("DESCRIPTION"), "Mine\n\n" + numbering.RENUMBERED % 51)
        self.assertEqual(numbering.number(read(theirs)), 51)
        self.assertNotIn("52", t.get("DESCRIPTION"))  # the same words wherever it was renumbered, for the merge

    def test_a_duplicate_already_here_waits_for_a_fetch(self):
        # Only a fetch brings a duplicate in; one between two tasks of this computer's isn't this step's
        a, b = put("a", "20261101T100000Z", 7), put("b", "20261102T100000Z", 7)
        other = put("c", "20261103T100000Z", 3)
        self.assertEqual(numbering.after_pull([other]), [])
        self.assertEqual(numbering.after_pull([a]), [str(b)])

    def test_two_computers_decide_alike(self):
        # The same files on two computers give the same numbers (each computer here is a copy of the folder)
        new = [put("n%d" % i, "20261201T10000%dZ" % (5 - i)) for i in range(4)]
        put("dup", "20261130T100000Z", 1)
        dup2 = put("dup2", "20261130T100000Z", 1)      # same CREATED: the UID decides
        numbering.after_pull(new + [dup2])
        first = {p.name: p.read_text() for p in (store.DATA / "home").glob("*.ics")}
        for p in new:
            put(p.stem, read(p).get("CREATED"))
        put("dup2", "20261130T100000Z", 1)
        numbering.after_pull(new + [dup2])
        self.assertEqual({k: Task(v).get("X-NIGHTDRIVE-NUMBER") for k, v in first.items()},
                         {p.name: read(p).get("X-NIGHTDRIVE-NUMBER") for p in (store.DATA / "home").glob("*.ics")})
        self.assertEqual(read(dup2).get("X-NIGHTDRIVE-NUMBER"), "2")
        self.assertEqual([numbering.number(read(p)) for p in reversed(new)], [3, 4, 5, 6])


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(HOME, ignore_errors=True)
