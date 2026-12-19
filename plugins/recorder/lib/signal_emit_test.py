#!/usr/bin/env python3
"""Recorder's signals (#3760, #3771): `python3 plugins/recorder/lib/signal_emit_test.py`. A save sends recording.done
with the recording's path, name and length; a save with nothing heard sends none; with no bus the save goes as before.
Record, pause, go on and new send recording.started and recording.paused; a transcript written, recording.transcribed.
The bus is a datagram socket of the test's own in its runtime dir, as capture_test's home is."""

import json
import socket
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import transcribe_test                # noqa: E402
from capture_test import Env, RUN   # noqa: E402


def bind(runtime):
    path = Path(runtime) / "nightdrive/emit.sock"
    path.parent.mkdir()
    bus = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    bus.bind(str(path))
    bus.settimeout(0.5)
    return bus


def drain(bus):
    out = []
    try:
        while True:
            out.append(json.loads(bus.recv(65536)))
    except (TimeoutError, socket.timeout):
        return out


class RecordingDone(Env):
    def setUp(self):
        super().setUp()
        self.bus = bind(self.env["XDG_RUNTIME_DIR"])

    def tearDown(self):
        super().tearDown()
        self.bus.close()

    def signals(self):
        return drain(self.bus)

    def test_a_save_sends_recording_done(self):
        self.cap("record", "--name", "Standup")
        time.sleep(RUN)
        saved = self.cap("save")["saved"]
        [started, msg] = self.signals()
        self.assertEqual((started["t"], started["data"]), ("recording.started", {"name": "Standup", "resumed": False}))
        self.assertEqual((msg["t"], msg["kind"], msg["src"]), ("recording.done", "event", "recorder"))
        self.assertEqual(msg["data"], {"path": saved["path"], "name": "Standup", "seconds": saved["duration"],
                                       "kind": "audio", "recovered": False, "transcribing": False,
                                       "from": "computer"})

    def test_nothing_heard_sends_nothing(self):
        self.cap("save", ok=False)   # nothing is being recorded
        self.assertEqual(self.signals(), [])

    def test_no_bus_saves_all_the_same(self):
        self.bus.close()
        (Path(self.env["XDG_RUNTIME_DIR"]) / "nightdrive/emit.sock").unlink()
        self.cap("record")
        time.sleep(RUN)
        self.assertTrue(Path(self.cap("save")["saved"]["path"]).exists())

    def test_pause_go_on_and_new(self):
        self.cap("record", "--name", "Talk")
        time.sleep(RUN)
        self.cap("record")                       # recording already: nothing
        self.cap("toggle")                       # paused
        self.cap("toggle")                       # goes on
        time.sleep(RUN)
        self.cap("new", "--name", "Next")        # Talk saved, Next begins
        got = [(m["t"], m["data"].get("name"), m["data"].get("resumed")) for m in self.signals()]
        self.assertEqual(got, [("recording.started", "Talk", False), ("recording.paused", "Talk", None),
                               ("recording.started", "Talk", True), ("recording.done", "Talk", None),
                               ("recording.started", "Next", False)])

    def test_pause_says_how_long(self):
        self.cap("record")
        time.sleep(RUN)
        self.cap("pause")
        paused = self.signals()[-1]
        self.assertEqual(paused["t"], "recording.paused")
        self.assertGreater(paused["data"]["seconds"], 0)


class Transcribed(unittest.TestCase):
    """transcribe_test's home (a fake Voxtype, a 2.5 min WAV), borrowed without running its tests again"""
    setUp, tearDown = transcribe_test.Transcribe.setUp, transcribe_test.Transcribe.tearDown
    py, status = transcribe_test.Transcribe.py, transcribe_test.Transcribe.status

    def test_a_transcript_written_sends_recording_transcribed(self):
        bus = bind(self.env["XDG_RUNTIME_DIR"])
        try:
            self.py("transcribe.py", "run", "Talk")
            [msg] = drain(bus)
        finally:
            bus.close()
        self.assertEqual((msg["t"], msg["src"]), ("recording.transcribed", "recorder"))
        self.assertEqual(msg["data"], {"path": str(self.rec / "Talk.wav"), "name": "Talk",
                                       "transcript": str(self.rec / "Talk.txt"),
                                       "model": msg["data"]["model"]})
        self.assertTrue(msg["data"]["model"])


if __name__ == "__main__":
    unittest.main()
