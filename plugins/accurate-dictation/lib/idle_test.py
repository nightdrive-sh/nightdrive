#!/usr/bin/env python3
"""idle.py: the server unloads after its idle time, never under a recording, also one begun during a transcription."""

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
