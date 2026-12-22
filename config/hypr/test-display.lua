-- The test screen (#3933, #4213): a headless output that Claude Code sessions open their test windows on, out of the
-- user's sight, and take their pictures from (grim draws a headless output as any other). `nightdrive testwin`
-- (scripts/testwin) makes it once and keeps it: each test window gets a place of its own on it (its slot), floating
-- at its size, and its picture is that slot. It used to make an output per window and remove it after, and every
-- output that came or went made each input capture client (Lan Mouse) open a new portal session, which
-- xdg-desktop-portal-hyprland 1.4.1 never frees: after a day of tests it ran out of file handles (#4211).
-- One output per scale (HEADLESS-AGENT-X100, -X200), as an output has one; this keeps the desk as it was meanwhile:
--
-- - It is far off, so the pointer can't stray there (Hyprland put a new output beside the desk's right edge).
-- - It has a named workspace of its own, its name: Hyprland gave a new output the lowest free number, so ⌘2 then went
--   to a screen nobody sees. Named workspaces have no number, so the bar's list skips them too.
-- - Its coming doesn't reload the config or arrange the workspaces (display.lua's monitor.added), which moved the
--   focus to another screen.
-- - The top bar and the drawer aren't on it (MainScreen.shown in Quickshell).
-- - The window testwin starts goes to its slot there, and the keyboard stays where it was (agent-windows.lua).
--
-- The state is in the runtime dir, as a rule set with hyprctl eval is gone at the next reload (another session's save):
-- one file per screen, "<width> <height> <scale> 0" (its size in logical px), written by testwin before it calls
-- NightdriveTestDisplays() and makes the output, so the output comes with these rules and never touches the desk; and
-- one per test window in win/, "<output> <x> <y> <width> <height> <scale> <pid>" (its slot, from the screen's corner).

local DIR = (os.getenv("XDG_RUNTIME_DIR") or "/tmp") .. "/nightdrive/testwin"
local PREFIX = "HEADLESS-AGENT-"
local WINDOW = "TESTWIN-"   -- a test window's name, in NIGHTDRIVE_TESTWIN
local NOWHERE = "TESTWIN-NOWHERE"   -- the workspace a refused window is on until it has gone
-- Far up and left of any desk, each next one a step further: virtual-display.lua's "away" screens are at -10000, 0
local FAR_X, FAR_Y, STEP = -40000, -40000, 5000
-- A test window is drawn as it would be on a screen of its own: its picture is the slot, without a border, a shadow
-- or rounded corners around it, nor dimmed or see-through when it hasn't the keyboard (which it never has)
local PLAIN = { border_size = "0", rounding = "0", no_shadow = "1", no_dim = "1", opaque = "1", no_blur = "1",
                no_anim = "1",
                focus_on_activate = "0" }   -- nor takes the keyboard by asking for it

local M = {}

function M.is(name) return type(name) == "string" and name:sub(1, #PREFIX) == PREFIX end
function M.window(name) return type(name) == "string" and name:sub(1, #WINDOW) == WINDOW end

local function screens()
    local list = {}
    local p = io.popen("ls -1 '" .. DIR .. "' 2>/dev/null")
    if not p then return list end
    for name in p:lines() do
        if M.is(name) and not name:find(".", 1, true) then   -- not a log (NAME.log)
            local f = io.open(DIR .. "/" .. name)
            local line = f and f:read("*l") or ""
            if f then f:close() end
            local w, h, s = line:match("^(%d+)%s+(%d+)%s+([%d.]+)")
            if w then list[#list + 1] = { name = name, w = w, h = h, scale = tonumber(s) } end
        end
    end
    p:close()
    table.sort(list, function (a, b) return a.name < b.name end)
    return list
end

-- The rules for each test screen in the state dir: at each load (display.lua), and from testwin before it makes one
function M.apply()
    for i, d in ipairs(screens()) do
        -- The state has the screen's size in logical px, the mode is in the output's pixels
        local px = function (v) return math.floor(tonumber(v) * d.scale + 0.5) end
        hl.monitor({ output = d.name, mode = px(d.w) .. "x" .. px(d.h) .. "@30", scale = d.scale,
                     position = (FAR_X - (i - 1) * STEP) .. "x" .. FAR_Y })
        hl.workspace_rule({ workspace = "name:" .. d.name, monitor = d.name, default = true })
    end
end
NightdriveTestDisplays = M.apply

-- A test window's slot, from its state file, or nil
local function slot(name)
    local f = io.open(DIR .. "/win/" .. name)
    if not f then return nil end
    local line = f:read("*l") or ""
    f:close()
    local out, x, y, w, h = line:match("^(%S+)%s+(%d+)%s+(%d+)%s+(%d+)%s+(%d+)")
    if not out then return nil end
    return { output = out, x = tonumber(x), y = tonumber(y), w = tonumber(w), h = tonumber(h) }
end

-- Each test window's first window (its address), which fills the slot: another one of the same program (a dialog)
-- comes centred on it at its own size. Gone at a reload, after which a new window takes the slot again.
local firsts = {}

-- A window of testwin's program (test-process.lua gives its name to agent-windows.lua): to the test screen's
-- workspace, into its slot, without following it there. False when it has no place there
function M.take(w, name)
    if not M.window(name) then return false end
    local s = slot(name)
    local m = s and hl.get_monitor(s.output)
    if not m then return false end
    local win = "address:" .. w.address
    hl.dispatch(hl.dsp.window.move({ workspace = "name:" .. s.output, follow = false, window = win }))
    hl.dispatch(hl.dsp.window.float({ action = "enable", window = win }))
    for prop, value in pairs(PLAIN) do
        pcall(hl.dispatch, hl.dsp.window.set_prop({ prop = prop, value = value, window = win }))
    end
    local first = firsts[name]
    if first and first ~= w.address and hl.get_window("address:" .. first) then
        local size = w.size or { x = s.w, y = s.h }
        hl.dispatch(hl.dsp.window.move({ x = m.x + s.x + math.max(0, math.floor((s.w - size.x) / 2)),
                                         y = m.y + s.y + math.max(0, math.floor((s.h - size.y) / 2)),
                                         exact = true, window = win }))
    else
        firsts[name] = w.address
        hl.dispatch(hl.dsp.window.resize({ x = s.w, y = s.h, exact = true, window = win }))
        hl.dispatch(hl.dsp.window.move({ x = m.x + s.x, y = m.y + s.y, exact = true, window = win }))
    end
    return true
end

-- Why Hyprland closed test window name's program, for testwin's next shot or keys ("<what> <why>")
function M.why(name, what, why)
    local f = M.window(name) and io.open(DIR .. "/" .. name .. ".layer", "w")
    if f then
        f:write(what .. " " .. why .. "\n")
        f:close()
    end
end

-- A test window with no place on the test screen: its program is killed. Out of sight first, on a workspace no screen
-- shows, as in the moment until it has gone the window was seen on the desk
function M.refuse(w)
    hl.dispatch(hl.dsp.window.move({ workspace = "name:" .. NOWHERE, follow = false, window = "address:" .. w.address }))
    os.execute(string.format("kill -KILL %d 2>/dev/null", w.pid))
end

function M.nowhere(workspace) return workspace == NOWHERE end

return M
