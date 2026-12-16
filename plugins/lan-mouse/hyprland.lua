-- Lan Mouse (plugins/README.md › Hyprland settings): at login, `lanmouse autostart` starts sharing when the menu's
-- Start says "At login"; manually and at a place (rules) it does nothing.
local p = ...
p.start("sh -c '[ -x \"$HOME/.local/bin/lanmouse\" ] && exec \"$HOME/.local/bin/lanmouse\" autostart'")
