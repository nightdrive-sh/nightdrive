-- Hyprland session for the login screen (greetd runs this as user "greetd"). Not used in the normal session.
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 2.0 })
-- In a Garage VM the login screen follows its window's size too, as the session does (hypr/vm-display.lua): without
-- it a window resized while the VM boots stretches the login screen's first size. Installed beside this file
dofile("/etc/greetd/vm-display.lua")({}, {})
-- On Aurora the pointer isn't seen on an external display without this (hypr/aurora-cursor.lua)
dofile("/etc/greetd/aurora-cursor.lua")

-- The lid closed with an external display (logind: docked): the laptop's own screen is off, as in the session
-- (hypr/display.lua), so the login screen and the keyboard are on the external one, not under the lid (#5393). Its
-- connectors from the kernel (eDP, LVDS, DSI), as this file is read before Hyprland has its screens. Read again at
-- each change of the lid (the watcher at the start) and of the screens (below): logind never signals Docked changing.
-- Not only at the first parse: Hyprland sets WAYLAND_DISPLAY for itself after it, so a guard on it skipped every reload.
-- Nested (a preview) the outputs have other names, and the rule matches none.
local function login1(prop)
    local p = io.popen("busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager "
                       .. prop .. " 2>/dev/null")
    if not p then return false end
    local out = p:read("*a") or ""
    p:close()
    return out:match("true") ~= nil
end
if login1("LidClosed") and login1("Docked") then
    local p = io.popen("ls /sys/class/drm 2>/dev/null")
    for entry in (p and p:lines() or function () end) do
        local name, kind = entry:match("^card%d+%-((%a+)%-.+)$")
        if name and (kind == "eDP" or kind == "LVDS" or kind == "DSI") then
            hl.monitor({ output = name, disabled = true })
        end
    end
    if p then p:close() end
end

hl.config({
    input = { kb_layout = "fi", kb_variant = "mac" },
    misc = {
        disable_hyprland_logo = true,
        disable_splash_rendering = true,
        force_default_wallpaper = 0,
        background_color = 0xff1a1b26,
    },
    animations = { enabled = false },
})

-- A screen plugged or unplugged (Docked changes with it): the rule above again. The laptop's screen turned off or on by
-- it comes here too, once: the reload after it finds the same state and changes nothing.
hl.on("monitor.added", function () hl.exec_cmd("hyprctl reload") end)
hl.on("monitor.removed", function () hl.exec_cmd("hyprctl reload") end)

hl.on("hyprland.start", function ()
    -- Its watcher, which quits at once outside a VM. Run with bash: /etc/greetd's files aren't executed (greeter.sh)
    hl.exec_cmd("bash /etc/greetd/vm-display watch")
    -- The lid (above): the screens again at each change of logind's LidClosed
    hl.exec_cmd("gdbus monitor --system --dest org.freedesktop.login1 --object-path /org/freedesktop/login1 "
        .. "| grep --line-buffered \"'LidClosed'\" | while read -r _; do hyprctl reload >/dev/null; done")
    -- The marker tells greeter.sh that Hyprland started (no text login in its place once it exits)
    -- Quickshell login screen; once login is done (or the screen closes), this Hyprland exits
    hl.exec_cmd("touch \"$XDG_RUNTIME_DIR/nightdrive-greeter-up\"; qs -p /etc/greetd/greeter; hyprctl dispatch 'hl.dsp.exit()'")
end)
