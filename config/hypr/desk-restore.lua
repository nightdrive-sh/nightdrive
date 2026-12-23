-- The user's desk as it was before a test window (`nightdrive testwin`) touched it: which windows were full screen, and
-- which screen and window had the focus (#5747).
--
-- A program that asks for full screen, as it opens or later, gets it on the screen it names or the user's focused one
-- before Hyprland's Lua can move or close it (agent-windows.lua). That takes the user's own full-screen window (a
-- video, a game) out of full screen and focuses that screen. So note() before, and put_back() once it has gone.

local TestDisplay = require("test-display")
local held = require("keyboard-layer").held
local quiet_focus = require("quiet-focus")   -- a focus without moving the pointer

local M = {}

function M.note()
    local mon, win = hl.get_active_monitor(), hl.get_active_window()
    local full = {}
    for _, w in ipairs(hl.get_windows() or {}) do
        if (w.fullscreen or 0) ~= 0 and w.workspace and not TestDisplay.is(w.workspace.name) then
            full[#full + 1] = { address = w.address, internal = w.fullscreen, client = w.fullscreen_client or 0 }
        end
    end
    return { monitor = mon and mon.name, window = win and win.address, full = full }
end

-- Only what changed: a focus dispatch to the window that has it already blinks it (#4185), and any takes the keyboard
-- from a layer that holds it (the launcher)
function M.put_back(was)
    for _, f in ipairs(was.full) do
        local w = hl.get_window("address:" .. f.address)
        if w and (w.fullscreen or 0) ~= f.internal then
            pcall(hl.dispatch, hl.dsp.window.fullscreen_state({ internal = f.internal, client = f.client,
                                                                action = "set", window = "address:" .. f.address }))
        end
    end
    if held() then return end
    local mon = hl.get_active_monitor()
    if was.monitor and not (mon and mon.name == was.monitor) and not TestDisplay.is(was.monitor) then
        pcall(quiet_focus, { monitor = was.monitor })
    end
    local win = hl.get_active_window()
    if was.window and not (win and win.address == was.window) and hl.get_window("address:" .. was.window) then
        pcall(quiet_focus, { window = "address:" .. was.window })
    end
end

return M
