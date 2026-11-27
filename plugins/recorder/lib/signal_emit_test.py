#!/usr/bin/env python3
"""Recorder's recording.done (#3760): `python3 plugins/recorder/lib/signal_emit_test.py`. A save sends it with the
recording's path, name and length; a save with nothing heard sends none; with no bus the save goes as before. The bus
is a datagram socket of the test's own in its runtime dir, as capture_test's home is."""

import json
import socket
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from capture_test import Env, RUN   # noqa: E402


class RecordingDone(Env):
    def setUp(self):
        super().setUp()
        path = Path(self.env["XDG_RUNTIME_DIR"]) / "nightdrive/emit.sock"
        path.parent.mkdir()
        self.bus = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.bus.bind(str(path))
        self.bus.settimeout(0.5)

    def tearDown(self):
        super().tearDown()
        self.bus.close()

    def signals(self):
        out = []
        try:
            while True:
                out.append(json.loads(self.bus.recv(65536)))
        except (TimeoutError, socket.timeout):
            return out

    def test_a_save_sends_recording_done(self):
        self.cap("record", "--name", "Standup")
        time.sleep(RUN)
        saved = self.cap("save")["saved"]
        [msg] = self.signals()
        self.assertEqual((msg["t"], msg["kind"], msg["src"]), ("recording.done", "event", "recorder"))
        self.assertEqual(msg["data"], {"path": saved["path"], "name": "Standup", "seconds": saved["duration"],
                                       "kind": "audio", "recovered": False, "transcribing": False})

    def test_nothing_heard_sends_nothing(self):
        self.cap("save", ok=False)   # nothing is being recorded
        self.assertEqual(self.signals(), [])

    def test_no_bus_saves_all_the_same(self):
        self.bus.close()
        (Path(self.env["XDG_RUNTIME_DIR"]) / "nightdrive/emit.sock").unlink()
        self.cap("record")
        time.sleep(RUN)
        self.assertTrue(Path(self.cap("save")["saved"]["path"]).exists())


if __name__ == "__main__":
    unittest.main()
