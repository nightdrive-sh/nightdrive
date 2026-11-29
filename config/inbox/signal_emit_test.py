#!/usr/bin/env python3
"""Inbox's signals (signal_emit.py, #3771): python3 signal_emit_test.py. Runs the real command against a throwaway
inbox, with a socket of its own standing in for the bus's emit socket, so no bus of the user's is touched."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Signals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "run/nightdrive").mkdir(parents=True)
        self.bus = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.bus.bind(str(root / "run/nightdrive/emit.sock"))
        self.bus.settimeout(2)
        self.env = {"PATH": os.environ["PATH"], "HOME": str(root), "XDG_RUNTIME_DIR": str(root / "run"),
                    "XDG_DATA_HOME": str(root / "data")}

    def tearDown(self):
        self.bus.close()
        self.tmp.cleanup()

    def inbox(self, *args):
        out = subprocess.run([sys.executable, "-I", str(HERE / "cli.py"), *args, "--json"], env=self.env,
                             capture_output=True, text=True, check=True, cwd=self.tmp.name).stdout
        return json.loads(out)

    def signal(self):
        return json.loads(self.bus.recv(65536))

    def quiet(self):
        self.bus.settimeout(0.2)
        with self.assertRaises(socket.timeout):
            self.bus.recv(65536)
        self.bus.settimeout(2)

    def test_new_updated_read_archived(self):
        m = self.inbox("post", "Build ready", "--app", "Recorder", "--body", "a secret body", "--task", "3771")
        s = self.signal()
        self.assertEqual((s["t"], s["kind"], s["src"], s["key"]), ("inbox.new", "event", "inbox", m["id"]))
        self.assertEqual(s["data"], {"id": m["id"], "title": "Build ready", "from": "Recorder", "task": 3771})
        self.inbox("update", m["id"], "--app", "Recorder", "--append", "more")
        self.assertEqual(self.signal()["t"], "inbox.updated")
        self.inbox("show", m["id"], "--mark-read")
        self.assertEqual(self.signal()["t"], "inbox.read")
        self.inbox("read", m["id"])          # read already: nothing again
        self.quiet()
        self.inbox("archive", m["id"])
        s = self.signal()
        self.assertEqual((s["t"], s["data"]["id"]), ("inbox.archived", m["id"]))
        self.inbox("archive", m["id"], "--undo")   # back to the inbox: no event of its own
        self.quiet()

    def test_no_bus_no_failure(self):
        self.bus.close()
        os.unlink(Path(self.env["XDG_RUNTIME_DIR"]) / "nightdrive/emit.sock")
        self.assertEqual(self.inbox("post", "Still works", "--app", "x")["title"], "Still works")


if __name__ == "__main__":
    unittest.main()
