-- Window and layer rules: which windows float, at what size, and the like. Required from hyprland.lua's
-- WINDOW RULES section; its own file so hyprland.lua stays small.

local HOME_DIR = os.getenv("HOME")

hl.window_rule({
    name  = "suppress-maximize-events",
    match = { class = ".*" },
    suppress_event = "maximize",
})
hl.window_rule({
    name  = "float-small-tools",
    match = { class = "^(pavucontrol|org.pulseaudio.pavucontrol|blueman-manager|nm-connection-editor)$" },
    float = true,
})
-- Solaar (Logitech devices): GTK 3 asks for at least 1076×537 (xdg_toplevel min_size) and draws at that size even in
-- a smaller tile, which Hyprland's tiling ignores (misc.size_limits_tiled only shrinks the picture): clicks missed and
-- old frames stayed on screen (#1890). Floating, it opens at a size it fits; ⌘⇧T tiles it.
hl.window_rule({
    name  = "float-solaar",
    match = { class = "^solaar$" },
    float = true,
    size  = "1100 640",
    center = true,
})
-- Thunderbird's calendar reminder: a small dialog, not a window to split the workspace with. It opens titled "Calendar
-- Reminders" and renames itself "1 Reminder", "2 Reminders"…
hl.window_rule({
    name  = "float-thunderbird-reminders",
    match = { class = "^(net\\.thunderbird\\.Thunderbird|thunderbird)$", title = "^(Calendar Reminders|\\d+ Reminders?)$" },
    float = true,
    size  = "600 400",
    center = true,
})
-- File picker (Settings › Background › Add new…, Ferry's +) and the apps' Open/Save dialogs: zenity 4 asks the portal,
-- whose dialog is xdg-desktop-portal-gtk's window
hl.window_rule({
    name  = "float-zenity",
    match = { class = "^(zenity|org.gnome.Zenity|xdg-desktop-portal-gtk)$" },
    float = true,
    size  = "1000 650",
    center = true,
})
-- Image preview (Files' Space preview Sushi, image viewer Loupe): on top of the windows instead of splitting them, like
-- Quick Look and Preview; ⌘⇧T moves it into the tiling layout
-- Theme Editor (quickshell/ThemeEditor.qml): floats at the right edge next to the windows it styles; ⌘⇧T tiles it
hl.window_rule({
    name  = "float-theme-editor",
    match = { class = "^org\\.quickshell$", title = "^Theme Editor$" },
    float = true,
    size  = "460 monitor_h-57",             -- the screen's height under the bar; it scrolls
    move  = "monitor_w-470 47",
})
-- Displays (config/displays): a settings card over the windows, as macOS's; ⌘⇧T tiles it
hl.window_rule({
    name  = "float-displays",
    match = { class = "^org\\.quickshell$", title = "^Displays$" },
    float = true,
    size  = "980 620",
    center = true,
})
-- Welcome to Nightdrive (config/welcome): its window rules, and what it opens comes over it
require("welcome")
hl.window_rule({
    name  = "float-preview",
    match = { class = "^org\\.gnome\\.Loupe$" },
    float = true,
    size  = "monitor_w*0.85 monitor_h*0.85",
    center = true,
})
-- Sushi sizes itself too small at scale 2 (a GTK3 bug, docs/known-issues.md), so it gets the size too; it briefly
-- flashes a zoomed frame as it opens, until Sushi 51 (GTK4)
hl.window_rule({
    name  = "float-quicklook",
    match = { class = "^org\\.gnome\\.NautilusPreviewer$" },
    float = true,
    size  = "monitor_w*0.85 monitor_h*0.85",
    center = true,
})
hl.window_rule({
    name  = "float-tui",
    match = { class = "^(sh\\.nightdrive\\.)?floating-tui$" },   -- Ghostty's prefix: scripts/terminal
    float = true,
    size  = "700 500",
})
-- Network Connections (Wi-Fi menu › Network settings…): a settings dialog, floating like the TUI it replaced
hl.window_rule({
    name  = "float-network",
    match = { class = "^nm-connection-editor$" },
    float = true,
    size  = "760 520",
})
-- A Claude session opened in the background (nightdrive ask --background, scripts/terminal-or-claude): tiled on the
-- workspace as usual, but the keyboard stays where you are typing; a notification says it opened. Barred from
-- group.auto_group, which would make it the shown tab of the group you are in (a PM's, pm-space.lua adds it there last)
hl.window_rule({
    name  = "claude-background",
    match = { class = "^(sh\\.nightdrive\\.)?claude-background$" },
    no_initial_focus = true,
    group = "barred",
})
hl.window_rule({
    name  = "float-help",
    match = { class = "^(sh\\.nightdrive\\.)?floating-help$" },
    float = true,
    size  = "900 750",
})
-- Polkit password prompt (hyprpolkitagent): centred over everything, on whatever workspace is shown, with the keyboard,
-- since a prompt left unseen times out. Over the launcher and the bar's menus too: those are overlay layers no window gets
-- above, so they hide while it is open (quickshell/PolkitWatch.qml). Its size is its own (hyprpolkitagent/hyprpolkitagent.conf):
-- the agent sets it as its minimum, which a floating window opens at (#2522).
hl.window_rule({
    name  = "polkit-prompt",
    match = { class = "^hyprpolkitagent$" },
    float = true,
    center = true,
    pin = true,
    stay_focused = true,
})
-- 1Password: floating window centred on screen, hidden from screen sharing. Here rather than in plugins/1password: the app
-- may run while the plugin is off (it starts at login), and it must stay out of a shared screen then too.
hl.window_rule({
    name  = "1password",
    match = { class = "^(1[pP]assword|com\\.onepassword\\.OnePassword)$" },
    float = true,
    size  = "1000 700",
    center = true,
    no_screen_share = true,
})
-- Background apps (hypr/background-apps and its .local file: Deck, WhatsApp, Slack, Teams, Telegram, 1Password) never
-- raise themselves. An activation request (a web app's new message, Telegram opened again) would otherwise focus the
-- window, as misc.focus_on_activate does, and show special:bg over the windows, or pull the app onto the workspace (#5266).
-- Their shortcut, the launcher and a click on their notification (quickshell/Notifs.qml, scripts/focus-app) bring them
-- up instead; those don't go through activation. Read once per config load: a line added takes `hyprctl reload`, and
-- applies to windows opened after it.
do
    local dir = HOME_DIR .. "/.config/hypr/"
    local n = 0
    for _, file in ipairs({ "background-apps", "background-apps.local" }) do
        local f = io.open(dir .. file)
        if f then
            for line in f:lines() do
                local class = line:match("^%s*[^#=][^=]-%s*=%s*(.-)%s*$")
                if class and class ~= "" then
                    n = n + 1
                    hl.window_rule({
                        name  = "background-app-" .. n,
                        -- The file's regexes are searches (bash =~, jq test), Hyprland's must match the whole class
                        match = { class = ".*(?:" .. class .. ").*" },
                        suppress_event = "activate activatefocus",
                    })
                end
            end
            f:close()
        end
    end
end

-- Notifications (quickshell/NotificationPopups.qml): what's behind the translucent cards is blurred. ignore_alpha: only
-- where a card is (not the gaps between them or the rounded corners' outside)
-- The bar's menus too (shell.qml): the notification menu is cards like the popups; the other menus are opaque
hl.layer_rule({
    name  = "notifications-blur",
    match = { namespace = "^nightdrive-(notifications|menu)$" },
    blur  = true,
    ignore_alpha = 0.1,
})
-- Ask Claude's glass card (quickshell/AskClaudeToast.qml, #3428): blurred behind the card, not behind its faint shadow
hl.layer_rule({
    name  = "toast-blur",
    match = { namespace = "^nightdrive-toast$" },
    blur  = true,
    ignore_alpha = 0.5,
})

-- Thunderbird: slightly translucent (values: active, inactive)
hl.window_rule({
    name  = "thunderbird-opacity",
    match = { class = "^(net\\.thunderbird\\.Thunderbird|thunderbird)$" },
    opacity = "0.97 0.94",
})
