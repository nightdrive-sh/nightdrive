#!/usr/bin/env python3
"""`status volume` (#4746): the icon for wpctl's answer, crossed out when there is none (no default sink, PipeWire
down) rather than drawn as a normal volume. A stub wpctl on PATH; nothing reaches the sound server.
Run with `.github/ci/check.py --test config/topbar/scripts/status_volume_test.py`."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

STATUS = str(Path(__file__).resolve().parent / "status")


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class StatusVolume(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wpctl = Path(self.tmp.name, "wpctl")
        self.env = dict(os.environ, PATH=f"{self.tmp.name}:{os.environ['PATH']}")

    def tearDown(self):
        self.tmp.cleanup()

    def status(self, body):
        self.wpctl.write_text("#!/bin/bash\n" + body + "\n")
        self.wpctl.chmod(0o755)
        out = subprocess.run(["bash", STATUS, "volume"], env=self.env, capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    def test_levels(self):
        self.assertEqual(self.status("echo 'Volume: 0.30'")["icon"], "volume-1")
        self.assertEqual(self.status("echo 'Volume: 0.80'")["icon"], "volume-2")

    def test_muted(self):
        self.assertEqual(self.status("echo 'Volume: 0.80 [MUTED]'"), {"icon": "volume-x", "text": "", "class": "off"})

    def test_no_answer(self):
        self.assertEqual(self.status("echo 'Could not connect to PipeWire' >&2; exit 1"),
                         {"icon": "volume-x", "text": "", "class": "off"})
        self.assertEqual(self.status("exit 0"), {"icon": "volume-x", "text": "", "class": "off"})


if __name__ == "__main__":
    unittest.main()
