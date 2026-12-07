-- Garage's key (plugins/README.md › Keys): its window, started if it isn't running, or brought forward
local p = ...
hl.bind("MOD3 + G", hl.dsp.exec_cmd(p.dir .. "/bin/garage"))

-- The mouse buttons held down in a VM, for hyprland.lua, which doesn't take the pointer out of the window in a drag.
-- On only while a VM has the grab; the press goes on to the VM
GARAGE_HELD = 0
local buttons = {}
for _, b in ipairs({ "mouse:272", "mouse:273", "mouse:274" }) do
    for _, release in ipairs({ false, true }) do
        table.insert(buttons, hl.bind(b, function () GARAGE_HELD = math.max(0, GARAGE_HELD + (release and -1 or 1)) end,
            { release = release, non_consuming = true, transparent = true, ignore_mods = true, dont_inhibit = true }))
    end
end
function GARAGE_WATCH_BUTTONS(on)
    GARAGE_HELD = 0
    for _, b in ipairs(buttons) do b:set_enabled(on) end
end
GARAGE_WATCH_BUTTONS(false)
