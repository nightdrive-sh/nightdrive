-- ⌥ held while Files drags files: it copies instead of moving, and the label by the pointer says so at once (#5028).
-- Qt keeps the keys to itself while a drag runs, and gives QML the modifiers of neither a drag nor a drop; with a Mac
-- layout ⌥ is level 3 anyway, which Qt reads as no modifier. Hyprland sees both, so it tells: Files (FileDrag.qml) turns
-- this on as a drag begins and off as it ends, and gets an event "files-drag-option 1|0" on Hyprland's socket.

local KEYS = { "Alt_L", "Alt_R", "ISO_Level3_Shift" }
local AFTER_KEY_MS = 10   -- the key event comes before is_key_down knows of it

local on, told = false, nil

local function look()
    if not on then return end
    local held = false
    for _, key in ipairs(KEYS) do held = held or hl.is_key_down(key) == true end
    if held == told then return end
    told = held
    hl.dispatch(hl.dsp.event("files-drag-option " .. (held and 1 or 0)))
end

hl.on("input.keyboard.key", function ()
    if on then hl.timer(look, { timeout = AFTER_KEY_MS, type = "oneshot" }) end
end)

-- Called by Files. The first look tells of an ⌥ held since before the drag
function NightdriveFilesDrag(dragging)
    on, told = dragging, nil
    look()
end
