#!/usr/bin/env python3
"""Notes' signals (signal_emit.py, #3770): python3 signal_emit_test.py. Runs the real command against a throwaway
~/Notes, with a socket of its own standing in for the bus's emit socket, so no bus of the user's is touched. The
quiet time before note.saved is cut to a fraction of a second (NIGHTDRIVE_NOTES_QUIET)."""

import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUIET = 0.6


class Signals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="nsig", dir="/tmp")   # a socket's path is at most 107 bytes
        root = Path(self.tmp.name)
        (root / "run/nightdrive").mkdir(parents=True)
        self.bus = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.bus.bind(str(root / "run/nightdrive/emit.sock"))
        self.bus.settimeout(3)
        self.env = {"PATH": os.environ["PATH"], "HOME": str(root), "XDG_RUNTIME_DIR": str(root / "run"),
                    "NOTES_DIR": str(root / "Notes"), "NIGHTDRIVE_NOTES_QUIET": str(QUIET)}
        (root / "Notes").mkdir()

    def tearDown(self):
        self.bus.close()
        self.tmp.cleanup()

    def notes(self, *args, stdin="", env=None):
        out = subprocess.run([sys.executable, str(HERE / "notes.py"), args[0], "--json", *args[1:]], input=stdin,
                             env={**self.env, **(env or {})}, capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def signal(self):
        return json.loads(self.bus.recv(65536))

    def nothing(self, wait=0.2):
        self.bus.settimeout(wait)
        with self.assertRaises(socket.timeout):
            self.bus.recv(65536)
        self.bus.settimeout(3)

    def test_create_rename_move(self):
        n = self.notes("create", "Trip plan", stdin="pack")
        s = self.signal()
        self.assertEqual((s["t"], s["src"], s["key"]), ("note.created", "notes", n["id"]))
        self.assertEqual(s["data"], {"note": "Trip plan.md", "name": "Trip plan", "folder": "", "by": "user"})
        n = self.notes("rename", "--", n["id"], "Summer trip", env={"NIGHTDRIVE_MCP": "1"})
        s = self.signal()
        self.assertEqual((s["t"], s["data"]["name"], s["data"]["was"], s["data"]["by"]),
                         ("note.renamed", "Summer trip", "Trip plan", "claude"))
        n = self.notes("move", "--", n["id"], "Travel")
        s = self.signal()
        self.assertEqual((s["t"], s["data"]["folder"], s["data"]["note"], s["data"]["was"]),
                         ("note.moved", "Travel", "Travel/Summer trip.md", ""))
        self.notes("move", "--", n["id"], "Travel")   # already there: no move, no signal
        self.nothing()

    def test_untitled_is_created_when_named(self):
        n = self.notes("create", "--untitled")
        self.nothing()
        path = Path(self.env["NOTES_DIR"]) / n["id"]
        path.write_text("# Groceries\n\nmilk\n", encoding="utf-8")
        self.notes("refile", "--", n["id"], "Untitled")
        s = self.signal()
        self.assertEqual((s["t"], s["data"]["name"]), ("note.created", "Groceries"))

    def test_discarded_named_note_is_trashed(self):
        n = self.notes("create", "Empty one", stdin="")
        self.assertEqual(self.signal()["t"], "note.created")
        text = (Path(self.env["NOTES_DIR"]) / n["id"]).read_text(encoding="utf-8")   # its heading only
        self.notes("discard", "--expect", self.md5(text), n["id"])
        s = self.signal()
        self.assertEqual((s["t"], s["key"], s["data"]["name"], s["data"]["discarded"]),
                         ("note.trashed", n["id"], "Empty one", True))
        u = self.notes("create", "--untitled")   # never told as created: its discard sends nothing
        text = (Path(self.env["NOTES_DIR"]) / u["id"]).read_text(encoding="utf-8")
        self.notes("discard", "--expect", self.md5(text), u["id"])
        self.nothing()

    @staticmethod
    def md5(text):
        return hashlib.md5(text.encode()).hexdigest()

    def test_saves_come_as_one_after_the_quiet(self):
        n = self.notes("create", "Log", stdin="")
        self.signal()
        started = time.time()
        for i in range(4):
            self.notes("write", n["id"], stdin=f"# Log\n\nline {i}\n")
            last = time.time()
            time.sleep(QUIET / 3)
        s = self.signal()
        self.assertEqual((s["t"], s["key"], s["data"]["name"]), ("note.saved", n["id"], "Log"))
        self.assertGreaterEqual(time.time() - last, QUIET * 0.8)
        self.assertGreater(time.time() - started, QUIET * 4 / 3)
        self.nothing(QUIET * 1.5)

    def test_no_bus_no_failure(self):
        self.bus.close()
        os.unlink(Path(self.env["XDG_RUNTIME_DIR"]) / "nightdrive/emit.sock")
        self.assertEqual(self.notes("create", "Still works", stdin="")["title"], "Still works")


if __name__ == "__main__":
    unittest.main()
