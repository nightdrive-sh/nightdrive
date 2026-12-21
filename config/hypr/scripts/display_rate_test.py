#!/usr/bin/env python3
"""`display rate` with a fake hyprctl (#4747): the rate goes in as the display lists the mode (the 59.95 it has for
`rates`' 60), so `mode` and its --keep trial take it, and auto drops the saved mode. --keep itself asks on screen
(config/mcp/keep.py), so it isn't run here."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

DISPLAY = Path(__file__).resolve().parent / "display"
MON = {"name": "DP-1", "description": "Dell", "width": 2560, "height": 1440, "scale": 1, "refreshRate": 143.97,
       "availableModes": ["2560x1440@143.97Hz", "2560x1440@59.95Hz", "1920x1080@60.00Hz"]}


@unittest.skipUnless(shutil.which("jq"), "display reads hyprctl's JSON with jq")
class Rate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.state = self.home / ".local/state/nightdrive/display"
        self.bin = self.home / "bin"
        self.bin.mkdir()
        (self.home / "monitors.json").write_text(json.dumps([MON]))
        hyprctl = self.bin / "hyprctl"
        hyprctl.write_text(f'#!/bin/sh\n[ "$2" = monitors ] && cat "{self.home}/monitors.json" || true\n')
        hyprctl.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def display(self, *args):
        env = {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(self.home)}
        return subprocess.run(["bash", str(DISPLAY), *args], env=env, capture_output=True, text=True, timeout=30)

    def test_rate_saved_as_listed(self):
        out = self.display("rate", "DP-1", "59.95")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.state.read_text(), "mode 2560x1440@59.95 desc:Dell\n")

    def test_auto_drops_it(self):
        self.display("rate", "DP-1", "59.95")
        out = self.display("rate", "DP-1", "auto")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.state.read_text(), "")

    def test_unknown_output(self):
        self.assertNotEqual(self.display("rate", "HDMI-A-9", "60").returncode, 0)


if __name__ == "__main__":
    unittest.main()
