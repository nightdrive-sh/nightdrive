-- A layer of a program `nightdrive testwin` started never keeps the user's keyboard (#4261).
--
-- testwin keeps a test program's windows off the desk (test-display.lua) and out of the keyboard (agent-windows.lua),
-- but a layer-shell surface is no window: Hyprland gives a layer that asks for the keyboard the keyboard as it maps,
-- on whichever screen it is (LayerSurface.cpp's onMap, 0.57), the test screen far off too. An exclusive one keeps it
-- until it goes, and refuses it to every window meanwhile (FocusState.cpp: "Refusing a keyboard focus to a window
-- because of an exclusive ls"). So when #4259's test Files opened its Quick Look (an exclusive overlay) on the test
-- screen, the user's keys went to a layer nobody could see, and Hyprland's keys seemed stuck until it closed.
--
-- Hyprland has no layer rule for the keyboard (only blur, order, animations …), and a Lua config can't take it from an
-- exclusive layer, so:
-- - An on-demand layer (a menu, a launcher) has it only from its map: the window that had it gets it back at once (any
--   focus dispatch takes it from such a layer: keyboard-layer.lua).
-- - An exclusive one closes with its program (SIGTERM, then SIGKILL if it stays), and testwin says why, from
--   <testwin dir>/<NAME>.layer ("<namespace> exclusive"), on its next shot or keys. A layer may turn exclusive while it
--   stays open (Hyprland then gives it the keyboard, with no event), so a short timer looks for those too.
-- - One on the user's screen (Hyprland puts a layer that names no screen on the focused one) closes with its program at
--   once, whatever it asks for: a test program shows nothing on the desk (#5747).
-- Nightdrive's own apps ask for no keyboard on a test screen (Files' QuickLook.qml, kit/AppImagePreview.qml), so this
-- only catches what didn't.
-- A test program is known by NIGHTDRIVE_TESTWIN in its environment or an ancestor's (test-process.lua), as
-- agent-windows.lua knows its windows.

local POLL_MS = 250       -- how soon a layer that turned exclusive is closed; a loop over a handful of layers
local KILL_AFTER_MS = 1000  -- after SIGTERM, before SIGKILL
local NONE, EXCLUSIVE = 0, 1  -- keyboard_interactivity: 0 none, 1 exclusive, 2 on demand

local TestDisplay = require("test-display")
local TestProcess = require("test-process")
local quiet_focus = require("quiet-focus")   -- gives the keyboard back without moving the pointer

-- Layers looked at, "<address> <keyboard_interactivity>": each is closed or given back once, and another program's
-- exclusive layer (a dialog) isn't read again on each poll. Cleared of closed ones as a layer closes, as an address
-- may come again for a new layer.
local seen = {}

local function still_mapped(address)
    for _, o in ipairs(hl.get_layers() or {}) do
        if o.address == address and o.mapped then return true end
    end
    return false
end

local function signal(sig, pid) os.execute("kill -" .. sig .. " " .. math.floor(pid) .. " 2>/dev/null") end

-- In one word, for the file
local function namespace(l) return l.namespace and l.namespace:match("%S+") or "?" end

-- An exclusive layer: why, for testwin, then its program goes
local function shut(l, name)
    TestDisplay.why(name, namespace(l), "exclusive")
    local pid, address = tonumber(l.pid), l.address
    signal("TERM", pid)
    hl.timer(function ()
        if still_mapped(address) then signal("KILL", pid) end
    end, { timeout = KILL_AFTER_MS, type = "oneshot" })
end

-- An on-demand layer took the keyboard as it mapped: back to the window that had it, or the screen under the pointer
local function give_back()
    local w = hl.get_active_window()
    if w then
        quiet_focus({ window = "address:" .. w.address })
    else
        local here = hl.get_monitor_at_cursor()
        if here then quiet_focus({ monitor = here.name }) end
    end
end

local function look(l, opened)
    if not (l and l.mapped) then return end
    if opened and l.monitor and not TestDisplay.is(l.monitor.name) then
        local name = TestProcess.name(l.pid)
        if name then
            TestDisplay.why(name, namespace(l), "desk")
            signal("KILL", l.pid)
            return
        end
    end
    local kind = l.keyboard_interactivity or NONE
    if kind == NONE or (kind ~= EXCLUSIVE and not opened) then return end
    local key = l.address .. " " .. kind
    if seen[key] then return end
    seen[key] = true
    local name = TestProcess.name(l.pid)
    if not name then return end
    if kind == EXCLUSIVE then shut(l, name) else give_back() end
end

local function forget()
    local open = {}
    for _, o in ipairs(hl.get_layers() or {}) do
        if o.mapped then open[o.address] = true end
    end
    for key in pairs(seen) do
        if not open[key:match("^%S+")] then seen[key] = nil end
    end
end

hl.on("layer.opened", function (l) look(l, true) end)
hl.on("layer.closed", forget)
-- A closing layer may still be mapped as its event comes: the poll forgets it after
hl.timer(function ()
    forget()
    for _, l in ipairs(hl.get_layers() or {}) do
        if (l.keyboard_interactivity or NONE) == EXCLUSIVE then look(l, false) end
    end
end, { timeout = POLL_MS, type = "repeat" })
