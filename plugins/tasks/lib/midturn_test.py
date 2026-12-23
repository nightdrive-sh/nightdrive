#!/usr/bin/env python3
"""A message written while a turn runs goes to Claude at once (#4308; Jari 3.12.: as in a terminal): run with
`.github/ci/check.py --test plugins/tasks/lib/midturn_test.py`. turn.py gives it on Claude's stdin, Claude Code reads
it in at its next step and answers it in the same turn (work_test.py's fake does as Claude Code 2.1 did in the spike:
replays it and writes a queued_command where it was read). Until then the thread shows it sent; what Claude never
read in (a Stop) waits in the queue again, and one given after the turn's last step is a turn of its own."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import work_test  # noqa: E402


class MidTurn(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    ended, events = (getattr(handoff_test.Handoff, n) for n in ("ended", "events"))

    def start(self, sleep, step):
        """A turn that has begun, and how long it lasts; sleep None: until turns_end lets it end"""
        self.project()
        log = self.fake_claude()
        if sleep is None:
            work_test.turns_end(self.home, 0)
        self.env["FAKE_SLEEP"], self.env["FAKE_STEP"] = str(sleep or 0), str(step)
        sid = self.tasks("start", "--json", "1")["session"]
        self.calls(log, 1)
        live = Path(self.env["XDG_STATE_HOME"]) / f"nightdrive/tasks/runs/{sid}.live"
        self.until(live.exists)
        return sid, log

    def thread(self):
        return [(l["text"], l.get("pending", "")) for l in self.tasks("thread", "--json", "1")["thread"]]

    def test_read_at_the_next_step_in_the_same_turn(self):
        sid, log = self.start(4, 1.5)
        out = self.tasks("say", "--json", "1", "Is 17*3 51?")
        self.assertEqual((out["queued"], out["sent"]), (False, True))
        self.assertEqual(self.tasks("runs", "--json")[sid]["queued"], 0)
        # Before its step: shown sent, at the end
        self.assertEqual(self.thread()[-1], ("Is 17*3 51?", "sent"))
        self.until(log.with_name("absorbed.jsonl").exists)
        self.ended(sid, 1)
        # Read in and answered in the one turn, its line where it was read: before the answer, nothing pending
        self.assertEqual(len(self.calls(log, 1)), 1)
        self.assertEqual([e["prompt"][:8] for e in self.events(sid) if e["type"] == "nightdrive_turn"], ["Do task "])
        t = self.thread()
        self.assertEqual(t[-2:], [("Is 17*3 51?", ""), ("Heard: Is 17*3 51?", "")])
        self.assertEqual(sum(1 for x in t if x[0] == "Is 17*3 51?"), 1)

    def test_a_stop_before_it_was_read_queues_it_again(self):
        sid, log = self.start(30, 30)
        self.assertTrue(self.tasks("say", "--json", "1", "Not yet read")["sent"])
        sent = Path(self.env["XDG_STATE_HOME"]) / f"nightdrive/tasks/runs/{sid}.sent"
        self.until(sent.exists)
        self.tasks("stop", "1")
        self.until(lambda: not self.tasks("runs", "--json")[sid]["running"])
        self.assertEqual(self.tasks("runs", "--json")[sid]["queued"], 1)
        self.assertFalse(sent.exists())
        self.assertEqual(self.thread()[-1], ("Not yet read", "queued"))
        # Continue gives it to the next turn, in place of "go on"
        self.tasks("start", "--json", "1")
        self.assertEqual(self.calls(log, 2)[1]["argv"][-1], "Not yet read")
        self.tasks("stop", "1")

    def test_after_the_last_step_its_own_turn(self):
        # Given as Claude writes its last answer: Claude Code takes it right after the result, in the same process.
        # That turn is the message's (its prompt in the thread), not one of Claude's own about a background command
        self.env["FAKE_NO_ABSORB"] = "1"
        sid, log = self.start(None, 0)
        self.assertTrue(self.tasks("say", "--json", "1", "One more")["sent"])
        work_test.turns_end(self.home, 9)
        self.ended(sid, 2)
        turns = [(e["prompt"][:8], e.get("by", "")) for e in self.events(sid) if e["type"] == "nightdrive_turn"]
        self.assertEqual(turns, [("Do task ", ""), ("One more", "")])
        self.assertEqual(self.calls(log, 2)[1]["argv"][-1], "One more")

    def test_a_running_turn_that_cant_take_it_queues(self):
        self.project()
        self.fake_claude()
        work_test.turns_end(self.home, 0)
        self.env["NIGHTDRIVE_TASKS_QUEUE_ONLY"] = "1"
        sid = self.tasks("start", "--json", "1")["session"]
        self.until(lambda: self.tasks("runs", "--json")[sid]["running"])
        out = self.tasks("say", "--json", "1", "Later")
        self.assertEqual((out["queued"], out["sent"]), (True, False))
        self.assertEqual(self.thread()[-1], ("Later", "queued"))
        self.tasks("stop", "1")


class Unit(unittest.TestCase):
    def test_sent_until_read_in_and_after(self):
        import sent
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "s.sent"
            s = sent.Sent(path)
            s.add("one")
            s.add("two")
            self.assertEqual(sent.texts(path), ["one", "two"])
            replay = {"type": "user", "isReplay": True, "message": {"content": [{"type": "text", "text": "two"}]}}
            s.seen(replay)
            # Both kept until the transcript surely has it, the one read in first, as it is there
            self.assertEqual(sent.texts(path), ["two", "one"])
            s.seen({"type": "assistant"})
            self.assertEqual(sent.texts(path), ["one"])
            s.seen({"type": "user", "isReplay": True, "message": {"content": "the turn's own prompt"}})
            self.assertEqual(s.unread(), ["one"])
            s.clear()
            self.assertFalse(path.exists())

    def test_requeue_goes_first(self):
        import message_queue
        with tempfile.TemporaryDirectory() as d:
            q = Path(d) / "s.queue"
            q.write_text(json.dumps("written later") + "\n")
            message_queue.requeue(q, ["given", "and this"])
            self.assertEqual([json.loads(l) for l in q.read_text().splitlines()], ["given", "and this", "written later"])
            os.remove(q)
            message_queue.requeue(q, ["alone"])
            self.assertEqual(q.read_text(), '"alone"\n')


if __name__ == "__main__":
    unittest.main()
