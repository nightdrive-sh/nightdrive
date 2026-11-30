#!/usr/bin/env python3
"""What is on its way to a session (pending.py, #3926): queued while a turn runs, sent until the turn has begun,
failed when the turn ended before it began, and nothing once Claude Code has started on it."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pending  # noqa: E402
import runs  # noqa: E402

SID = "0b4b88fe-0000-4000-8000-000000000000"
SAID = [{"role": "user", "kind": "text", "text": "Do it"}, {"role": "assistant", "kind": "text", "text": "Done."}]


class Pending(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kept = runs.RUNS
        runs.RUNS = Path(self.tmp.name)

    def tearDown(self):
        runs.RUNS = self.kept
        self.tmp.cleanup()

    def events(self, *lines):
        with open(runs.files(SID)["events"], "a", encoding="utf-8") as f:
            for e in lines:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")

    def turn(self, prompt, at=1):
        self.events({"type": "nightdrive_turn", "prompt": prompt, "mode": "do", "at": at})

    def running(self, on=True):
        pid = runs.files(SID)["pid"]
        pid.write_text(f"{os.getpid()}\n") if on else pid.unlink(missing_ok=True)

    def mine(self):
        return [(l["text"], l["pending"], l.get("error", "")) for l in pending.lines(SID, SAID) if l.get("pending")]

    def test_nothing_without_runs(self):
        self.assertEqual(pending.lines(SID, SAID), SAID)
        self.assertEqual(pending.lines("", SAID), SAID)

    def test_sent_until_the_turn_begins(self):
        self.turn("Do it")
        self.events({"type": "system", "subtype": "init"}, {"type": "nightdrive_end", "status": "done", "at": 2})
        self.turn("Next, please", at=3)
        self.running()
        self.assertEqual(self.mine(), [("Next, please", "sent", "")])
        self.events({"type": "system", "subtype": "session_title_changed"})
        self.assertEqual(self.mine(), [("Next, please", "sent", "")])
        self.events({"type": "system", "subtype": "init"})
        self.assertEqual(self.mine(), [])

    def test_transcript_ahead_of_the_stream(self):
        self.turn("Done.")          # Claude's line, not the user's: still on its way
        self.running()
        self.assertEqual(self.mine(), [("Done.", "sent", "")])
        self.turn("Do it", at=2)    # the user's last line already: not twice
        self.assertEqual(self.mine(), [])

    def test_queued_behind_a_running_turn(self):
        self.turn("Do it")
        self.events({"type": "system", "subtype": "init"})
        self.running()
        runs.say(SID, "And this")
        runs.say(SID, "  ")
        runs.say(SID, "Also that")
        self.assertEqual(self.mine(), [("And this", "queued", ""), ("Also that", "queued", "")])

    def test_failed_before_it_began(self):
        self.turn("Try again")
        self.events({"type": "nightdrive_end", "status": "error", "message": "No conversation found", "at": 2})
        self.assertEqual(self.mine(), [("Try again", "failed", "No conversation found")])
        self.turn("Stopped at once", at=3)
        self.events({"type": "nightdrive_end", "status": "cancelled", "message": "Stopped", "at": 4})
        self.assertEqual(self.mine(), [("Stopped at once", "failed", "Stopped")])
        # The conversation went on since (in a terminal): no longer news
        talk = Path(self.tmp.name) / "talk.jsonl"
        talk.write_text("{}\n")
        self.assertEqual(pending.lines(SID, SAID, str(talk)), SAID)
        # A turn that began and then failed did get its message
        self.turn("Begun", at=5)
        self.events({"type": "system", "subtype": "init"}, {"type": "nightdrive_end", "status": "error", "at": 6})
        self.assertEqual(self.mine(), [])

    def test_a_turn_that_ended_well(self):
        self.turn("Quiet")
        self.events({"type": "nightdrive_end", "status": "done", "at": 2})
        self.assertEqual(self.mine(), [])

    def test_plain(self):
        self.assertEqual(pending.plain({"role": "user", "text": "Hi", "pending": "queued"}), "> [queued] Hi")
        self.assertEqual(pending.plain({"role": "assistant", "text": "Hello"}), "Hello")


if __name__ == "__main__":
    unittest.main()
