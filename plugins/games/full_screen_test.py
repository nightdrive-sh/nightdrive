#!/usr/bin/env python3
"""Which windows full-screen.lua takes for a game's, and what it does with them (#5939), with a stand-in for Hyprland's
hl. The native game is a real process, a program in a made-up Steam library, as it is told by /proc."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))

# One window opens on workspace 1 beside another (or alone), then closes; every dispatch is printed as a line. Timers run
# when the event is over, as Hyprland's do. arg: class, pid, floating, windows on workspace 1, where the rule put it, whether
# another window is full screen on 1
STAND_IN = """
package.path = arg[0] .. "/config/hypr/?.lua;" .. package.path
local class, pid, floating, count, rule_ws = arg[1], tonumber(arg[2]), arg[3] == "true", tonumber(arg[4]), tonumber(arg[5])
local handlers, timers, active = {}, {}, 1
local windows = { [1] = count, [2] = 0 }
local behind = arg[6] == "true" and { address = "0xb", fullscreen = 2, fullscreen_client = 2 } or nil
local function ws(id) return { id = id, fullscreen_window = id == 1 and behind or nil, get_windows = function () local l = {} for i = 1, windows[id] do l[i] = i end return l end } end
local w = { address = "0xa", class = class, initial_class = class, pid = pid, floating = floating, xwayland = true, fullscreen = 0 }
local function dsp(kind) return function (a) return { kind = kind, a = a } end end
hl = {
    window_rule = function () end,
    on = function (e, f) handlers[e] = f end,
    timer = function (f) table.insert(timers, f) end,
    get_active_workspace = function () return ws(active) end,
    get_window = function (a) if a == "address:0xb" then return behind end return w end,
    dsp = { focus = dsp("focus"), window = { move = dsp("move"), fullscreen = dsp("fullscreen"),
                                               fullscreen_state = dsp("fullscreen_state") } },
    dispatch = function (d)
        print(d.kind .. (d.a.workspace and " " .. d.a.workspace or ""))
        if d.kind == "move" then windows[1] = windows[1] - 1; windows[2] = 1; active = 2; w.workspace = ws(2) end
        if d.kind == "focus" then active = d.a.workspace end
    end,
}
local function run() while #timers > 0 do table.remove(timers, 1)() end end
dofile(arg[0] .. "/plugins/games/full-screen.lua")
run()
if rule_ws ~= 1 then active = rule_ws; handlers["workspace.active"]() end
windows[rule_ws] = windows[rule_ws] + 1
w.workspace = ws(rule_ws)
handlers["window.open"](w)
if behind then behind.fullscreen = 0 end     -- Hyprland ends it as the new window opens as a tile
run()
windows[w.workspace.id] = windows[w.workspace.id] - 1
handlers["window.close"](w)
run()
"""


@unittest.skipUnless(shutil.which("lua"), "needs lua")
class FullScreen(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def program(self, folder):
        """A running program in that folder: its pid."""
        path = os.path.join(self.dir, folder)
        os.makedirs(path)
        shutil.copy(shutil.which("sleep"), path + "/game")
        p = subprocess.Popen([path + "/game", "60"], executable=path + "/game")
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p.pid

    def opened(self, cls, pid=0, floating=False, others=1, rule_ws=1, big=False):
        args = [os.path.join(HERE, "../.."), cls, str(pid), str(floating).lower(), str(others), str(rule_ws), str(big).lower()]
        code = "arg = { [0] = %s }\n" % ", ".join(json.dumps(a) for a in args)
        p = subprocess.run(["lua", "-e", code + STAND_IN], capture_output=True, text=True, timeout=20)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.split("\n")[:-1]

    def test_a_proton_game_goes_back_to_where_it_was_started(self):
        # The rule has put it on 2, full screen, before it is open
        self.assertEqual(self.opened("steam_app_620", rule_ws=2), ["focus 1"])

    def test_a_native_game_gets_a_workspace_of_its_own(self):
        pid = self.program("steamapps/common/Splittown")
        self.assertEqual(self.opened("visplayer", pid), ["move emptym", "fullscreen", "focus 1"])

    def test_big_picture_is_full_screen_again_behind_a_native_game(self):
        pid = self.program("steamapps/common/Splittown")
        self.assertEqual(self.opened("visplayer", pid, big=True),
                         ["move emptym", "fullscreen", "fullscreen_state", "focus 1"])

    def test_alone_on_its_workspace_it_stays_there(self):
        pid = self.program("steamapps/common/Splittown")
        self.assertEqual(self.opened("visplayer", pid, others=0), ["fullscreen"])

    def test_other_programs_and_floating_windows_are_left_alone(self):
        game = self.program("steamapps/common/Splittown")
        self.assertEqual(self.opened("visplayer", game, floating=True), [])
        self.assertEqual(self.opened("steam", game), [])
        self.assertEqual(self.opened("firefox", self.program("usr/bin")), [])
        self.assertEqual(self.opened("zenity", self.program("steamapps/common/SteamLinuxRuntime_sniper")), [])


if __name__ == "__main__":
    unittest.main()
