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
-- A window of Nightdrive's own apps needs none of that (#4266): kit/AppTestKeys.qml keeps its focus chain active while
-- no window of its program is, so send_shortcut alone reaches it, and the window the user is in never goes inactive
-- (each focus given and taken back turned Tasks' border grey and its field's cursor off for a frame, as often as runs
-- typed into their test windows). testwin asks for that with quiet (its NAME.quiet file): the keys go at once, in this
-- call, without waiting for the user to stop typing, as a key of theirs can't come between. Not while a layer has the
-- keyboard: an exclusive one keeps it from every window, so the keys would go to the layer.
--
-- NightdriveTestKeys(address, keys, file, quiet) answers at once: "started", or why not now ("typing", "layer", "busy"),
-- and testwin asks again, or why never ("not a test window", "no key KEY"). The outcome goes to file: "ok", "typed" when a
-- key of the user's came in the moment, or "gone" when the window closed before its keys.
--
-- No dispatch may fail in the timer (#4260): Hyprland shows a Lua error from anywhere but a hyprctl eval or repl as
-- "Runtime error in lua" on the user's screen (ConfigManager::addError), pcall and a checked result or not. A key
-- Hyprland can't find (question, slash: only shifted on a Finnish layout) did, a few times an evening while task runs
-- tested key sheets. So each key is asked about first, in this call (testwin's repl, where a failure is only an answer):
-- send_shortcut finds the key before the window, so to no window it says "key not found" or "window not found" and
-- sends nothing. And in the timer, the window is looked for before each key.

local ACTIVATE_MS = 40   -- for Qt to make the window active (a few ms when idle; a busy app's frame on top)
local SETTLE_MS = 20     -- for the keys to be read before the window is made inactive again

local quiet_focus = require("quiet-focus")
local held = require("keyboard-layer").held
local TestDisplay = require("test-display")

local NO_WINDOW = "address:0x0"   -- a window there never is, for asking about a key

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

local function shortcut(k, window)
    return hl.dsp.send_shortcut({ mods = k.mods or "", key = k.key, window = window })
end

-- nil when Hyprland can send k, else its key: only "window not found" means it found the key
local function unknown(k)
    local r = hl.dispatch(shortcut(k, NO_WINDOW))
    if type(r) == "table" and r.ok == false and r.code == "not_found" then return nil end
    return k.key
end

-- keys: { { mods = "CTRL SHIFT", key = "s" }, … }
function NightdriveTestKeys(address, keys, file, quiet)
    if busy then return "busy" end
    local w = hl.get_window("address:" .. address)
    if not (w and w.workspace and TestDisplay.is(w.workspace.name)) then return "not a test window" end
    for _, k in ipairs(keys) do
        local bad = unknown(k)
        if bad then return "no key " .. bad end
    end
    if held() then return "layer" end
    if quiet then
        for _, k in ipairs(keys) do hl.dispatch(shortcut(k, "address:" .. address)) end
        write(file, "ok")
        return "started"
    end
    if NightdriveTyping and NightdriveTyping() then return "typing" end
    local prev = hl.get_active_window()
    local mon = hl.get_active_monitor()
    local back = prev and prev.address ~= address and { window = "address:" .. prev.address }
        or (mon and not TestDisplay.is(mon.name) and { monitor = mon.name }) or nil
    busy, typed = true, false
    quiet_focus({ window = "address:" .. address })
    hl.timer(function ()
        local gone = false
        for _, k in ipairs(keys) do
            -- closed in the moment before (or by an earlier key): its dispatch would be an error on screen
            if not hl.get_window("address:" .. address) then gone = true break end
            hl.dispatch(shortcut(k, "address:" .. address))
        end
        hl.timer(function ()
            if back then pcall(quiet_focus, back) end
            busy = false
            write(file, gone and "gone" or typed and "typed" or "ok")
        end, { timeout = SETTLE_MS, type = "oneshot" })
    end, { timeout = ACTIVATE_MS, type = "oneshot" })
    return "started"
end
