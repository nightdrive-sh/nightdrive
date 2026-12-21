#!/usr/bin/env python3
"""Scales and resolutions follow the display, not the port (#5636): a TV and a work display that take turns on HDMI-A-1
each keep their own, as `display` saves them and hypr/display-state.lua reads them. The old port lines ("HDMI-A-1 1.5")
become the display's that is on the port at the next load. Runs `display` with a fake hyprctl and display-state.lua in
plain Lua; nothing here touches a real screen."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
HYPR = SCRIPTS.parent
TV = "LG Electronics LG TV SSCR2 0x01010101"
WORK = "LG Electronics LG HDR 4K 0x0006756A"
WORK2 = "LG Electronics LG HDR 4K 0x0006729C"


def mon(name, desc, w=3840, h=2160, modes=("3840x2160@120.00Hz", "3840x2160@60.00Hz", "1920x1080@60.00Hz")):
    return {"name": name, "description": desc, "width": w, "height": h, "scale": 1.0, "refreshRate": 60.0,
            "focused": False, "transform": 0, "availableModes": list(modes)}


def lua_list(mons):
    return "{" + ", ".join(f'{{ name = {json.dumps(m["name"])}, description = {json.dumps(m["description"])} }}'
                           for m in mons) + "}"


@unittest.skipUnless(shutil.which("jq") and shutil.which("lua"), "display reads hyprctl with jq; the state is Lua's")
class Screens(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.state = self.home / ".local/state/nightdrive/display"
        self.state.parent.mkdir(parents=True)
        self.trial = self.home / "nightdrive/display-trial"
        self.bin = self.home / "bin"
        self.bin.mkdir()
        hyprctl = self.bin / "hyprctl"
        hyprctl.write_text(f'#!/bin/sh\n[ "$2" = monitors ] && cat "{self.home}/monitors.json" || true\n')
        hyprctl.chmod(0o755)
        self.env = {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(self.home)}

    def tearDown(self):
        self.tmp.cleanup()

    def plug(self, *mons):
        (self.home / "monitors.json").write_text(json.dumps(list(mons)))
        return list(mons)

    def display(self, *args):
        p = subprocess.run(["bash", str(SCRIPTS / "display"), *args], env=self.env, capture_output=True, text=True,
                           timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def load(self, mons, migrate=True):
        """display.lua's two calls for these screens: what the rules get, as "scale|mode <output or key> <value>"."""
        code = (f'package.path = "{HYPR}/?.lua;" .. package.path\n'
                f'local S = require("display-state")\nlocal list = {lua_list(mons)}\n'
                + ('S.migrate(list)\n' if migrate else '') +
                'local scales, modes, side = S.load(list)\n'
                'for k, v in pairs(scales) do print("scale " .. k .. " " .. v) end\n'
                'for k, v in pairs(modes) do print("mode " .. k .. " " .. v) end\n'
                'if side then print("builtin " .. side) end\n')
        p = subprocess.run(["lua", "-e", code], env=self.env, capture_output=True, text=True, timeout=10)
        self.assertEqual(p.returncode, 0, p.stderr)
        return sorted(p.stdout.splitlines())

    # --- the task's case: two displays in turn on one port ----------------------------------------------------------

    def test_two_displays_on_one_port_keep_their_own(self):
        self.plug(mon("HDMI-A-1", TV))
        self.display("scale", "HDMI-A-1", "1.2")
        self.plug(mon("HDMI-A-1", WORK))
        self.display("scale", "HDMI-A-1", "1.5")
        self.display("mode", "HDMI-A-1", "3840x2160@60.00")
        self.assertEqual(sorted(self.state.read_text().splitlines()),
                         [f"mode 3840x2160@60.00 desc:{WORK}", f"scale 1.2 desc:{TV}", f"scale 1.5 desc:{WORK}"])
        # The TV back on the port: its 1.2 and its preferred mode, not the work display's
        tv = self.load([mon("HDMI-A-1", TV)])
        self.assertIn("scale HDMI-A-1 1.2", tv)
        self.assertNotIn("mode HDMI-A-1 3840x2160@60.00", tv)
        self.assertIn(f"scale desc:{WORK} 1.5", tv)   # a rule waiting for the work display
        work = self.load([mon("HDMI-A-1", WORK)])
        self.assertIn("scale HDMI-A-1 1.5", work)
        self.assertIn("mode HDMI-A-1 3840x2160@60.00", work)
        # On another port, the same
        self.assertIn("scale DP-1 1.5", self.load([mon("DP-1", WORK)]))
        # What display json and list's callers see follows the display there now
        self.plug(mon("HDMI-A-1", TV))
        self.assertEqual(json.loads(self.display("json"))[0]["saved_scale"], 1.2)

    def test_two_of_one_model_by_serial(self):
        self.plug(mon("DP-1", WORK), mon("DP-2", WORK2))
        self.display("scale", "DP-1", "1.5")
        self.display("scale", "DP-2", "2")
        swapped = self.load([mon("DP-1", WORK2), mon("DP-2", WORK)])
        self.assertIn("scale DP-1 2", swapped)
        self.assertIn("scale DP-2 1.5", swapped)

    def test_twins_without_serials_go_by_port(self):
        self.plug(mon("DP-1", "Dell U2720"), mon("DP-2", "Dell U2720"))
        self.display("scale", "DP-2", "1.5")
        self.assertEqual(self.state.read_text(), "scale 1.5 DP-2\n")
        got = self.load([mon("DP-1", "Dell U2720"), mon("DP-2", "Dell U2720")])
        self.assertEqual([x for x in got if x.startswith("scale")], ["scale DP-2 1.5"])

    def test_laptop_panel_by_its_output(self):
        self.plug(mon("eDP-1", "BOE 0x0BCA", 2560, 1600, ("2560x1600@60.00Hz",)))
        self.display("scale", "eDP-1", "2")
        self.assertEqual(self.state.read_text(), "scale 2 eDP-1\n")

    def test_keep_card_pinned_to_the_display_asked_about(self):
        # The card's revert runs with the TV's key though the work display came onto the port meanwhile
        self.state.write_text(f"scale 1.5 desc:{WORK}\n")
        self.plug(mon("HDMI-A-1", WORK))
        p = subprocess.run(["bash", str(SCRIPTS / "display"), "scale", "HDMI-A-1", "1.2"], capture_output=True,
                           text=True, timeout=30, env={**self.env, "NIGHTDRIVE_DISPLAY_KEY": f"desc:{TV}"})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sorted(self.state.read_text().splitlines()),
                         [f"scale 1.2 desc:{TV}", f"scale 1.5 desc:{WORK}"])

    # --- the old port lines -----------------------------------------------------------------------------------------

    def test_port_lines_become_the_display_there(self):
        self.state.write_text("eDP-1 2\nbuiltin below\nDP-1 1.5\nmode HDMI-A-1 3840x2160@120.00\nHDMI-A-1 1.5\n")
        got = self.load([mon("eDP-1", "BOE"), mon("HDMI-A-1", TV)])
        self.assertIn("scale HDMI-A-1 1.5", got)
        self.assertIn("mode HDMI-A-1 3840x2160@120.00", got)
        self.assertIn("scale DP-1 1.5", got)   # its port not here: as it was, for whatever comes there
        self.assertIn("builtin below", got)
        self.assertEqual(sorted(self.state.read_text().splitlines()),
                         ["DP-1 1.5", "builtin below", f"mode 3840x2160@120.00 desc:{TV}", f"scale 1.5 desc:{TV}",
                          "scale 2 eDP-1"])
        # Then the work display on that port has none of the TV's
        work = self.load([mon("HDMI-A-1", WORK)])
        self.assertFalse([x for x in work if " HDMI-A-1 " in x], work)

    def test_own_line_wins_over_the_port_line(self):
        self.state.write_text(f"HDMI-A-1 1.5\nscale 1.2 desc:{TV}\n")
        self.assertIn("scale HDMI-A-1 1.2", self.load([mon("HDMI-A-1", TV)]))
        self.assertEqual(self.state.read_text(), f"scale 1.2 desc:{TV}\n")   # the port's line dropped

    def test_script_reads_and_replaces_a_port_line(self):
        self.state.write_text("HDMI-A-1 1.5\nmode HDMI-A-1 3840x2160@120.00\n")
        self.plug(mon("HDMI-A-1", TV))
        self.assertEqual(json.loads(self.display("json"))[0]["saved_scale"], 1.5)
        self.assertEqual(self.display("rates").split("\t")[2], "120.00")
        self.display("scale", "HDMI-A-1", "1.2")
        self.assertEqual(sorted(self.state.read_text().splitlines()),
                         ["mode HDMI-A-1 3840x2160@120.00", f"scale 1.2 desc:{TV}"])

    def test_before_any_screen_rules_wait_by_description(self):
        self.state.write_text(f"scale 1.2 desc:{TV}\nmode 3840x2160@120.00 desc:{TV}\nHDMI-A-1 1.5\n")
        got = self.load([])
        self.assertEqual(got, [f"mode desc:{TV} 3840x2160@120.00", "scale HDMI-A-1 1.5", f"scale desc:{TV} 1.2"])
        self.assertIn("HDMI-A-1 1.5", self.state.read_text())   # nothing to migrate to yet

    # --- the trial ---------------------------------------------------------------------------------------------------

    def test_trial_over_saved(self):
        self.state.write_text(f"scale 1.2 desc:{TV}\nmode 3840x2160@120.00 desc:{TV}\n")
        self.trial.parent.mkdir(parents=True, exist_ok=True)
        self.trial.write_text(f"scale 2 desc:{TV}\nmode auto desc:{TV}\nbad line here\n")
        got = self.load([mon("HDMI-A-1", TV)])
        self.assertEqual(got, ["scale HDMI-A-1 2"])


if __name__ == "__main__":
    unittest.main()
