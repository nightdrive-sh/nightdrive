#!/usr/bin/env python3
"""What is on its way to a session (pending.py, #3926): queued while a turn runs, sent until the turn has begun,
failed when the turn ended before it began, and nothing once its conversation has it."""

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pending  # noqa: E402
import pid_check  # noqa: E402
import runs  # noqa: E402

SID = "0b4b88fe-0000-4000-8000-000000000000"
SAID = [{"role": "user", "kind": "text", "text": "Do it"}, {"role": "assistant", "kind": "text", "text": "Done."}]


class Pending(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kept = runs.RUNS
        runs.RUNS = Path(self.tmp.name)

        self.turn_py = None

    def tearDown(self):
        runs.RUNS = self.kept
        if self.turn_py:
            self.turn_py.kill()
            self.turn_py.wait()
        self.tmp.cleanup()

    def events(self, *lines):
        with open(runs.files(SID)["events"], "a", encoding="utf-8") as f:
            for e in lines:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")

    def turn(self, prompt, at=1):
        self.events({"type": "nightdrive_turn", "prompt": prompt, "mode": "do", "at": at})

    def running(self, on=True):
        """A turn runs: a process that reads as its turn.py (runs.pid_of takes only that, #4704)"""
        pid = runs.files(SID)["pid"]
        if on and not self.turn_py:
            self.turn_py = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "turn.py", SID])
            for _ in range(100):        # its command line reads empty for a moment as it starts
                if pid_check.ours(self.turn_py.pid, SID):
                    break
                time.sleep(0.01)
        pid.write_text(f"{self.turn_py.pid}\n") if on else pid.unlink(missing_ok=True)

    def mine(self):
        return [(l["text"], l["pending"], l.get("error", "")) for l in pending.lines(SID, SAID) if l.get("pending")]

    def test_failed_when_its_turn_py_is_gone(self):
        # A power cut or a crash ended turn.py before the turn's end (#4704): failed, with Retry, not lost
        self.turn("Next, please", at=5)
        self.assertEqual(self.mine(), [("Next, please", "failed", "Interrupted")])
        self.running()
        self.assertEqual(self.mine(), [("Next, please", "sent", "")])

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
        # Claude Code's init comes before its transcript has the prompt: still on its way, not gone for a moment
        # (#4132), until the transcript shows it or Claude has answered
        self.events({"type": "system", "subtype": "init"})
        self.assertEqual(self.mine(), [("Next, please", "sent", "")])
        said = SAID + [{"role": "user", "kind": "text", "text": "Next, please"}]
        self.assertEqual(pending.lines(SID, said), said)
        self.events({"type": "assistant", "message": {"content": []}})
        self.assertEqual(self.mine(), [])

    def test_transcript_ahead_of_the_stream(self):
        self.turn("Done.")          # Claude's line, not the user's: still on its way
        self.running()
        self.assertEqual(self.mine(), [("Done.", "sent", "")])
        self.turn("Do it", at=2)    # the user's last line already: not twice
        self.assertEqual(self.mine(), [])

    def test_another_sessions_message_once_and_marked(self):
        # A session's message resumed with: its run's prompt has the line before it, the transcript shows it without
        # (transcript.said_line, #3938); while on its way it is marked as the session's, and not twice once taken
        head = "[From the session of task #12 Fix it: answer it with tasks_message 12.]"
        self.turn(head + "\n\nLanded.")
        self.running()
        line = pending.lines(SID, SAID)[-1]
        self.assertEqual((line["text"], line["pending"], line["from"]), ("Landed.", "sent", {"kind": "task", "task": 12,
                                                                                            "title": "Fix it"}))
        said = SAID + [{"role": "user", "kind": "text", "text": "Landed.", "from": line["from"]}]
        self.assertEqual(pending.lines(SID, said), said)

    def test_messages_joined_into_one_prompt_each_its_own_line(self):
        # What waited is one prompt (turn.take_queue): your words and a session's message each a line, as the
        # transcript will show them once taken (#3993); one still queued is marked as the session's too
        head = "[From the session of task #12 Fix it: answer it with tasks_message 12.]"
        self.turn("Look.\n\n" + head + "\n\nLanded.")
        self.running()
        runs.say(SID, head + "\n\nAnd tested.")
        shown = [(l["text"], l.get("pending"), (l.get("from") or {}).get("task")) for l in pending.lines(SID, SAID)]
        self.assertEqual(shown[-3:], [("Look.", "sent", None), ("Landed.", "sent", 12), ("And tested.", "queued", 12)])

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
        # A long one shows cut, and Retry sends all of it (#6111)
        self.turn("y" * (runs.CUT + 9), at=2)
        self.events({"type": "nightdrive_end", "status": "error", "message": "No", "at": 2})
        line = pending.lines(SID, SAID)[-1]
        self.assertEqual((len(line["text"]), line["whole"]), (runs.CUT, "y" * (runs.CUT + 9)))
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
        self.assertEqual(pending.plain({"role": "user", "text": "Landed.", "from": {"kind": "task", "task": 12}}),
                         "> [from #12] Landed.")
        self.assertEqual(pending.plain({"role": "user", "text": "Go", "from": {"kind": "pm", "project": "Deck"}}),
                         "> [from Deck PM] Go")


class FromLastTurn(unittest.TestCase):
    def test_read_back_from_the_end(self):
        # Read a block at a time from the end (#4709), a mark cut by a block's edge found too, the last one's bytes
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "s.events"
            turn = lambda n: json.dumps({"type": "nightdrive_turn", "n": n}) + "\n"
            for pad in range(runs.BLOCK - 40, runs.BLOCK + 5):
                body = turn(1) + "x" * pad + "\n" + turn(2) + "y" * (runs.BLOCK - 10) + "\n"
                path.write_text(body)
                self.assertEqual(pending._from_last_turn(path), body[body.index(turn(2)):].encode())
            path.write_text("no turn\n" * 20000)
            self.assertEqual(pending._from_last_turn(path), b"")
            self.assertEqual(pending._from_last_turn(Path(d) / "none"), b"")


if __name__ == "__main__":
    unittest.main()
