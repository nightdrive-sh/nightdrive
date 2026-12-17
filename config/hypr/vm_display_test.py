#!/usr/bin/env python3
"""The scale a VM's screen gets (vm-display.lua), with a stand-in for Hyprland and sysfs: without the host's scale, the
largest that leaves room for Welcome (#4545); the host's and the user's own as they are."""

import os
import shutil
import subprocess
import unittest

LUA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vm-display.lua")

# io.open gives the virtual output's modes and the host's scale from the arguments; hl.monitor prints the rule
STAND_IN = """
local size, host, picked = arg[1], arg[2], tonumber(arg[3])
io.open = function(path)
    local text
    if path == "/sys/class/drm/card0-Virtual-1/modes" then text = size end
    if path == "/run/nightdrive-host-scale" and host ~= "" then text = host end
    return text and { read = function() return text end, close = function() end }
end
hl = { get_monitors = function() return {} end,
       monitor = function(r) print(r.output, r.mode, r.scale, r.position) end }
dofile(arg[0])({ ["Virtual-1"] = picked }, {})
"""


@unittest.skipUnless(shutil.which("lua"), "needs lua")
class VmDisplay(unittest.TestCase):
    def rule(self, size, host="", picked=""):
        # arg as a script's own: [0] is vm-display.lua
        args = "arg = { [0] = %s }\n" % ", ".join(f'"{a}"' for a in (LUA, size, host, picked))
        p = subprocess.run(["lua", "-e", args + STAND_IN], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        output, mode, scale, position = p.stdout.split()
        self.assertEqual((output, position), ("Virtual-1", "0x0"))   # not auto: a screen made beside it would push it
        return mode, float(scale)

    def test_small_screen_gets_a_smaller_scale(self):
        self.assertEqual(self.rule("1280x800"), ("1280x800", 1))
        self.assertEqual(self.rule("1024x768"), ("1024x768", 1))
        self.assertEqual(self.rule("1920x1080"), ("1920x1080", 1.5))

    def test_smaller_than_the_room_is_1(self):
        self.assertEqual(self.rule("800x600"), ("800x600", 1))

    def test_retina_window_stays_at_2(self):
        self.assertEqual(self.rule("2560x1600"), ("2560x1600", 2))
        self.assertEqual(self.rule("3024x1890"), ("3024x1890", 2))

    def test_mode_is_cut_to_what_the_scale_divides(self):
        self.assertEqual(self.rule("1891x1023"), ("1890x1023", 1.5))

    def test_host_and_picked_scale_win(self):
        self.assertEqual(self.rule("1280x800", host="2"), ("1280x800", 2))
        self.assertEqual(self.rule("1280x800", host="2", picked="1.25"), ("1280x800", 1.25))


if __name__ == "__main__":
    unittest.main()
