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

# Hyprland's side: windows, workspaces, and each dispatch printed as a line. Timers run when the test says a while has
# passed. arg: the checkout, then the test's own script, which opens and closes windows.
STAND_IN = """
package.path = arg[0] .. "/config/hypr/?.lua;" .. package.path
local handlers, timers, active = {}, {}, 1
windows, layer = {}, false
local function ws(id)
    local l, full = {}, nil
    for _, w in pairs(windows) do if w.on == id then l[#l + 1] = w; if w.fullscreen == 2 then full = w end end end
    return { id = id, name = tostring(id), fullscreen_window = full, get_windows = function () return l end }
end
local function empty()
    if #ws(active).get_windows() == 0 then return active end
    local i = 1
    while #ws(i).get_windows() > 0 do i = i + 1 end
    return i
end
local function of(win) return windows[win:match("address:(.*)")] end
local function dsp(kind) return function (a) return { kind = kind, a = a } end end
rules = {}
hl = {
    window_rule = function (r) rules[r.name] = r; r.set_enabled = function (_, on) r.on = on end; return r end,
    on = function (e, f) local all = handlers[e]; handlers[e] = function (w) if all then all(w) end f(w) end end,
    timer = function (f, o) table.insert(timers, { f = f, at = o.timeout }) end,
    get_active_workspace = function () return ws(active) end,
    get_window = of,
    get_windows = function () local l = {} for _, w in pairs(windows) do l[#l + 1] = w end return l end,
    get_workspaces = function () local l = {} for i = 1, 9 do if i == active or #ws(i).get_windows() > 0 then l[#l + 1] = ws(i) end end return l end,
    get_layers = function () return layer and { { mapped = true, keyboard_interactivity = 1 } } or {} end,
    dsp = { focus = dsp("focus"), window = { move = dsp("move"), close = dsp("close"), fullscreen_state = dsp("full") } },
    dispatch = function (d)
        local w = d.a.window and of(d.a.window)
        if d.kind == "move" then
            w.on = nil; w.on = d.a.workspace == "emptym" and empty() or tonumber(d.a.workspace) or d.a.workspace
            if d.a.follow then active = w.on; handlers["workspace.active"]() end
        elseif d.kind == "full" then w.fullscreen = d.a.internal
        elseif d.kind == "close" then windows[w.address] = nil
        elseif d.kind == "focus" then active = tonumber(d.a.workspace) or active; handlers["workspace.active"]() end
        print(d.kind .. " " .. (w and w.address .. " " or "") .. (d.a.workspace or d.a.internal or ""))
    end,
}
function wait()
    while #timers > 0 do
        local first = 1
        for i, t in ipairs(timers) do if t.at < timers[first].at then first = i end end
        table.remove(timers, first).f()
    end
end
-- What is due at once only
function hush()
    for i = #timers, 1, -1 do if timers[i].at <= 1 then table.remove(timers, i).f() end end
end
local function window(address, class, pid, title)
    return setmetatable({ address = address, class = class, title = title or "", initial_class = class, pid = pid, xwayland = true, fullscreen = 0 },
                        { __index = function (w, k) if k == "workspace" then return ws(w.on) end end })
end
-- As Hyprland's map: the rule's workspace and full screen, the latter not under a layer with the keyboard
function open(address, class, pid, floating, title)
    local w = window(address, class, pid, title)
    w.floating = floating or false
    local rule = class:match("^steam_app_%d+$") and not floating
    if rule and empty() ~= active then active = empty(); handlers["workspace.active"]() end
    w.on = active
    windows[address] = w
    handlers["window.open_early"](w)
    if not rule and not floating then for _, o in pairs(windows) do if o ~= w and o.on == w.on then o.fullscreen = 0 end end end
    handlers["window.open"](w)
    if rule and not layer then w.fullscreen = 2 end
end
function close(address) local w = windows[address]; windows[address] = nil; handlers["window.close"](w) end
function load() timers = {}; for e in pairs(handlers) do handlers[e] = nil end; dofile(arg[0] .. "/plugins/games/full-screen.lua"); wait() end
function shown() print("on " .. active) end
-- Steam's own window gives way as Big Picture opens, and is back on the workspace shown as it closes
function big_on() open("big", "steam", 0, false, "Steam Big Picture Mode"); windows.big.fullscreen = 2; windows.steam = nil; wait() end
function big_off() open("steam", "steam", 0, false, "Steam"); close("big"); wait() end
function games() return package.loaded["games-full-screen"] end
windows.desk = window("desk", "kitty", 0); windows.desk.on = 1
load()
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

    def play(self, script, **env):
        code = "arg = { [0] = %s }\n" % json.dumps(os.path.join(HERE, "../.."))
        p = subprocess.run(["lua", "-e", code + STAND_IN + script], capture_output=True, text=True, timeout=20,
                           env={**os.environ, "XDG_CACHE_HOME": self.dir, **env})
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.split("\n")[:-1]

    def test_a_proton_game_goes_back_to_where_it_was_started(self):
        # The rule does the rest
        self.assertEqual(self.play('open("g", "steam_app_620", 0) wait() shown() close("g") wait()'), ["on 2", "focus 1"])

    def test_a_native_game_gets_a_workspace_of_its_own(self):
        pid = self.program("steamapps/common/Splittown")
        self.assertEqual(self.play(f'open("g", "visplayer", {pid}) wait() shown() close("g") wait()'),
                         ["move g emptym", "full g 2", "on 2", "focus 1"])

    def test_alone_on_its_workspace_it_stays_there(self):
        pid = self.program("steamapps/common/Splittown")
        self.assertEqual(self.play(f'windows = {{}} open("g", "visplayer", {pid}) wait() close("g") wait() shown()'),
                         ["full g 2", "on 1"])

    def test_big_picture_is_full_screen_again_behind_a_native_game(self):
        pid = self.program("steamapps/common/Splittown")
        self.assertEqual(self.play(f'windows.desk.fullscreen = 2 open("g", "visplayer", {pid}) wait()'),
                         ["move g emptym", "full g 2", "full desk 2"])

    def test_a_splash_then_the_game_goes_back_to_the_desktop(self):
        after = 'open("splash", "steam_app_620", 0) wait() close("splash") open("g", "steam_app_620", 0) wait() close("g") wait()'
        beside = 'open("splash", "steam_app_620", 0) wait() open("g", "steam_app_620", 0) wait() close("splash") wait() close("g") wait()'
        self.assertEqual(self.play(after), ["focus 1"])
        self.assertEqual(self.play(beside), ["focus 1"])

    def test_a_game_that_opens_under_the_launcher_is_full_screen_too(self):
        self.assertEqual(self.play('layer = true open("g", "steam_app_620", 0) wait()'), ["full g 2"])

    def test_a_reload_in_the_middle_keeps_the_way_back(self):
        self.assertEqual(self.play('open("g", "steam_app_620", 0) wait() load() close("g") wait()'), ["focus previous"])

    def test_big_picture_and_back(self):
        """A workspace of its own; then where it was opened, and Steam's window as it was: out of sight, or on its workspace"""
        self.assertEqual(self.play("big_on() shown() big_off() shown()"), ["move big emptym", "on 2", "close steam ", "focus 1", "on 1"])
        self.assertEqual(self.play('open("steam", "steam", 0, false, "Steam") big_on() big_off() shown()'),
                         ["move big emptym", "move steam 1", "focus 1", "on 1"])

    def test_a_game_from_big_picture_closes_back_to_it(self):
        self.assertEqual(self.play('big_on() open("g", "steam_app_620", 0) wait() shown() close("g") wait() shown() big_off() shown()'),
                         ["move big emptym", "on 3", "focus 2", "on 2", "close steam ", "focus 1", "on 1"])
        self.assertEqual(self.play('big_on() open("g", "steam_app_620", 0) wait() big_off() close("g") wait() shown()')[-2:],
                         ["focus 1", "on 1"], "Big Picture closed meanwhile")

    def test_to_the_desktop_with_the_game_left_running(self):
        self.assertEqual(self.play('open("g", "steam_app_620", 0) wait() games().leave() shown()'), ["focus 1", "on 1"])
        self.assertEqual(self.play('big_on() open("g", "steam_app_620", 0) wait() games().leave() shown()'), ["move big emptym", "focus 1", "on 1"])
        self.assertEqual(self.play('open("g", "steam_app_620", 0) wait() load() games().leave()'), ["focus previous"])
        # Alone on the first workspace: an empty one
        self.assertEqual(self.play('windows = {} open("g", "steam_app_620", 0) wait() games().leave()')[-1:], ["focus emptym"])

        self.assertEqual(self.play('windows = {} big_on() shown() open("g", "steam_app_620", 0) wait() games().leave()'),
                         ["on 1", "focus emptym"], "nor to Big Picture, where the desktop was empty")

    def test_a_big_picture_nobody_asked_for_stays_out_of_sight(self):
        self.assertEqual(self.play('games().refuse(3000) open("big", "steam", 0, false, "Steam Big Picture Mode") hush() shown() big_off() shown()'),
                         ["move big special:steam-away", "on 1", "close steam ", "on 1"])
        self.assertEqual(self.play("games().refuse(3000) wait() big_on()"), ["move big emptym"], "asked for later")
        self.assertEqual(self.play("games().refuse(3000) games().allow() big_on() shown()"), ["move big emptym", "on 2"], "asked for at once")
        self.assertEqual(self.play('games().refuse(3000) open("big", "steam", 0, false, "Steam Big Picture Mode") hush() games().allow() shown() big_off() shown()'),
                         ["move big special:steam-away", "move big emptym", "full big 2", "on 2", "close steam ", "focus 1", "on 1"], "and one already away")
        rules = 'print(rules["games-refused"].on, rules["games-refused-steam"].on)'
        self.assertEqual(self.play(f"{rules} games().refuse(3000) {rules} wait() {rules}"), ["false\tfalse", "true\ttrue", "false\tfalse"])

    def test_other_programs_and_floating_windows_are_left_alone(self):
        game = self.program("steamapps/common/Splittown")
        for cls, pid, floating in (("visplayer", game, "true"), ("steam", game, "false"),
                                   ("firefox", self.program("usr/bin"), "false"),
                                   ("zenity", self.program("steamapps/common/SteamLinuxRuntime_sniper"), "false")):
            self.assertEqual(self.play(f'open("w", "{cls}", {pid}, {floating}) wait() close("w") wait()'), [], cls)

    def test_steams_software_is_no_game(self):
        os.makedirs(self.dir + "/nightdrive")
        with open(self.dir + "/nightdrive/steam-appinfo.json", "w") as f:
            json.dump({"key": {}, "apps": {"620": {"name": "Portal 2", "type": "game"},
                                           "365670": {"name": "Blender", "type": "application"}}}, f)
        os.environ["SteamAppId"] = "365670"
        self.addCleanup(os.environ.pop, "SteamAppId")
        pid = self.program("steamapps/common/Blender")
        self.assertEqual(self.play(f'print(rules["games-not-software"].match.class) open("w", "blender", {pid}) wait()'),
                         ["^steam_app_(365670)$"])


if __name__ == "__main__":
    unittest.main()
