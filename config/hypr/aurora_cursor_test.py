#!/usr/bin/env python3
"""When Hyprland draws the pointer itself (aurora-cursor.lua, #6152), with stand-ins for Hyprland, the system's files and
the kernel's connectors: only on Aurora, and only with an external display. And its place in the config: before the
user's local.lua, which wins, and at the login screen."""

import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
LUA = os.path.join(HERE, "aurora-cursor.lua")

STAND_IN = """
local release, os_release, screens, connected = arg[1], arg[2], arg[3], arg[4]
local files = { ["/proc/sys/kernel/osrelease"] = release, ["/etc/os-release"] = os_release }
io.open = function (path)
    local text = files[path]
    return text and { read = function () return text end, close = function () end }
end
io.popen = function ()
    return { lines = function () return connected:gmatch("%S+") end, close = function () end }
end
local monitors = {}
for name in screens:gmatch("%S+") do monitors[#monitors + 1] = { name = name } end
hl = { get_monitors = function () return monitors end,
       config = function (c) print(c.cursor.no_hardware_cursors) end }
dofile(arg[0])
"""
AURORA_KERNEL, ASAHI_KERNEL, PC_KERNEL = "7.4.0-aurora24\n", "7.3.9-400.asahi.fc44.aarch64+16k\n", "7.3.9-200.fc44.x86_64\n"
AURORA_OS = 'NAME="Fedora Linux"\nVARIANT_ID=aurora\nID=fedora\n'
FEDORA_OS = 'NAME="Fedora Linux"\nVARIANT_ID=workstation\nID=fedora\n'


def connectors(*names):
    return " ".join(f"/sys/class/drm/card1-{n}/status" for n in names)


@unittest.skipUnless(shutil.which("lua"), "needs lua")
class AuroraCursor(unittest.TestCase):
    def software(self, kernel=AURORA_KERNEL, os_release=AURORA_OS, screens="", connected=""):
        args = "arg = { [0] = %s }\n" % ", ".join(f"[==[\n{a}]==]" for a in (LUA, kernel, os_release, screens, connected))
        p = subprocess.run(["lua", "-e", args + STAND_IN], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(p.stdout, ("", "1\n"))
        return p.stdout == "1\n"

    def test_external_display_on_aurora(self):
        self.assertTrue(self.software(screens="eDP-1 DP-1", connected=connectors("eDP-1", "DP-1")))
        self.assertTrue(self.software(screens="HDMI-A-1"))                    # the lid closed, or a Mac without a screen

    def test_first_load_and_a_mirror_by_the_connectors(self):
        self.assertTrue(self.software(connected=connectors("eDP-1", "DP-1")))
        self.assertTrue(self.software(screens="eDP-1", connected=connectors("eDP-1", "DP-1")))

    def test_own_screen_alone_keeps_the_hardware_cursor(self):
        self.assertFalse(self.software(connected=connectors("eDP-1")))
        self.assertFalse(self.software(screens="eDP-1", connected=connectors("eDP-1", "Writeback-1")))
        self.assertFalse(self.software(screens="eDP-1 HEADLESS-IPAD HEADLESS-AGENT-X200", connected=connectors("eDP-1")))

    def test_aurora_by_its_kernel_or_its_name(self):
        self.assertTrue(self.software(os_release=FEDORA_OS, screens="DP-1"))
        self.assertTrue(self.software(kernel=PC_KERNEL, screens="DP-1"))
        self.assertTrue(self.software(kernel=PC_KERNEL, os_release='VARIANT_ID="aurora"', screens="DP-1"))

    def test_asahi_and_a_pc_as_before(self):
        for kernel in (ASAHI_KERNEL, PC_KERNEL):
            self.assertFalse(self.software(kernel, FEDORA_OS, "eDP-1 DP-1", connectors("eDP-1", "DP-1")))

    def test_the_users_own_comes_after(self):
        with open(os.path.join(HERE, "hyprland.lua")) as f:
            config = f.read()
        self.assertLess(config.index('require("aurora-cursor")'), config.index('pcall(require, "local")'))

    def test_login_screen_has_it(self):
        def read(*path):
            with open(os.path.join(HERE, "..", "..", *path)) as f:
                return f.read()
        self.assertIn("/etc/greetd/aurora-cursor.lua", read("config/greeter/hyprland-greeter.lua"))
        # In place before the config that reads it, which has no login screen without it
        install = read("config/greeter/install.sh")
        self.assertLess(install.index("hypr/aurora-cursor.lua\" /etc/greetd/"), install.index("/etc/greetd/hyprland-greeter.lua"))
        # update compares what install.sh wrote: another list there would install it again at every update
        listed = [next(line.split("rev-parse ")[1].split(" 2>")[0] for line in read(*path).splitlines()
                       if "HEAD:../hypr/vm-display.lua" in line)
                  for path in (("config/greeter/install.sh",), ("bin", "nightdrive.d", "update.sh"))]
        self.assertEqual(listed[0], listed[1])
        self.assertIn("HEAD:../hypr/aurora-cursor.lua", listed[0])


if __name__ == "__main__":
    unittest.main()
