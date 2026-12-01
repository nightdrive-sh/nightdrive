-- A session's test screen (#3933): a headless output that a Claude Code session opens its test windows on, out of the
-- user's sight, and takes their pictures from (grim draws a headless output as any other). `nightdrive testwin`
-- (scripts/testwin) makes one per window and removes it after; this keeps the desk as it was meanwhile:
--
-- - It is far off, so the pointer can't stray there (Hyprland put a new output beside the desk's right edge).
-- - It has a named workspace of its own, its name: Hyprland gave a new output the lowest free number, so ⌘2 then went
--   to a screen nobody sees. Named workspaces have no number, so the bar's list skips them too.
-- - Its coming and going doesn't reload the config or arrange the workspaces (display.lua's monitor.added), which
--   moved the focus to another screen.
-- - The top bar and the drawer aren't on it (MainScreen.shown in Quickshell).
-- - The window testwin starts goes there, fullscreen, and the keyboard stays where it was (agent-windows.lua).
--
-- The state is one file per screen in the runtime dir, as a rule set with hyprctl eval is gone at the next reload
-- (another session's save): "<width> <height> <scale> <pid>". testwin writes it and calls NightdriveTestDisplays() before
-- it makes the output, so the output comes with these rules and never touches the desk.

local DIR = (os.getenv("XDG_RUNTIME_DIR") or "/tmp") .. "/nightdrive/testwin"
local PREFIX = "HEADLESS-AGENT-"
-- Far up and left of any desk, each next one a step further: virtual-display.lua's "away" screens are at -10000, 0
local FAR_X, FAR_Y, STEP = -40000, -40000, 5000

local M = {}

function M.is(name) return type(name) == "string" and name:sub(1, #PREFIX) == PREFIX end

local function screens()
    local list = {}
    local p = io.popen("ls -1 '" .. DIR .. "' 2>/dev/null")
    if not p then return list end
    for name in p:lines() do
        if M.is(name) and not name:find(".", 1, true) then   -- not its program's log (NAME.log)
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
        -- The state has the window's size in logical px, the mode is in the output's pixels
        local px = function (v) return math.floor(tonumber(v) * d.scale + 0.5) end
        hl.monitor({ output = d.name, mode = px(d.w) .. "x" .. px(d.h) .. "@30", scale = d.scale,
                     position = (FAR_X - (i - 1) * STEP) .. "x" .. FAR_Y })
        hl.workspace_rule({ workspace = "name:" .. d.name, monitor = d.name, default = true })
    end
end
NightdriveTestDisplays = M.apply

-- A window started by testwin (NIGHTDRIVE_TESTWIN=<output> in its environment, read by agent-windows.lua): to the
-- screen's workspace, filling it, without following it there
function M.take(w, output)
    if not hl.get_monitor(output) then return false end
    local win = "address:" .. w.address
    hl.dispatch(hl.dsp.window.move({ workspace = "name:" .. output, follow = false, window = win }))
    hl.dispatch(hl.dsp.window.fullscreen({ mode = "fullscreen", action = "set", window = win }))
    return true
end

return M
