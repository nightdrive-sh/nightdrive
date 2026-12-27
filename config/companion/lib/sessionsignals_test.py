"""A session's change on the signal bus has the snapshot's look come at once (sessionsignals.py, #6081): against a made-up
bus in a runtime folder of its own.

    .github/ci/check.py --test config/companion/lib/sessionsignals_test.py
"""
import json
import os
import queue
import socket
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sessionsignals  # noqa: E402


class SignalsTest(unittest.TestCase):
    def test_each_change_is_told_and_a_bus_that_comes_back_is_heard(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": d}), \
                mock.patch.object(sessionsignals.follow, "FIRST_S", 0.05):
            told = queue.Queue()
            sessionsignals.start(lambda: told.put(1))       # no bus yet
            os.mkdir(f"{d}/nightdrive")
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as bus:
                bus.bind(f"{d}/nightdrive/signals.sock")
                bus.listen()
                bus.settimeout(10)
                for _ in range(2):
                    conn, _ = bus.accept()
                    with conn, conn.makefile("rwb") as f:
                        self.assertEqual(json.loads(f.readline()), {"op": "watch", "patterns": ["session.status"]})
                        told.get(timeout=10)            # connected: a change may have been missed
                        f.write(b'{"t": "session.status", "data": {"status": "waiting"}}\n')
                        f.flush()
                        told.get(timeout=10)


if __name__ == "__main__":
    unittest.main()
