#!/usr/bin/env python3
"""Ferry's signals (ferry_signals.py, #3771): python3 ferry_signals_test.py. The diff on its own, then the script run as
the hook runs it, with a fake `ferry list --json` and a socket of its own standing in for the bus's emit socket."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ferry_signals as fs   # noqa: E402

NOW = 1_800_000_000.0
TEXT = {"id": "a1", "to": "computer", "kind": "text", "text": "my secret words", "from": "iPhone", "time": NOW - 1}
# As Ferry gives it: a file, with its MIME type (Ferry's docs/protocol.md › Items)
PHOTO = {"id": "b2", "to": "computer", "kind": "file", "type": "image/jpeg", "name": "IMG_1.jpg", "from": "iPhone",
         "time": NOW - 1, "path": "/home/u/Downloads/IMG_1.jpg"}
PDF = {"id": "d4", "to": "computer", "kind": "file", "type": "application/pdf", "name": "a.pdf", "from": "iPhone",
       "time": NOW - 1, "path": "/home/u/Downloads/a.pdf"}
FOR_PHONE = {"id": "c3", "to": "phone", "kind": "file", "name": "x.pdf", "for": "iphone", "time": NOW - 1}


class Diff(unittest.TestCase):
    def test_new_items_to_this_computer_are_received_and_never_a_texts_words(self):
        events, keep = fs.diff({"items": [TEXT, PHOTO, FOR_PHONE]}, {"items": [], "sent": 0}, NOW)
        self.assertEqual(events, [
            ("ferry.received", {"kind": "text", "name": "", "device": "iPhone", "path": ""}),
            ("ferry.received", {"kind": "image", "name": "IMG_1.jpg", "device": "iPhone",
                                "path": "/home/u/Downloads/IMG_1.jpg"})])
        self.assertEqual(keep["items"], ["a1", "b2", "c3"])
        self.assertNotIn("secret", json.dumps(events))

    def test_a_file_that_isnt_a_picture_stays_a_file(self):
        events, _ = fs.diff({"items": [PDF]}, {"items": [], "sent": 0}, NOW)
        self.assertEqual(events[0][1]["kind"], "file")

    def test_seen_items_send_nothing_again(self):
        self.assertEqual(fs.diff({"items": [TEXT]}, {"items": ["a1"], "sent": 0}, NOW)[0], [])

    def test_first_run_takes_only_the_fresh_ones(self):
        old = dict(PHOTO, id="old", time=NOW - 3600)
        events, _ = fs.diff({"items": [old, PHOTO]}, None, NOW)
        self.assertEqual([d["name"] for _, d in events], ["IMG_1.jpg"])

    def test_a_send_once_with_its_kind_never_what(self):
        last = {"time": NOW, "what": "my secret words", "to": "MacBook", "kind": "text", "name": "", "count": 1}
        events, keep = fs.diff({"items": [], "sent": last}, {"items": [], "sent": NOW - 60}, NOW)
        self.assertEqual(events, [("ferry.sent", {"kind": "text", "name": "", "count": 1, "device": "MacBook",
                                                  "waiting": False})])
        self.assertEqual(fs.diff({"items": [], "sent": last}, keep, NOW)[0], [])

    def test_an_older_ferry_without_kind_gives_none_of_what(self):
        last = {"time": NOW, "what": "my secret words", "to": "Studio", "waiting": True}
        [(_, data)] = fs.diff({"sent": last}, {"items": [], "sent": 0}, NOW)[0]
        self.assertEqual(data, {"kind": "", "name": "", "count": 0, "device": "Studio", "waiting": True})

    def test_a_failed_send_is_none(self):
        last = {"time": NOW, "what": "", "to": "", "error": "The clipboard has no text"}
        self.assertEqual(fs.diff({"sent": last}, {"items": [], "sent": 0}, NOW)[0], [])


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "run/nightdrive").mkdir(parents=True)
        self.bus = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.bus.bind(str(root / "run/nightdrive/emit.sock"))
        self.bus.settimeout(2)
        self.listing = root / "list.json"
        fake = root / "ferry"
        fake.write_text(f"#!/bin/sh\ncat '{self.listing}'\n")
        fake.chmod(0o755)
        self.env = {"PATH": os.environ["PATH"], "HOME": str(root), "XDG_RUNTIME_DIR": str(root / "run"),
                    "FERRY": str(fake)}

    def tearDown(self):
        self.bus.close()
        self.tmp.cleanup()

    def hook(self, listing):
        self.listing.write_text(json.dumps(listing))
        subprocess.run([sys.executable, "-I", str(HERE / "ferry_signals.py")], env=self.env, check=True)

    def test_received_once_across_runs(self):
        self.hook({"items": []})                       # the first run remembers an empty box
        photo = dict(PHOTO, time=0)                    # its time doesn't matter once there is a memory
        self.hook({"items": [photo]})
        s = json.loads(self.bus.recv(65536))
        self.assertEqual((s["t"], s["src"], s["data"]["name"]), ("ferry.received", "ferry", "IMG_1.jpg"))
        self.hook({"items": [photo]})
        self.bus.settimeout(0.2)
        with self.assertRaises(socket.timeout):
            self.bus.recv(65536)

    def test_ferry_missing_fails_nothing(self):
        self.env["FERRY"] = str(Path(self.tmp.name) / "none")
        subprocess.run([sys.executable, "-I", str(HERE / "ferry_signals.py")], env=self.env, check=True)


if __name__ == "__main__":
    unittest.main()
