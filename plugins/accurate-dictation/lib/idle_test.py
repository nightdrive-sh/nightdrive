#!/usr/bin/env python3
"""idle.py: the server unloads after its idle time, never under a recording, also one begun during a transcription or
during the first load, whose hold comes late (#4847)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from idle import HOLD_SECS, IDLE_SECS, Idle  # noqa: E402


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class IdleTime(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.idle = Idle(self.clock)

    def wait(self, secs):
        self.clock.now += secs

    def test_starts_held_and_a_transcription_ends_the_hold(self):
        self.wait(HOLD_SECS - 1)
        self.assertEqual(self.idle.idle_for(), 0)
        with self.idle.request():
            self.wait(2)
        self.wait(IDLE_SECS)
        self.assertEqual(self.idle.idle_for(), IDLE_SECS)

    def test_a_recording_begun_during_a_transcription_keeps_its_hold(self):
        self.wait(5)
        with self.idle.request():
            self.wait(1)
            self.idle.hold()      # the next dictation's key goes down while this one is transcribed
            self.wait(1)
        self.wait(45)             # a long recording
        self.assertEqual(self.idle.idle_for(), 0)
        self.idle.release()
        self.wait(IDLE_SECS)
        self.assertEqual(self.idle.idle_for(), IDLE_SECS)

    def test_release_without_a_transcription(self):
        self.idle.hold()
        self.wait(3)
        self.idle.release()
        self.wait(10)
        self.assertEqual(self.idle.idle_for(), 10)

    def first_load(self, order):
        """The first dictation starts the server; while it loads, that key is let go and the next goes down. Their
        calls waited for the socket and come now, with the transcription of the first, in the given order."""
        now = self.clock.now
        calls = {
            "hold1": lambda: self.idle.hold(now - 4),
            "release1": lambda: self.idle.release(now - 2),
            "hold2": lambda: self.idle.hold(now - 1),
        }
        for name in order:
            if name == "transcribe1":
                with self.idle.request(ended=now - 2):
                    self.wait(1)
            else:
                calls[name]()

    def test_a_hold_made_during_the_first_load_stays(self):
        orders = [["hold1", "release1", "transcribe1", "hold2"], ["hold2", "transcribe1", "release1", "hold1"],
                  ["transcribe1", "hold2", "hold1", "release1"], ["release1", "hold2", "transcribe1", "hold1"]]
        for order in orders:
            with self.subTest(order=order):
                self.setUp()
                self.wait(10)
                self.first_load(order)
                self.wait(45)             # the second recording, a long one
                self.assertEqual(self.idle.idle_for(), 0)
                self.idle.release()
                self.wait(IDLE_SECS)
                self.assertEqual(self.idle.idle_for(), IDLE_SECS)

    def test_a_late_hold_of_a_key_let_go_is_dropped(self):
        self.wait(10)
        self.idle.release(self.clock.now - 2)
        self.idle.hold(self.clock.now - 4)
        self.wait(IDLE_SECS)
        self.assertEqual(self.idle.idle_for(), IDLE_SECS + 2)

    def test_a_hold_made_as_whisper_cli_starts_stays(self):
        t = self.clock.now
        self.wait(10)
        self.idle.hold(t + 1)
        self.idle.release(t + 4)
        self.idle.hold(t + 4.1)       # the next key, before Voxtype has started whisper-cli
        with self.idle.request(ended=t + 4.3):
            self.wait(1)
        self.wait(45)
        self.assertEqual(self.idle.idle_for(), 0)

    def test_wall_clock_times(self):
        self.assertEqual(self.idle.from_wall("1700000010.5", wall=lambda: 1700000012.0), self.clock.now - 1.5)
        self.assertEqual(self.idle.from_wall("1700000010,5", wall=lambda: 1700000012.0), self.clock.now - 1.5)
        self.assertIsNone(self.idle.from_wall(None))
        self.assertIsNone(self.idle.from_wall(""))
        self.assertEqual(self.idle._at(self.clock.now + 5), self.clock.now)   # never in the future

    def test_the_mark_goes_before_the_server_does(self):
        # A key pressed while the server stops writes the mark again; removed after, its start would be skipped
        calls = []

        class Server:
            def shutdown(self):
                calls.append("shutdown")

        self.idle.release()
        self.wait(IDLE_SECS)
        self.idle.watch(Server(), lambda: calls.append("unmark"))
        self.assertEqual(calls, ["unmark", "shutdown"])


if __name__ == "__main__":
    unittest.main()
