#!/usr/bin/env python3
"""`arrange`'s keys and save, through the command itself with a fake hyprctl (#4747): an external display goes by its
description, so its place follows it to another port, but two of one description (a model without distinct serials)
go by their outputs, as one key for both put them on top of each other."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ARRANGE = Path(__file__).resolve().parent / "arrange"
DELL = "Dell Inc. DELL P2419H"
LG = "LG Electronics LG HDR 4K 0x0006756A"


def mon(name, desc, x, y, w=1920, h=1080):
    return {"name": name, "description": desc, "make": desc.split(" ")[0], "model": "P2419H", "width": w, "height": h,
            "scale": 1, "x": x, "y": y, "transform": 0, "disabled": False}


class Keys(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.state = self.home / ".local/state/nightdrive/arrangement"
        self.bin = self.home / "bin"
        self.bin.mkdir()
        self.monitors = self.home / "monitors.json"
        hyprctl = self.bin / "hyprctl"
        hyprctl.write_text(f'#!/bin/sh\n[ "$2" = monitors ] && cat "{self.monitors}" || echo "[]"\n')
        hyprctl.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def arrange(self, *args, screens):
        self.monitors.write_text(json.dumps(screens))
        env = {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin"}
        out = subprocess.run([sys.executable, "-I", str(ARRANGE), "--json", "--no-reload", *args], env=env,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return {s["id"]: s for s in json.loads(out.stdout)["screens"]}

    def places(self):
        return [line for line in self.state.read_text().splitlines() if not line.startswith("#")]

    def test_twins_keep_their_own_places(self):
        twins = [mon("DP-1", DELL, 0, 0), mon("DP-2", DELL, 1920, 0)]
        self.arrange("move", "DP-2", "-1920", "0", screens=twins)
        lines = self.places()
        self.assertFalse([line for line in lines if "desc:" in line], lines)
        got = self.arrange(screens=twins)
        self.assertEqual({k: (s["x"], s["y"]) for k, s in got.items()}, {"DP-1": (1920, 0), "DP-2": (0, 0)})
        self.assertEqual({s["key"] for s in got.values()}, {"DP-1", "DP-2"})

    def test_twin_main_by_output(self):
        twins = [mon("DP-1", DELL, 0, 0), mon("DP-2", DELL, 1920, 0)]
        got = self.arrange("main", "DP-2", screens=twins)
        self.assertTrue(got["DP-2"]["main"])
        self.assertIn("main DP-2", self.places())

    def test_unique_display_by_description(self):
        self.arrange("side", "eDP-1", "below", "HDMI-A-1",
                     screens=[mon("HDMI-A-1", LG, 0, 0, 2560, 1440), mon("eDP-1", "Apple", 2560, 0, 1512, 982)])
        lines = self.places()
        self.assertIn(f"0 0 desc:{LG}", lines)
        self.assertIn("524 1440 eDP-1", lines)
        # Moved to another port, it keeps its place by its description
        got = self.arrange(screens=[mon("DP-3", LG, 500, 500, 2560, 1440), mon("eDP-1", "Apple", 2560, 0, 1512, 982)])
        self.assertEqual((got["DP-3"]["x"], got["DP-3"]["y"]), (0, 0))
        self.assertEqual((got["eDP-1"]["x"], got["eDP-1"]["y"]), (524, 1440))


if __name__ == "__main__":
    unittest.main()
