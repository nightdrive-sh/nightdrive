-- A window a Claude Code session opens itself (a test terminal, an app's preview, a demo: #3168) doesn't take the
-- keyboard from whoever is typing, on any workspace. It opens where it would, tiled, and you click it when you want it.
--
-- Such a window is known by its process: Claude Code runs its commands with CLAUDECODE=1, which a program started from
-- them inherits (setsid and nohup too). The sessions that terminal-or-claude opens clear it (they have rules of their own,
-- rules.lua), and so does anything started through Hyprland (hyprctl dispatch exec) or another program's running
-- instance (a browser's new window, Ghostty's): those still open as any window does.
--
-- Hyprland has no rule that matches a process, but its map runs window.open_early after the rules are read and before
-- the window joins a group or is focused (Window.cpp's map, 0.57). There the window gets no_focus, and group.auto_group
-- is off until window.open, which comes after the group's choice and before the focus's: so the keyboard never leaves
-- the window you type in. Taking it back afterwards (as before, #4185) still flashed: the window you typed in went
-- inactive and active again within a few milliseconds, its border and its text field's cursor blinking each time a
-- session opened a test window, and a group you were in showed the new tab for a frame. no_focus is lifted once the
-- map is over, so the window can be clicked into as any other.
-- The focus is still given back in window.open when it went there anyway (a Hyprland whose order differs).
-- While a layer has the keyboard (the launcher, a menu: keyboard-layer.lua, #3206), Hyprland gave the window none, and
-- any focus dispatch here would take the keyboard from the layer: then nothing is focused.
--
-- One started by `nightdrive testwin` (NIGHTDRIVE_TESTWIN=<output> in its environment, set whether or not a session
-- started it) goes to that test screen instead, out of sight (test-display.lua, #3933).

local MARK = "\0CLAUDECODE=1\0"   -- in /proc/PID/environ, NUL-separated (a NUL is put before the first variable)

local held = require("keyboard-layer").held
local TestDisplay = require("test-display")
local quiet_focus = require("quiet-focus")   -- gives the keyboard back without moving the pointer

-- The window's process environment, a NUL before each variable, or nil
local function environ(w)
    if not (w and w.pid and w.pid > 0) then return nil end
    local f = io.open("/proc/" .. w.pid .. "/environ", "rb")
    if not f then return nil end
    local env = f:read("a") or ""
    f:close()
    return "\0" .. env
end

-- The window that had the keyboard before w: the lowest focus history id but w's own
local function before(w)
    local prev
    for _, o in ipairs(hl.get_windows() or {}) do
        if o.address ~= w.address and o.mapped and o.focus_history_id
            and (not prev or o.focus_history_id < prev.focus_history_id) then prev = o end
    end
    return prev
end

-- What an agent's window is: its test screen's name (from testwin) or true, else nil
local function agent(w)
    local env = environ(w)
    if not env then return nil end
    local test = env:match("\0NIGHTDRIVE_TESTWIN=([^\0]+)")
    if test then return test end
    return env:find(MARK, 1, true) and true or nil
end

-- Windows in their map: address -> { kind = agent(w), regroup = auto_group to turn back on }
local mapping = {}

-- auto_group back as it was, once the group's choice for this window is made
local function regroup(p)
    if p.regroup then
        p.regroup = false
        hl.config({ group = { auto_group = true } })
    end
end

hl.on("window.open_early", function (w)
    local kind = w and agent(w)
    if not kind then return end
    local p = { kind = kind, regroup = hl.get_config("group.auto_group") == true }
    mapping[w.address] = p
    local win = "address:" .. w.address
    hl.dispatch(hl.dsp.window.set_prop({ prop = "no_focus", value = "1", window = win }))
    if p.regroup then hl.config({ group = { auto_group = false } }) end
    -- After the map (a timer runs only once it has returned): it can be focused again, and auto_group is back even if
    -- window.open never came
    hl.timer(function ()
        regroup(p)
        if mapping[w.address] == p then mapping[w.address] = nil end
        pcall(hl.dispatch, hl.dsp.window.set_prop({ prop = "no_focus", value = "unset", window = win }))
    end, { timeout = 1, type = "oneshot" })
end)

hl.on("window.open", function (w)
    if not w then return end
    local p = mapping[w.address]
    local kind = p and p.kind or agent(w)
    if not kind then return end
    if p then regroup(p) end
    local test = kind ~= true and kind or nil
    local prev = before(w)
    if w.group then w.group:remove(w) end
    local away = test and TestDisplay.is(test) and TestDisplay.take(w, test)
    local now = hl.get_active_window()
    if now and now.address == w.address and not held() then
        if prev then
            quiet_focus({ window = "address:" .. prev.address })
        elseif away then
            -- Nothing had the keyboard: it stays on the desk's screen under the pointer, not on the test screen
            local here = hl.get_monitor_at_cursor()
            if here then quiet_focus({ monitor = here.name }) end
        end
    end
end)
