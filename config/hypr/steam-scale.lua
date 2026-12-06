-- Steam at the screen's scale (#4450). With xwayland.force_zero_scaling (appearance.lua) X11 apps draw at the screen's
-- own pixels and come out small on a scaled screen unless they scale themselves. Steam does, from
-- STEAM_FORCE_DESKTOPUI_SCALING, which it reads as it starts: set here to the main display's scale, so whatever starts
-- it (the launcher, Games, a steam:// link, a terminal) passes it on.
--
-- Set once the screens are there and again at each reload, as at the first load Hyprland reads the config before any
-- output is plugged in (vm-display.lua): hyprland.start runs before autostart.lua's, whose programs (Quickshell, and so
-- the launcher and Games) take the environment as it is then. A program already running keeps what it had: a new scale
-- reaches Steam started from the launcher at the next login.
--
-- local.lua may set STEAM_SCALE: a number for Steam's scale whatever the screen's, or false to leave the variable alone.

local Arrangement = require("arrangement")

local VAR = "STEAM_FORCE_DESKTOPUI_SCALING"

local function isVirtual(m) return m.name:match("^HEADLESS%-") ~= nil end

-- The main display as display.lua has it: the Displays window's main one or the first external display, else the
-- laptop's own screen. A virtual screen (a phone or a tablet over VNC) never is.
local function mainScale(builtin)
    local own
    for _, m in ipairs(Arrangement.ordered(hl.get_monitors())) do
        if not m.disabled and not isVirtual(m) then
            if m.name ~= builtin then return m.scale end
            own = own or m.scale
        end
    end
    return own
end

-- "2", "1.5", "1.33": Steam reads it as a number, and 1.3333334 from a float is noise
local function format(scale)
    return string.format("%g", math.floor(scale * 100 + 0.5) / 100)
end

return function(builtin)
    local function apply()
        if STEAM_SCALE == false then return end
        local scale = tonumber(STEAM_SCALE) or mainScale(builtin)
        if scale and scale > 0 then hl.env(VAR, format(scale)) end
    end
    hl.on("hyprland.start", apply)
    hl.on("config.reloaded", apply)
end
