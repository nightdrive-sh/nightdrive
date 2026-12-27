#!/usr/bin/env python3
"""A queued message changed in its place (runs.replace_queued, #4052: ↑ in an empty field edits it): the queue
keeps its order, a message the turn already took isn't there to change, and the lock keeps say, the edit and
turn.take_queue from losing one another's lines."""

import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import message_queue  # noqa: E402
import pending  # noqa: E402
import runs  # noqa: E402
import turn  # noqa: E402
import work_test  # noqa: E402

SID = "0b4b88fe-0000-4000-8000-000000000052"


class QueueEdit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kept = runs.RUNS
        runs.RUNS = Path(self.tmp.name)

    def tearDown(self):
        runs.RUNS = self.kept
        self.tmp.cleanup()

    def queue(self):
        try:
            return [json.loads(l) for l in runs.files(SID)["queue"].read_text(encoding="utf-8").splitlines()]
        except FileNotFoundError:
            return []

    def test_changed_in_its_place(self):
        for t in ("First", "Second", "Third"):
            runs.say(SID, t)
        self.assertTrue(runs.replace_queued(SID, "Second", "Second, better"))
        self.assertEqual(self.queue(), ["First", "Second, better", "Third"])

    def test_the_last_of_the_same_words(self):
        runs.say(SID, "Yes")
        runs.say(SID, "Yes")
        self.assertTrue(runs.replace_queued(SID, " Yes\n", "No"))
        self.assertEqual(self.queue(), ["Yes", "No"])

    def test_emptied_goes(self):
        runs.say(SID, "First")
        runs.say(SID, "Second")
        self.assertTrue(runs.replace_queued(SID, "First", "  "))
        self.assertEqual(self.queue(), ["Second"])

    def test_a_long_one_by_what_the_thread_shows(self):
        long = "x" * (runs.CUT + 50)
        runs.say(SID, long)
        self.assertTrue(runs.replace_queued(SID, long[:runs.CUT], "Short"))
        self.assertEqual(self.queue(), ["Short"])
        # A short beginning isn't enough: it could be any message
        runs.say(SID, "Hello there")
        self.assertFalse(runs.replace_queued(SID, "Hello", "Hi"))

    def test_a_long_one_with_a_picture(self):
        # The thread keeps the picture's mark past the cut (#6110), so what it shows isn't the message's beginning
        mark = "[Image: /tmp/a.png]"
        runs.say(SID, "x" * (runs.CUT + 50) + "\n\n" + mark)
        self.assertTrue(runs.replace_queued(SID, "x" * runs.CUT + "\n\n" + mark, "Short"))
        self.assertEqual(self.queue(), ["Short"])

    def test_a_long_one_keeps_its_end(self):
        # What the window edits is the line's whole (#6111), and it finds its own of two that show alike
        first, second = "x" * (runs.CUT + 50) + " one", "x" * (runs.CUT + 50) + " two"
        runs.say(SID, "[Since your last turn: #1 done.]\n\n" + first)
        runs.say(SID, second)
        runs.say(SID, "Short")
        shown = pending.lines(SID, [])
        self.assertEqual([len(l["text"]) for l in shown], [runs.CUT, runs.CUT, 5])
        self.assertEqual([l.get("whole") for l in shown], [first, second, None])
        self.assertTrue(runs.replace_queued(SID, shown[0]["whole"], shown[0]["whole"] + "!"))
        self.assertEqual(self.queue(), ["[Since your last turn: #1 done.]\n\n" + first + "!", second, "Short"])

    def test_taken_already(self):
        self.assertFalse(runs.replace_queued(SID, "Gone", "New"))      # no queue at all
        runs.say(SID, "Gone")
        self.assertEqual(turn.take_queue(runs.files(SID)["queue"]), "Gone")
        self.assertFalse(runs.replace_queued(SID, "Gone", "New"))
        runs.say(SID, "Other")
        self.assertFalse(runs.replace_queued(SID, "Gone", "New"))
        self.assertEqual(self.queue(), ["Other"])

    def test_take_waits_for_an_edit(self):
        # A change holding the queue's lock puts a new file in its place: the turn waits, then takes the changed words
        # from the new file, not the old ones it had opened
        runs.say(SID, "Old words")
        path = runs.files(SID)["queue"]
        got = []
        taker = threading.Thread(target=lambda: got.append(turn.take_queue(path)))

        def edit(was):
            taker.start()
            time.sleep(0.3)
            self.assertEqual((was, got), (["Old words"], []))
            return ["New words"]
        message_queue.change(path, edit)
        taker.join(5)
        self.assertEqual(got, ["New words"])
        self.assertFalse(path.exists())

    def test_say_after_a_take_goes_to_the_new_queue(self):
        runs.say(SID, "One")
        path = runs.files(SID)["queue"]
        self.assertEqual(turn.take_queue(path), "One")
        runs.say(SID, "Two")
        self.assertEqual(self.queue(), ["Two"])


class SayReplace(unittest.TestCase):
    """`tasks say --replace OLD N NEW`, as the window sends an edit: work_test.py's fake Claude takes the turns"""
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))

    def queued(self):
        return [l["text"] for l in self.tasks("thread", "--json", "1")["thread"] if l.get("pending") == "queued"]

    def test_the_next_turn_gets_the_new_words(self):
        self.project()
        log = self.fake_claude()
        work_test.turns_end(self.home, 0)
        self.env["NIGHTDRIVE_TASKS_QUEUE_ONLY"] = "1"   # the queue itself (#4308: what a running turn can't take)
        self.tasks("start", "--json", "1")
        self.calls(log, 1)
        self.tasks("say", "--json", "1", "Make it blue")
        self.tasks("say", "--json", "1", "And bigger")
        out = self.tasks("say", "--json", "--replace", "Make it blue", "1", "Make it green")
        self.assertEqual((out["replaced"], out["queued"]), (True, True))
        self.assertEqual(self.queued(), ["Make it green", "And bigger"])
        self.assertTrue(self.tasks("say", "--json", "--replace", "And bigger", "1", "")["replaced"])
        self.assertEqual(self.queued(), ["Make it green"])
        work_test.turns_end(self.home, 1)
        a = self.calls(log, 2)[1]["argv"]
        self.assertEqual(a[-1], "Make it green")
        # Taken by that turn: a change is a message of its own, and an emptied one has nothing to take back
        out = self.tasks("say", "--json", "--replace", "Make it green", "1", "Make it red")
        self.assertEqual((out["replaced"], out["queued"]), (False, True))
        self.assertIn("taken it already", self.tasks("say", "--replace", "Make it green", "1", "", ok=False).stderr)
        self.assertIn("Nothing to say", self.tasks("say", "1", "", ok=False).stderr)


if __name__ == "__main__":
    unittest.main()
