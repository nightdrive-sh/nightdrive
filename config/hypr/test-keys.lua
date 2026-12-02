-- Keys to a window on a session's test screen (nightdrive testwin keys, #4160).
--
-- send_shortcut gives a window the keyboard for its keys alone, but a Qt app takes keys only into a window that is
-- active, and Wayland makes it active by xdg-shell's "activated" state, which Hyprland gives only to the focused window.
-- So a test window, which never has the focus (agent-windows.lua gives it back as it opens), lost every key: no item
-- in it has the active focus. (Story seemed to take them in #4158; tried again, it took none either.)
--
-- So the test window has the focus for the keys' moment: given (without moving the pointer, quiet-focus.lua), the keys
-- sent once Qt has made the window active (a round trip; all in one go, Qt reads the two states as one and stays
-- inactive), and the focus given back. Only while the user isn't typing (last-key.lua) and no layer has the keyboard
-- (the launcher, a menu): their key in that moment would go to the test window, so one is noted, and testwin says so.
--
-- NightdriveTestKeys(address, keys, file) answers at once: "started", or why not now ("typing", "layer", "busy",
-- "not a test window"), and testwin asks again. The outcome goes to file: "ok", or "typed" when a key of the user's
-- came in the moment.

local ACTIVATE_MS = 40   -- for Qt to make the window active (a few ms when idle; a busy app's frame on top)
local SETTLE_MS = 20     -- for the keys to be read before the window is made inactive again

local quiet_focus = require("quiet-focus")
local held = require("keyboard-layer").held
local TestDisplay = require("test-display")

local busy = false
local typed = false

hl.on("input.keyboard.key", function () if busy then typed = true end end)

local function write(path, text)
    local f = io.open(path, "w")
    if f then
        f:write(text .. "\n")
        f:close()
    end
end

-- keys: { { mods = "CTRL SHIFT", key = "s" }, … }
function NightdriveTestKeys(address, keys, file)
    if busy then return "busy" end
    local w = hl.get_window("address:" .. address)
    if not (w and w.workspace and TestDisplay.is(w.workspace.name)) then return "not a test window" end
    if held() then return "layer" end
    if NightdriveTyping and NightdriveTyping() then return "typing" end
    local prev = hl.get_active_window()
    local mon = hl.get_active_monitor()
    local back = prev and prev.address ~= address and { window = "address:" .. prev.address }
        or (mon and not TestDisplay.is(mon.name) and { monitor = mon.name }) or nil
    busy, typed = true, false
    quiet_focus({ window = "address:" .. address })
    hl.timer(function ()
        for _, k in ipairs(keys) do
            hl.dispatch(hl.dsp.send_shortcut({ mods = k.mods or "", key = k.key, window = "address:" .. address }))
        end
        hl.timer(function ()
            if back then pcall(quiet_focus, back) end
            busy = false
            write(file, typed and "typed" or "ok")
        end, { timeout = SETTLE_MS, type = "oneshot" })
    end, { timeout = ACTIVATE_MS, type = "oneshot" })
    return "started"
end
