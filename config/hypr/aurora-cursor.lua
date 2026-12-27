-- The pointer on an external display on Aurora (#6152): drawn by Hyprland instead of the display driver.
--
-- On an M5 Max with Aurora's kernel (7.4.0-aurora24, Hyprland 0.57.2) the pointer worked on an external display but
-- wasn't seen there: the hardware cursor, a layer of its own that the display controller draws, says it is in use, and
-- nothing in the logs says otherwise. The laptop's own screen shows it. With no_hardware_cursors Hyprland draws the
-- pointer into the picture, and it is seen.
--
-- The setting is for all screens at once, and a hardware cursor saves power (moving it draws no new frame), so it is
-- set only while an external display is connected. Hyprland clears the hardware's layer when it goes over to its own, so
-- there are never two pointers. It goes over once the screens are arranged anew (display.lua's reload does that as one
-- comes), the pointer changes shape or it comes from another screen, not at a mere move: at the login screen, whose
-- rules stay the same, a pointer already on a display just plugged in may be unseen until then.
--
-- Run at each load: a screen that comes or goes reloads the config (display.lua, the login screen's
-- hyprland-greeter.lua, which has a copy of this in /etc/greetd), and a value set with hyprctl eval would be gone at
-- the next one. Your own in local.lua is read after this and wins: hl.config({ cursor = { no_hardware_cursors = 0 } }).
-- Elsewhere (Asahi, a PC) nothing is set. This can go once Aurora's driver shows the pointer there.

-- Aurora by its kernel, whose driver this is about, or its os-release (as scripts/platform remix, whose question to rpm
-- would take time from every reload)
local function aurora()
    local f = io.open("/proc/sys/kernel/osrelease")
    local release = f and f:read("*a") or ""
    if f then f:close() end
    if release:find("aurora", 1, true) then return true end
    f = io.open("/etc/os-release")
    local text = f and f:read("*a") or ""
    if f then f:close() end
    return ("\n" .. text .. "\n"):find('\nVARIANT_ID="?aurora"?\n') ~= nil
end

-- Not the laptop's own panel, a virtual screen (which has no hardware cursor) or a writeback connector (no screen)
local INTERNAL = { eDP = true, LVDS = true, DSI = true, HEADLESS = true, Writeback = true }
local function external(name) return not INTERNAL[name:match("^%a+")] end

-- Hyprland's own list, and the kernel's connectors: the first load comes before Hyprland has its screens, and a screen
-- that mirrors another isn't in its list
local function externalConnected()
    for _, m in ipairs(hl.get_monitors() or {}) do
        if external(m.name) then return true end
    end
    local found = false
    local p = io.popen("grep -lx connected /sys/class/drm/card*-*/status 2>/dev/null")
    if not p then return false end
    for path in p:lines() do
        local name = path:match("/card%d+%-(.+)/status$")
        if name and external(name) then found = true end
    end
    p:close()
    return found
end

if aurora() and externalConnected() then hl.config({ cursor = { no_hardware_cursors = 1 } }) end
