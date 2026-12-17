#!/usr/bin/env python3
"""The arrangement with a display missing (#4883), through `arrange` itself with a fake hyprctl: the displays left are
shown compacted so they touch, a change made then is saved as that set of displays' own, and the whole arrangement
(and the main display) is as it was once the missing one is back."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ARRANGE = Path(__file__).resolve().parent / "arrange"

LG_DP = "LG Electronics LG HDR 4K 0x0006729C"
LG_HDMI = "LG Electronics LG HDR 4K 0x0006756A"
WHOLE = f"""# The screens' places
524 1440 eDP-1
2560 0 desc:{LG_HDMI}
0 0 desc:{LG_DP}
main desc:{LG_HDMI}
"""


def mon(name, desc, x, y, w=3840, h=2160, scale=1.5):
    return {"name": name, "description": desc, "make": "LG Electronics" if desc else "", "model": "LG HDR 4K",
            "width": w, "height": h, "scale": scale, "x": x, "y": y, "transform": 0, "disabled": False}


EDP = mon("eDP-1", "Apple Computer Inc", 524, 1440, 3024, 1964)
HDMI = mon("HDMI-A-1", LG_HDMI, 2560, 0)
DP = mon("DP-1", LG_DP, 0, 0)


class Sets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.state = self.home / ".local/state/nightdrive/arrangement"
        self.state.parent.mkdir(parents=True)
        self.state.write_text(WHOLE)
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

    @staticmethod
    def touch(a, b):
        return a["x"] + a["w"] == b["x"] and min(a["y"] + a["h"], b["y"] + b["h"]) > max(a["y"], b["y"])

    def test_middle_gone_shown_together(self):
        got = self.arrange(screens=[EDP, HDMI])
        self.assertEqual((got["HDMI-A-1"]["x"], got["HDMI-A-1"]["y"]), (2560, 0))
        self.assertTrue(self.touch(got["eDP-1"], got["HDMI-A-1"]), got)
        self.assertTrue(got["HDMI-A-1"]["main"])
        self.assertEqual(self.state.read_text(), WHOLE)          # only shown: nothing saved

    def test_all_back_as_saved(self):
        got = self.arrange(screens=[EDP, HDMI, DP])
        self.assertEqual({k: (s["x"], s["y"]) for k, s in got.items()},
                         {"eDP-1": (524, 1440), "HDMI-A-1": (2560, 0), "DP-1": (0, 0)})

    def test_change_without_it_is_the_sets_own(self):
        self.arrange("side", "eDP-1", "below", "HDMI-A-1", screens=[EDP, HDMI])
        text = self.state.read_text()
        for line in WHOLE.splitlines()[1:]:
            self.assertIn(line, text)                             # the whole one kept
        self.assertIn(f"set desc:{LG_HDMI}|eDP-1", text)
        got = self.arrange(screens=[EDP, HDMI])                  # its own set: below, as chosen
        self.assertEqual(got["eDP-1"]["y"], got["HDMI-A-1"]["y"] + got["HDMI-A-1"]["h"])
        back = self.arrange(screens=[EDP, HDMI, DP])             # DP back: the whole one again
        self.assertEqual((back["eDP-1"]["x"], back["eDP-1"]["y"]), (524, 1440))
        self.assertEqual((back["DP-1"]["x"], back["DP-1"]["y"]), (0, 0))

    def test_main_kept_while_away(self):
        # The main display unplugged and the panel moved: DP stands in for it, but the saved main stays HDMI
        got = self.arrange("side", "eDP-1", "right", "DP-1", screens=[EDP, DP])
        self.assertTrue(got["DP-1"]["main"])
        self.assertIn(f"main desc:{LG_HDMI}", self.state.read_text())
        self.assertTrue(self.arrange(screens=[EDP, HDMI, DP])["HDMI-A-1"]["main"])

    def test_main_chosen_while_away_is_the_sets(self):
        self.arrange("main", "eDP-1", screens=[EDP, DP])
        self.assertTrue(self.arrange(screens=[EDP, DP])["eDP-1"]["main"])           # the set's own main
        self.assertTrue(self.arrange(screens=[EDP, HDMI, DP])["HDMI-A-1"]["main"])  # the whole one's, back with it
        whole = self.state.read_text().split("\nset ")[0]
        self.assertIn(f"main desc:{LG_HDMI}", whole)                            # what MainScreen.qml reads

    def test_main_chosen_where_it_is_changes_the_whole(self):
        self.arrange("main", "eDP-1", screens=[EDP, HDMI])
        self.assertTrue(self.arrange(screens=[EDP, HDMI, DP])["eDP-1"]["main"])

    def test_closed_lids_panel_moved_in_the_whole(self):
        # Docked with the lid closed, Settings › Display puts the laptop left of the main display
        closed = dict(EDP, disabled=True)
        self.arrange("side", "eDP-1", "left", "HDMI-A-1", screens=[closed, HDMI, DP])
        back = self.arrange(screens=[EDP, HDMI, DP])
        self.assertEqual(back["eDP-1"]["x"] + back["eDP-1"]["w"], back["HDMI-A-1"]["x"])
        self.assertEqual((back["DP-1"]["x"], back["DP-1"]["y"]), (0, 0))

    def test_virtual_moved_while_one_missing_leaves_the_whole(self):
        self.state.write_text(WHOLE + "5120 0 HEADLESS-IPAD\n")
        ipad = mon("HEADLESS-IPAD", "", 5120, 0, 2360, 1640, 2)
        self.arrange("side", "HEADLESS-IPAD", "left", screens=[EDP, HDMI, ipad])
        whole = self.state.read_text().split("\nset ")[0]
        self.assertNotIn("HEADLESS-IPAD", whole)       # vnc-display's side (now left) places it with DP back

    def test_whole_saved_when_all_there(self):
        self.arrange("side", "eDP-1", "below", "HDMI-A-1", screens=[EDP, HDMI])
        self.arrange("side", "eDP-1", "below", "DP-1", screens=[EDP, HDMI, DP])
        text = self.state.read_text()
        self.assertIn(f"set desc:{LG_HDMI}|eDP-1", text)          # the set kept for next time
        whole = text.split("\nset ")[0]
        self.assertIn(f"desc:{LG_DP}", whole)

    def test_scale_changed_while_one_missing_refits_the_whole(self):
        # #4893: eDP at 0,0 (1512 wide) and HDMI right of it; HDMI unplugged, eDP's scale makes it 1890 wide. Back,
        # HDMI is right of the wider panel, not over it
        self.state.write_text(f"0 0 eDP-1\n1512 0 desc:{LG_HDMI}\nset desc:{LG_HDMI}|eDP-1|x\n1512 0 desc:{LG_HDMI}\n"
                              "0 0 eDP-1\n")
        edp = mon("eDP-1", "Apple Computer Inc", 0, 0, 3024, 1964, 2)       # 1512 wide
        wider = dict(edp, scale=1.6)                                       # 1890 wide
        self.arrange("fit", "eDP-1", "1512x982", screens=[wider])
        text = self.state.read_text()
        self.assertIn(f"1890 0 desc:{LG_HDMI}", text.split("\nset ")[0])
        self.assertIn(f"1890 0 desc:{LG_HDMI}", text.split("\nset ")[1])     # another set's place too
        self.assertNotIn("set eDP-1", text)                                 # nothing here moved: no set frozen
        back = self.arrange(screens=[wider, mon("HDMI-A-1", LG_HDMI, 1890, 0)])
        self.assertTrue(self.touch(back["eDP-1"], back["HDMI-A-1"]), back)

    def test_fit_with_the_same_size_changes_nothing(self):
        self.arrange("fit", "eDP-1", "2016x1309", screens=[EDP, HDMI])
        whole = self.state.read_text().split("\nset ")[0]
        self.assertEqual(whole.splitlines()[1:], WHOLE.splitlines()[1:])


if __name__ == "__main__":
    unittest.main()
