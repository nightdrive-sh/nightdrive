-- All Hyprland keybindings (⌘ = SUPER).
-- Edit this file; Hyprland reloads changes automatically.
-- App-specific keys live in each app's own config (e.g. ~/.config/kitty/kitty.conf).
require("compat")   -- NIGHTDRIVE_STABLE_ID (window order) for the keys here and the plugins' (keyd)

---------------------
---- PROGRAMS ----
---------------------
local scripts     = os.getenv("HOME") .. "/.config/hypr/scripts"
-- The terminal chosen in Default apps (kitty unless changed): scripts/terminal
local terminal    = scripts .. "/terminal --dir " .. os.getenv("HOME") .. "/Projects"
-- The default apps (launcher › Settings › Apps › Default apps, nightdrive defaults): a new choice is used at the next press
local browser     = scripts .. "/default-apps open browser"
local fileManager = scripts .. "/default-apps open files"
local email       = scripts .. "/default-apps open email --focus"   -- one mail window: brought up when it's open
-- A terminal's window (the keys below that would do something else there; plugins' too): the terminals' own classes, and
-- the ones scripts/terminal gives its windows (Ghostty's with a sh.nightdrive. prefix)
TERMINAL_CLASSES = { ["kitty"] = true, ["foot"] = true, ["footclient"] = true, ["Alacritty"] = true,
                     ["com.mitchellh.ghostty"] = true, ["org.wezfurlong.wezterm"] = true,
                     ["floating-tui"] = true, ["floating-help"] = true, ["deck"] = true, ["claude-background"] = true }
function NIGHTDRIVE_IS_TERMINAL(w)
    return w ~= nil and TERMINAL_CLASSES[(w.class:gsub("^sh%.nightdrive%.", ""))] == true
end

-- A layer surface with the keyboard (the launcher, a menu, Ask Claude's toast): it gets the keys, not the active window
-- behind it. keyboard-layer.lua reads the field Hyprland has (keyboard_interactivity) and counts the on-demand launcher
-- and menus too: this used to read l.interactivity, which is always nil, so ⌘Enter over the toast opened a bare
-- terminal instead of going on with its conversation (#3270)
NIGHTDRIVE_LAYER_HAS_KEYBOARD = require("keyboard-layer").held

-- Installed optional parts (plugins.txt, plugins/): a part's keys are bound only when it is there. `nightdrive plugins
-- installed` writes the list and reloads Hyprland when it changes (an installer from launcher › Install › Plugins).
local plugins = {}
do
    local f = io.open(os.getenv("HOME") .. "/.cache/nightdrive/plugins")
        or (io.popen and io.popen(os.getenv("HOME") .. "/.local/bin/nightdrive plugins installed 2>/dev/null"))
    if f then
        for id in f:lines() do plugins[id] = true end
        f:close()
    end
end


------------------------
---- KEYBINDINGS ----
------------------------
local mod = "SUPER"

-- Hyper + a letter or digit opens one app: your choice in App shortcuts, else your own config's, else the default here
-- or a plugin's (hyper-keys.lua)
local hyperKeys = require("hyper-keys")
local bind = hl.bind
-- ⌥ is Alt (Mod1) or, when it types characters like the right ⌥ on a Mac keyboard (or both, with a layout that makes the
-- left one level 3 too), Mod5. An ⌥ binding works with either, unless it is ⌥ (+ ⇧) + a character key: AltGr types those.
local function option_copy(keys)
    if not keys:match("%f[%w]ALT%f[^%w]") then return nil end
    local key = keys:match("([^%s+]+)%s*$")
    local others = keys:gsub("%f[%w]ALT%f[^%w]", ""):gsub("%f[%w]SHIFT%f[^%w]", ""):gsub("[%s+]", "")
    if others == key and (#key == 1 or key:match("^code:")) then return nil end
    return (keys:gsub("%f[%w]ALT%f[^%w]", "MOD5"))
end
hl.bind = function (keys, action, opts)
    local copy = option_copy(keys)
    if copy then bind(copy, action, opts) end
    return hyperKeys.bind(bind, keys, action, opts)
end

-- Programs
-- ⌘Enter: a terminal; over the launcher (it has the keyboard) Ask Claude with what was typed there, as ⌘⌥Enter, or on
-- Ask Claude's row and level, where Enter asks, Claude Code in a terminal (askClaude key decides), and a terminal still
-- when there's nothing to ask (an empty search, a menu has the keyboard): askClaude answers "" then.
-- test, not [ … ]: exec_cmd reads a leading [ … ] as window rules (exec [float] cmd), which swallowed the test and left
-- a shell with only "|| exec …": ⌘Enter did nothing over the launcher (#1895)
hl.bind(mod .. " + RETURN", function ()
    if NIGHTDRIVE_LAYER_HAS_KEYBOARD() then
        hl.dispatch(hl.dsp.exec_cmd('test "$(qs ipc call launcher askClaude key 2>/dev/null)" = ok || exec ' .. terminal))
    else
        hl.dispatch(hl.dsp.exec_cmd(terminal))
    end
end)
-- Hyper Enter: a terminal in the home folder, beside ⌘Enter's in ~/Projects (#5271). A line of your own for it (another
-- folder) replaces this one (hyper-keys.lua)
hl.bind("MOD3 + RETURN", hl.dsp.exec_cmd(scripts .. "/terminal --dir " .. os.getenv("HOME")))
hl.bind(mod .. " + ALT + RETURN", hl.dsp.exec_cmd(scripts .. "/ask-claude"))   -- Ask Claude: the launcher's text in the background, the answer a notification
hl.bind(mod .. " + CTRL + RETURN", hl.dsp.exec_cmd(scripts .. "/terminal-or-claude"))   -- Claude Code in a terminal; the launcher's text becomes the prompt
hl.bind(mod .. " + SPACE",       hl.dsp.exec_cmd("qs ipc call launcher toggle"))   -- Quickshell launcher
-- Hyper Space: Ask Claude's toast, open or closed (#5156; ⌘⌥Space till then, which is now Tasks' Add task). Opened
-- from a window it offers what is selected there (ask-claude --offer, send-capture): never over the launcher or the
-- toast itself, whose keyboard has no window behind it to gather from. Not an app key: hyper-keys.lua takes only Hyper
-- + one letter or digit
-- Straight to Quickshell as a global shortcut (quickshell/AskClaudeHotkey.qml, #5508): a script and its `qs ipc` calls
-- took 150–350 ms before the field showed; `ask-claude --toggle [--offer]` still does the same from a shell
hl.bind("MOD3 + SPACE", function ()
    if NIGHTDRIVE_LAYER_HAS_KEYBOARD() then
        hl.dispatch(hl.dsp.global("nightdrive:askclaude-plain"))
    else
        hl.dispatch(hl.dsp.global("nightdrive:askclaude"))
    end
    -- Without Quickshell nothing takes the shortcut: Claude Code in a terminal then, as before (review)
    hl.dispatch(hl.dsp.exec_cmd(scripts .. "/ask-claude --fallback"))
end)
hl.bind("XF86Search",               hl.dsp.exec_cmd("qs ipc call launcher toggle"))   -- F4 (magnifier): launcher, like ⌘Space
hl.bind("XF86LaunchA",              hl.dsp.exec_cmd("qs ipc call menu toggle notifications"))   -- F3 (Mission Control, KEY_SCALE): notification centre
hl.bind(mod .. " + XF86AudioMicMute", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle ; qs ipc call osd mic"), { locked = true })   -- ⌘F5: mic on/off + toast
hl.bind("XF86AudioMicMute", hl.dsp.exec_cmd(scripts .. "/dictate start"), { locked = true })               -- F5 (sends KEY_MICMUTE): hold -> speech to text (Voxtype, Parakeet)
-- The releases are transparent: a mouse click while the key is held "shadows" the binds of every held key (Hyprland's
-- shadowKeybinds), and the release would be skipped, so dictation kept recording until the key was pressed again.
hl.bind("XF86AudioMicMute", hl.dsp.exec_cmd(scripts .. "/dictate stop"),  { locked = true, release = true, transparent = true, ignore_mods = true })    -- release -> transcribe and type
-- ⌘⌥ + the dictation key, beside ⌘⌥Enter (Hyper Space is Ask Claude's card): the text goes to Ask Claude instead, sent
-- as you let go (Dashboard #1908, #3122; it was ⌘⇧ until #3718).
-- The releases above ignore modifiers, so the key's own release stops it whether ⌘⌥ is let go first or last.
hl.bind(mod .. " + ALT + XF86AudioMicMute", hl.dsp.exec_cmd(scripts .. "/dictate claude-start"), { locked = true })
hl.bind(mod .. " + ALT + Insert", hl.dsp.exec_cmd(scripts .. "/dictate claude-start"), { locked = true })
hl.bind(mod .. " + ALT + XF86Fn", hl.dsp.exec_cmd(scripts .. "/dictate claude-fn-down"), { locked = true })
hl.bind(mod .. " + ALT + F19",    hl.dsp.exec_cmd(scripts .. "/dictate claude-fn-down"), { locked = true })
-- Hyper + the same key does the same (#5609): easier to remember, as Hyper Space is Ask Claude. Hyper is Caps Lock as
-- XKB's Mod3 (input.lua), an ordinary modifier, so it holds with F5, Fn (keyd's F19) and Insert alike; keyd passes Caps
-- Lock through. The releases above ignore modifiers, so letting go with Hyper still down sends it.
hl.bind("MOD3 + XF86AudioMicMute", hl.dsp.exec_cmd(scripts .. "/dictate claude-start"), { locked = true })
hl.bind("MOD3 + Insert", hl.dsp.exec_cmd(scripts .. "/dictate claude-start"), { locked = true })
hl.bind("MOD3 + XF86Fn", hl.dsp.exec_cmd(scripts .. "/dictate claude-fn-down"), { locked = true })
hl.bind("MOD3 + F19",    hl.dsp.exec_cmd(scripts .. "/dictate claude-fn-down"), { locked = true })
-- A PC keyboard has neither F5's mic key nor a Fn the system sees: Insert, held, is its dictation key (a Mac keyboard has
-- no Insert). Plain Insert only, so Shift+Insert / Ctrl+Insert (paste, copy, and ⌘V / ⌘C above) still reach the app.
hl.bind("Insert", hl.dsp.exec_cmd(scripts .. "/dictate start"), { locked = true })
hl.bind("Insert", hl.dsp.exec_cmd(scripts .. "/dictate stop"),  { locked = true, release = true, transparent = true, ignore_mods = true })
hl.bind("XF86Fn", hl.dsp.exec_cmd(scripts .. "/dictate fn-down"), { locked = true })                       -- Fn held (over 0.3 s) -> dictation, like F5
hl.bind("XF86Fn", hl.dsp.exec_cmd(scripts .. "/dictate fn-up"),   { locked = true, release = true, transparent = true, ignore_mods = true })
hl.bind("F19",    hl.dsp.exec_cmd(scripts .. "/dictate fn-down"), { locked = true })                       -- Fn when keyd (Mac Keyboard Shortcuts) runs: keyd sends F19 for it
hl.bind("F19",    hl.dsp.exec_cmd(scripts .. "/dictate fn-up"),   { locked = true, release = true, transparent = true, ignore_mods = true })
-- Apps open with Hyper (Caps Lock, Mod3: input.lua's kb_options) + a letter: the browser, Files, Email, and the optional
-- parts' apps below and in the plugins' bindings.lua (Deck M, 1Password P). ⌘ stays for the desktop and the apps' own keys.
-- These are defaults: your own keys (hyper-keys.lua) replace them.
hl.bind("MOD3 + B",              hl.dsp.exec_cmd(browser))
hl.bind(mod .. " + SHIFT + RETURN", hl.dsp.exec_cmd(browser))   -- next to ⌘Enter (terminal) and ⌘⌥Enter (Ask Claude)
hl.bind("MOD3 + F",              hl.dsp.exec_cmd(fileManager))
hl.bind("MOD3 + E",              hl.dsp.exec_cmd(email))
for key, app in pairs(hyperKeys.chosen) do
    if app ~= "-" then bind("MOD3 + " .. key, hl.dsp.exec_cmd(scripts .. "/app-keys open " .. app)) end
end
-- Optional parts' apps (plugins.txt ids; SHORTCUTS.md tags the same lines with {id}), Hyper + the letter
-- A web app's window class starts with its browser's name: the default browser's (scripts/webapp-browser)
local WEBAPP = "(chrome|brave|msedge|vivaldi)"
local optional = {
    { "whatsapp",    "W", "'^" .. WEBAPP .. "-web\\.whatsapp\\.com' gtk-launch webapp-whatsapp" },   -- WhatsApp webapp
    { "slack",       "S", "'^" .. WEBAPP .. "-app\\.slack\\.com' gtk-launch webapp-slack" },         -- Slack webapp
    { "youtube",     "Y", "'^" .. WEBAPP .. "-www\\.youtube\\.com' gtk-launch webapp-youtube" },     -- YouTube webapp
}
for _, o in ipairs(optional) do
    if plugins[o[1]] then hl.bind("MOD3 + " .. o[2], hl.dsp.exec_cmd(scripts .. "/launch-or-focus " .. o[3])) end
end
-- Installed plugin folders (plugins/<id>/, ~/.local/share/nightdrive/plugins/<id>/): their own bindings.lua, which gets
-- { id, dir, mod, scripts } as its ... (`nightdrive plugins installed` lists them in plugins.d/active). One that fails is
-- left out with a line in Hyprland's log, so it can't take the rest of the keys with it.
do
    local f = io.open(os.getenv("HOME") .. "/.local/state/nightdrive/plugins.d/active")
    if f then
        for line in f:lines() do
            local id, dir = line:match("^([^\t]+)\t(.+)$")
            local path = dir and dir .. "/bindings.lua"
            local exists = path and io.open(path)
            if exists then
                exists:close()
                local chunk, err = loadfile(path)
                local ok = chunk and true
                if chunk then ok, err = pcall(chunk, { id = id, dir = dir, mod = mod, scripts = scripts }) end
                if not ok then print("nightdrive: plugin " .. id .. ": " .. tostring(err)) end
            end
        end
        f:close()
    end
end
hl.bind(mod .. " + SHIFT + E",   hl.dsp.exec_cmd("qs ipc call launcher openLevel emoji"))   -- emoji picker
hl.bind(mod .. " + SHIFT + V",   hl.dsp.exec_cmd("qs ipc call launcher openLevel clipboard"))   -- clipboard history
-- Claude writes the selected text out (scripts/claude-write, quickshell/ClaudeWrite.qml). Pressed again while its preview
-- has the keyboard: another version. In Nightdrive Mail the key stays the app's own (the script sends it there)
hl.bind(mod .. " + SHIFT + C", function ()
    if NIGHTDRIVE_LAYER_HAS_KEYBOARD() then
        hl.dispatch(hl.dsp.exec_cmd("qs ipc call write again"))
    else
        hl.dispatch(hl.dsp.exec_cmd(scripts .. "/claude-write"))
    end
end)
-- ⌘⌃C (Ask Claude about this window) went in #5156: Hyper Space offers the same above Ask Claude's field
hl.bind(mod .. " + ESCAPE",      hl.dsp.exec_cmd("qs ipc call menu toggle notifications"))
-- Through the signal bus (scripts/power, #3753): a rule may hold it; with none it is loginctl lock-session at once
hl.bind(mod .. " + CTRL + L",    hl.dsp.exec_cmd(scripts .. "/power lock --by key"))
-- ⌃⌥F3 brings back a lock that died (Hyprland's "lockscreen app died" screen, still locked): that screen says to switch to
-- a text console with Ctrl+Alt+F3, but a Mac keyboard's F3 is Mission Control without Fn, so this key starts the lock
-- again instead. --replace: the lock that broke may still be running (alive, but with no surface on a screen), and plain
-- scripts/lock does nothing while one is up; the new one takes over and closes it once it is secure (#2342). Unlocked,
-- it locks. Where F3 is F3, Hyprland switches to the console first.
hl.bind("CTRL + ALT + XF86LaunchA", hl.dsp.exec_cmd(scripts .. "/lock --replace"), { locked = true })
hl.bind(mod .. " + SHIFT + S",   hl.dsp.exec_cmd(scripts .. "/screenshot clip --by key"))   -- region screenshot to clipboard
hl.bind(mod .. " + ALT + S",     hl.dsp.exec_cmd(scripts .. "/screenshot winclip --by key"))   -- window screenshot to clipboard
hl.bind(mod .. " + ALT + SHIFT + S", hl.dsp.exec_cmd(scripts .. "/screenshot fullclip --by key"))   -- whole screen to clipboard
hl.bind(mod .. " + CTRL + S",    hl.dsp.exec_cmd(scripts .. "/screenshot text --by key"))   -- a region's text to clipboard (OCR)
hl.bind(mod .. " + ALT + R",     hl.dsp.exec_cmd(scripts .. "/screen-record toggle --by key"))   -- record a region, window or display; again: stop
hl.bind(mod .. " + SHIFT + SPACE", hl.dsp.exec_cmd("qs ipc call menu nav"))   -- top bar via keyboard: ←/→ menu, ↑/↓ row, Enter, Esc
hl.bind(mod .. " + SHIFT + K",     hl.dsp.exec_cmd(scripts .. "/terminal --class floating-help -- sh -c '" .. scripts .. "/shortcuts | less'"))   -- SHORTCUTS.md for the installed parts

-- Universal copy/paste/cut ⌘C/⌘V/⌘X in every app
hl.bind(mod .. " + C", hl.dsp.send_shortcut({ mods = "CTRL",  key = "Insert" }))
-- In a terminal, a picture on the clipboard goes in as Ctrl+V (scripts/paste): asked there, not here, so that reading the
-- clipboard doesn't hold up Hyprland
hl.bind(mod .. " + V", function ()
    if NIGHTDRIVE_IS_TERMINAL(hl.get_active_window()) then
        hl.dispatch(hl.dsp.exec_cmd(scripts .. "/paste"))
    else
        hl.dispatch(hl.dsp.send_shortcut({ mods = "SHIFT", key = "Insert" }))
    end
end)
hl.bind(mod .. " + X", hl.dsp.send_shortcut({ mods = "CTRL",  key = "X" }))

-- The apps' own keys, sent as Ctrl+…: undo / redo / select all / save / reload / reload without the cache / find / new tab /
-- downloads (⌘Z / ⌘⇧Z / ⌘A / ⌘S / ⌘R / ⌘⇧R / ⌘F / ⌘T / ⌘J). Not in terminals (any of them, and their floating windows): there
-- Ctrl+Z would suspend the running program, Ctrl+A jumps to the start of the line, Ctrl+S freezes the output (XOFF),
-- Ctrl+R searches the shell's history and Ctrl+J is Enter. The launcher over a terminal gets them all the same.
-- The other ⌘ letters the desktop leaves free (⌘N ⌘O ⌘P ⌘L ⌘B ⌘I ⌘U ⌘K ⌘G ⌘E ⌘Y) are Mac Keyboard Shortcuts', in keyd
-- (plugins/keyd/app.conf, #3295): Hyprland never sees them then, so a ⌘ + letter bound here must stay off that list.
for _, k in ipairs({ { "", "Z" }, { " SHIFT", "Z" }, { "", "A" }, { "", "S" }, { "", "R" }, { " SHIFT", "R" },
                     { "", "F" }, { "", "T" }, { "", "J" } }) do
    local shift, key = k[1], k[2]
    hl.bind(mod .. (shift ~= "" and " +" .. shift or "") .. " + " .. key, function ()
        local w = hl.get_active_window()
        if NIGHTDRIVE_IS_TERMINAL(w) and not NIGHTDRIVE_LAYER_HAS_KEYBOARD() then return end
        hl.dispatch(hl.dsp.send_shortcut({ mods = "CTRL" .. shift, key = key }))
    end)
end

-- ⌘⌫ = Delete (move to trash) in the file manager, like in macOS Finder. Elsewhere it messages the launcher:
-- in Settings › Background it removes the selected custom wallpaper (otherwise it does nothing).
-- With the Mac Keyboard Shortcuts plugin (plugins/keyd) keyd does ⌘⌫ and ⌥⌫ instead, as real key presses, per app
-- (its app.conf): Hyprland's synthetic Delete could get stuck repeating. The plugin's hyprland.lua starts its app mapper.
if not plugins.keyd then
    hl.bind(mod .. " + BACKSPACE", function ()
        local w = hl.get_active_window()
        -- Nightdrive's own apps (Quickshell windows) get ⌘⌫ as itself, as keyd's app.conf sends it to them: their lists
        -- move the picked or marked rows to the trash (Files at once, where its Delete asks, #4087), their text fields
        -- delete to the line's start (the kit's TextKeys, #4806). Not while the launcher or a menu over it has the keys
        if w and w.class == "org.quickshell" and not NIGHTDRIVE_LAYER_HAS_KEYBOARD() then
            hl.dispatch(hl.dsp.send_shortcut({ mods = "SUPER", key = "BackSpace" }))
        elseif w and (w.class == "org.gnome.Nautilus" or w.class == "nautilus") then
            hl.dispatch(hl.dsp.send_shortcut({ mods = "", key = "Delete" }))
        else
            hl.dispatch(hl.dsp.exec_cmd("qs ipc call launcher deleteSelected"))
        end
    end)
end

-- ⌥← / ⌥→ move by word, like in macOS, in apps where Alt+arrows does something else: GtkSourceView editors swap
-- words with them, Chromium and its web apps go back/forward. These get Ctrl+arrows (word move; ⇧ selects).
-- Other apps get the keys as they were.
-- With the Mac Keyboard Shortcuts plugin keyd does this instead (its app.conf), and the keys aren't bound here at all:
-- send_shortcut holds the arrow down with no modifiers, so a press held past the repeat delay became a plain arrow in
-- the app and dropped the start of a ⌥⇧ selection.
if not plugins.keyd then
    local WORD_ARROW_APPS = { ["org.gnome.gitlab.somas.Apostrophe"] = true, chromium = true, ["chromium-browser"] = true }
    local function word_arrow_app(class)
        if not class then return false end
        local brand = class:match("^(%a+)%-.*%-Default$")   -- a web app, in any browser they open in
        return WORD_ARROW_APPS[class] or brand == "chrome" or brand == "brave" or brand == "msedge" or brand == "vivaldi"
    end
    for _, key in ipairs({ "left", "right" }) do
        for _, shift in ipairs({ "", " SHIFT" }) do
            hl.bind("ALT" .. (shift ~= "" and " +" .. shift or "") .. " + " .. key, function ()
                local w = hl.get_active_window()
                local mods = (w and word_arrow_app(w.class)) and "CTRL" or "ALT"
                hl.dispatch(hl.dsp.send_shortcut({ mods = mods .. shift, key = key }))
            end, { repeating = true })
        end
    end
end

-- Back/forward ⌃⌘← / ⌃⌘→ (browsers, web apps, Nautilus: Alt+arrows). Not in terminals or GtkSourceView editors,
-- where Alt+arrows edits text
for _, key in ipairs({ "left", "right" }) do
    hl.bind(mod .. " + CTRL + " .. key, function ()
        local w = hl.get_active_window()
        if w and (NIGHTDRIVE_IS_TERMINAL(w) or w.class == "org.gnome.gitlab.somas.Apostrophe") then return end
        hl.dispatch(hl.dsp.send_shortcut({ mods = "ALT", key = key }))
    end)
end

-- Files (Nautilus): ⌥↓ opens the selection (Nautilus's own Alt+Down only goes back down the path it came up): Enter, or
-- ⌘O with the Mac Keyboard Shortcuts plugin, whose Nautilus extension makes Enter rename. ⌥↑ goes to the parent folder
-- (Alt+Up). With a Mac layout ⌥ is often the third level (Mod5) that types characters, not
-- Alt, so Nautilus never sees Alt: these send what it needs. Other apps get the keys as they were pressed. The raw
-- bind: each modifier is bound here, and passed on as itself. Nightdrive's own apps (Quickshell windows: Tasks' ⌥↑ ⌥↓
-- moves a task, Mail's goes through the list) read ⌥ as Alt, and Qt reads Mod5 as no modifier at all: they get Alt (#3507)
local FILES_OPTION_KEYS = { up = { mods = "ALT", key = "up" }, down = plugins.keyd and { mods = "SUPER", key = "o" } or { mods = "", key = "Return" } }
for key, files_key in pairs(FILES_OPTION_KEYS) do
    for _, m in ipairs({ "ALT", "MOD5" }) do
        bind(m .. " + " .. key, function ()
            local w = hl.get_active_window()
            local files = w and (w.class == "org.gnome.Nautilus" or w.class == "nautilus")
            local own = w and w.class == "org.quickshell"
            hl.dispatch(hl.dsp.send_shortcut(files and files_key or { mods = own and "ALT" or m, key = key }))
        end)
    end
end
-- The other ⌥ keys Nightdrive's own windows and layers read as Alt (⌥← ⌥→, ⌥⏎) get Alt there too (#3525)
require("option-keys")(plugins.keyd)

-- Next/previous tab ⌘⌥← / ⌘⌥→ in every app (Firefox, Chromium, Nautilus, Thunderbird: Ctrl+PageUp/PageDown)
hl.bind(mod .. " + ALT + left",  hl.dsp.send_shortcut({ mods = "CTRL", key = "Prior" }))
hl.bind(mod .. " + ALT + right", hl.dsp.send_shortcut({ mods = "CTRL", key = "Next" }))

-- Windows
-- ⌘W and ⌘Q go through scripts/close-guard: a fullscreen window (a game) asks for a second press within 2 s (#2555)
-- While a layer has the keyboard (Ask Claude's open toast, the launcher, a menu, a dialog) the keys are its, never the
-- window's under it, which Hyprland's close would hit (#5233): ⌘W closes Ask Claude's toast when it has the keys, else
-- the launcher and the menus (a dialog keeps its own way out); ⌘Q is the launcher's (its selected app) or nothing
hl.bind(mod .. " + W", function ()   -- closes; background apps (hypr/background-apps) are hidden in the background instead
    if NIGHTDRIVE_LAYER_HAS_KEYBOARD() then
        hl.dispatch(hl.dsp.exec_cmd('test "$(qs ipc call askClaude closeKeys 2>/dev/null)" = ok || { qs ipc call launcher close; qs ipc call menu close; }'))
    else
        hl.dispatch(hl.dsp.exec_cmd(scripts .. "/close-guard ⌘W " .. scripts .. "/close-or-hide"))
    end
end)
hl.bind(mod .. " + Q", function ()   -- quits the app for real, background apps too (Deck, WhatsApp…); ⌘W hides them
    if NIGHTDRIVE_LAYER_HAS_KEYBOARD() then
        hl.dispatch(hl.dsp.exec_cmd("qs ipc call launcher quitSelected"))
    else
        hl.dispatch(hl.dsp.exec_cmd(scripts .. "/close-guard ⌘Q " .. scripts .. "/quit-app"))
    end
end)
hl.bind(mod .. " + SHIFT + U",   hl.dsp.exec_cmd(scripts .. "/reopen"))   -- opens the window last closed with ⌘W again, where it was; again: the one before it
-- The window's own keys are ⌘⇧: fullscreen, floating, split direction and the arrows that move it. ⌘F / ⌘T / ⌘J are the
-- apps' (find, new tab, downloads: the list below the copy keys)
hl.bind(mod .. " + SHIFT + F",   hl.dsp.window.fullscreen(), { dont_inhibit = true })   -- also over a VM window (dont_inhibit: see Workspaces)
require("float-toggle")   -- ⌘⇧T: toggle floating, at a size the window fits

-- ⌘⇧J turns the split: a dwindle message. A project manager's space (pm-space.lua) has a layout of its own that rejects
-- it with an error on screen, and its PM can't be split the other way, so there the key does nothing (#3222)
-- (a global so it can be tried with hyprctl eval, as NIGHTDRIVE_SWAP)
function NIGHTDRIVE_TOGGLESPLIT()
    local w = hl.get_active_window()
    if w and w.workspace and w.workspace.tiled_layout == "lua:pmspace" then return end
    hl.dispatch(hl.dsp.layout("togglesplit"))
end
hl.bind(mod .. " + SHIFT + J", function() NIGHTDRIVE_TOGGLESPLIT() end)

-- Focus with arrows, move window with Shift+arrows. These, ⌘⇧T, ⌘⌥− / ⌘⌥+ and the ⌘ drags work over a VM window too
-- (dont_inhibit: see Workspaces, #1871); ⌘W and ⌘Q don't, as closing qemu's window pulls the VM's plug
-- A window group (a project manager's sessions, pm-space.lua) is one window to ⌘ arrows: they go straight to the next
-- window (#3164: going through the tabs first took several presses to leave a group); ⌃⌥⌘←/→ switch its tabs
-- (window-groups.lua)
hl.config({ binds = { movefocus_cycles_groupfirst = false,
    -- Hyprland's own step to the next display went there with no window too (#3730): at a screen's edge ⌘ + an arrow
    -- goes on only to a window on the screen beside (monitor-focus.lua, #4193); a window goes to another display with
    -- ⌘⇧§ or ⌘⇧ 1…0
    window_direction_monitor_fallback = false } })
require("monitor-focus")
for _, dir in ipairs({ "left", "right", "up", "down" }) do
    hl.bind(mod .. " + " .. dir,             function() NIGHTDRIVE_FOCUS(dir) end, { dont_inhibit = true })
    hl.bind(mod .. " + SHIFT + " .. dir,     function() NIGHTDRIVE_SWAP(dir) end, { dont_inhibit = true })   -- slides (appearance.lua)
end
require("window-groups")   -- ⌘⇧G: a group of tabs or none; ⌘⌥⇧ arrows: into the group that way, or out of its own
require("window-width")    -- ⌘⌥− / ⌘⌥+: the window narrower or wider (window-width.lua)

-- Hyper ← / →: the previous / next Claude Code session in the sessions bar's order (Claude.qml), on any workspace,
-- round from the end to the start. Hyper + a letter stays the apps'; the arrows aren't a letter, so they're free.
hl.bind("MOD3 + left",  hl.dsp.exec_cmd("qs ipc call claude prev"))
hl.bind("MOD3 + right", hl.dsp.exec_cmd("qs ipc call claude next"))
-- Hyper ↑ / ↓: the previous / next lead in the same order (a session that opened others, a project manager, say)
hl.bind("MOD3 + up",    hl.dsp.exec_cmd("qs ipc call claude prevLead"))
hl.bind("MOD3 + down",  hl.dsp.exec_cmd("qs ipc call claude nextLead"))
-- Hyper 1…9: the nth session in that order (its card in the bar says which). A digit chosen in App shortcuts or
-- bound in your own config wins (hyper-keys.lua).
for i = 1, 9 do
    hl.bind("MOD3 + " .. i, hl.dsp.exec_cmd("qs ipc call claude nth " .. i))
end

-- ⌥Tab / ⌥⇧Tab: the active app's next / previous window (same class), on any workspace (focus goes there), in the order
-- they opened. Not the ones hidden in special:bg (⌘W on a background app): those were put away on purpose.
local function cycle_app_windows(step)
    local w = hl.get_active_window()
    if not w then return end
    local list = {}
    for _, o in ipairs(hl.get_windows({ class = w.class })) do
        if o.class == w.class and o.mapped and not (o.workspace and o.workspace.name == "special:bg") then
            table.insert(list, o)
        end
    end
    if #list < 2 then return end
    table.sort(list, function (a, b) return NIGHTDRIVE_STABLE_ID(a) < NIGHTDRIVE_STABLE_ID(b) end)   -- compat.lua
    for i, o in ipairs(list) do
        if o.address == w.address then
            local target = list[(i - 1 + step) % #list + 1]
            hl.dispatch(hl.dsp.focus({ window = "address:" .. target.address }))
            -- Focus alone leaves a floating window under the others: raise it too
            hl.dispatch(hl.dsp.window.alter_zorder({ mode = "top", window = "address:" .. target.address }))
            return
        end
    end
end
hl.bind("ALT + TAB",         function () cycle_app_windows(1) end)
hl.bind("ALT + SHIFT + TAB", function () cycle_app_windows(-1) end)

-- ⌘⌥⇧1–⌘⌥⇧0: every window of the active workspace to workspace i (joining the ones there), and focus follows them.
-- To an empty workspace the whole workspace is renumbered, which keeps its layout as it was: moved one by one, dwindle
-- splits them anew. Not the laptop's own workspace with an external display, nor the second display's: the screen would lose it.
-- Otherwise one at a time with follow = false, so the source stays active until the last one has gone.
local function move_all_windows(i)
    local ws = hl.get_active_workspace()
    if not ws or ws.id == i then return end
    if not hl.get_workspace(i) and not NightdriveScreenWorkspace(ws.id) then
        hl.dispatch(hl.dsp.workspace.change_id({ workspace = ws.id, id = i }))
        hl.dispatch(hl.dsp.exec_cmd("qs ipc call bar workspaces"))   -- no event for the new id: the bar would keep the old one
        return
    end
    for _, w in ipairs(hl.get_workspace_windows(ws.id) or {}) do
        hl.dispatch(hl.dsp.window.move({ workspace = i, follow = false, window = "address:" .. w.address }))
    end
    hl.dispatch(hl.dsp.focus({ workspace = i }))
end

-- Workspaces ⌘1–⌘0, move window ⌘⇧1–⌘⇧0 (a tab alone, out of its group: window-groups.lua), move all windows
-- ⌘⌥⇧1–⌘⌥⇧0 (⇧ moves one, ⌥ on top of it all). With the drawer open ⌘1–⌘0 closes it first, otherwise it stays over the new workspace. dont_inhibit: they work over a window that takes the keyboard (a VM's qemu
-- window, a remote desktop) too, so it can be left with them; the desktop inside a VM doesn't get them.
for i = 1, 10 do
    local key = i % 10
    hl.bind(mod .. " + " .. key, function()
        local special = hl.get_active_special_workspace()
        if special and special.name == "special:drawer" then hl.dispatch(hl.dsp.workspace.toggle_special("drawer")) end
        hl.dispatch(hl.dsp.focus({ workspace = i }))
    end, { dont_inhibit = true })
    hl.bind(mod .. " + SHIFT + " .. key, function() NIGHTDRIVE_MOVE_TO_WORKSPACE(i) end, { dont_inhibit = true })
    hl.bind(mod .. " + SHIFT + ALT + " .. key, function() move_all_windows(i) end, { dont_inhibit = true })
end
-- ⌘§ / ⌘⇧§ / ⌘⌥⇧§: the second external display's own workspace (display.lua: SIDE_WORKSPACE), the key left of 1 as the
-- display is usually left of the main one. By the symbol, not the keycode: Apple's and Keychron's ISO boards swap the §
-- and < keys' codes. grave is the same key on a US layout. Without a second display they do nothing: 11 was an empty
-- workspace nobody had asked for (#5394)
for _, key in ipairs({ "section", "grave" }) do
    local i = SIDE_WORKSPACE
    local function side() return NightdriveScreenWorkspace(i) end
    hl.bind(mod .. " + " .. key, function()
        if not side() then return end
        local special = hl.get_active_special_workspace()
        if special and special.name == "special:drawer" then hl.dispatch(hl.dsp.workspace.toggle_special("drawer")) end
        hl.dispatch(hl.dsp.focus({ workspace = i }))
    end, { dont_inhibit = true })
    hl.bind(mod .. " + SHIFT + " .. key, function() if side() then NIGHTDRIVE_MOVE_TO_WORKSPACE(i) end end, { dont_inhibit = true })
    hl.bind(mod .. " + SHIFT + ALT + " .. key, function() if side() then move_all_windows(i) end end, { dont_inhibit = true })
end
-- ⌘Tab / ⌘⇧Tab: the next / previous workspace the user can see, not a test screen's (workspace-cycle.lua, #5647)
local WorkspaceCycle = require("workspace-cycle")
hl.bind(mod .. " + TAB",         function() WorkspaceCycle.go(1) end)
hl.bind(mod .. " + SHIFT + TAB", function() WorkspaceCycle.go(-1) end)

-- Drawer: a special workspace that slides up over the windows (look in appearance.lua)
-- ⌘⇧D puts the active window in the drawer (a tab alone, out of its group), or takes it back out; ⌘D shows/hides the
-- drawer (⌘S is Save, above). A window remembers where it came from (until Hyprland reloads its config): ⌘⇧D in the
-- drawer takes it back to that workspace, a floating one to its old place and size, a tiled one next to the window now
-- at its old place, a tab into its group
local drawerOrigin = {}   -- window address -> { ws, floating, x, y, w, h, group }
local function xy(t) return t.x or t[1], t.y or t[2] end   -- Hyprland gives positions and sizes as {x, y} or {1, 2}
-- ⌘⇧D throws the window down off the screen before it goes into the drawer: it floats at its own place, slides down
-- (only this move is animated, windows otherwise switch instantly) and is tiled again in the drawer
hl.curve("throw", { type = "bezier", points = { {0.5, 0}, {0.75, 0} } })   -- ease in: speeds up as it falls
-- was: { x, y, w, h } before it left its group (the group's place and size); from: the group it left (window-groups.lua)
local function drawer_throw(w, was, from)
    local win = "address:" .. w.address
    local x, y, sw, sh = was.x, was.y, was.w, was.h
    local tiled = not w.floating
    drawerOrigin[w.address] = { ws = w.workspace.id, floating = w.floating, x = x, y = y, w = sw, h = sh, group = from }
    if tiled then
        hl.dispatch(hl.dsp.window.float({ action = "enable", window = win }))
        hl.dispatch(hl.dsp.window.resize({ x = sw, y = sh, exact = true, window = win }))
        hl.dispatch(hl.dsp.window.move({ x = x, y = y, exact = true, window = win }))
    end
    local m = w.monitor
    hl.animation({ leaf = "windowsMove", enabled = true, speed = 3.5, bezier = "throw" })
    hl.dispatch(hl.dsp.window.move({ x = x, y = math.floor(m.y + m.height / m.scale) + 20, exact = true, window = win }))
    hl.timer(function()
        hl.animation({ leaf = "windowsMove", enabled = false })
        hl.dispatch(hl.dsp.window.move({ workspace = "special:drawer", follow = false, window = win }))
        if tiled then hl.dispatch(hl.dsp.window.float({ action = "disable", window = win }))
        else hl.dispatch(hl.dsp.window.center({ window = win })) end   -- a floating one: in the middle of the drawer
    end, { timeout = 360, type = "oneshot" })
end
-- Puts a window back where it was: o = { floating, x, y, w, h } from before (nil: anywhere), on workspace `target`.
-- With win = nil it only focuses the spot, so that the window opening next lands there. Returns the focus for
-- hl.dispatch: global for ⌘⇧U too (scripts/reopen, a window closed with ⌘W opened again), whose hyprctl dispatch
-- needs a dispatcher back.
function NIGHTDRIVE_PLACE(win, o, target)
    hl.dispatch(hl.dsp.focus({ workspace = target }))
    local spot = hl.dsp.focus({ workspace = target })
    if o and not o.floating then
        -- the tiled window at the old spot's centre gets split, so the window lands about where it was
        local cx, cy = o.x + o.w / 2, o.y + o.h / 2
        for _, t in ipairs(hl.get_workspace_windows(target) or {}) do
            local tx, ty = xy(t.at)
            local tw, th = xy(t.size)
            if not t.floating and "address:" .. t.address ~= win and cx >= tx and cx < tx + tw and cy >= ty and cy < ty + th then
                spot = hl.dsp.focus({ window = "address:" .. t.address })
                break
            end
        end
    end
    hl.dispatch(spot)
    if not win then return spot end
    if o then hl.dispatch(hl.dsp.window.float({ action = o.floating and "enable" or "disable", window = win })) end
    hl.dispatch(hl.dsp.window.move({ workspace = target, window = win }))
    if o and not o.floating then
        -- the new half may be on the wrong side (dwindle puts it right/below): swap towards the old spot
        local n = hl.get_window(win)
        if n then
            local nx, ny = xy(n.at)
            local nw, nh = xy(n.size)
            local dx, dy = (o.x + o.w / 2) - (nx + nw / 2), (o.y + o.h / 2) - (ny + nh / 2)
            if math.max(math.abs(dx), math.abs(dy)) > 50 then
                local dir = math.abs(dx) > math.abs(dy) and (dx < 0 and "left" or "right") or (dy < 0 and "up" or "down")
                NIGHTDRIVE_SWAP(dir, win)
            end
        end
    end
    if o and o.floating then
        hl.dispatch(hl.dsp.window.resize({ x = o.w, y = o.h, exact = true, window = win }))
        hl.dispatch(hl.dsp.window.move({ x = o.x, y = o.y, exact = true, window = win }))
    end
    return hl.dsp.focus({ window = win })
end
local function drawer_return(w)
    local o = drawerOrigin[w.address]
    drawerOrigin[w.address] = nil
    local target = o and hl.get_workspace(o.ws) and o.ws or w.monitor.active_workspace.id
    hl.dispatch(hl.dsp.workspace.toggle_special("drawer"))   -- hide the drawer, the window is shown where it lands
    hl.dispatch(NIGHTDRIVE_PLACE("address:" .. w.address, o, target))
    -- to the workspace it left: back into its group, if that is there (anywhere else it stays out of groups)
    if o and o.group and target == o.ws then NIGHTDRIVE_TAB_BACK(w.address, o.group) end
end
function NIGHTDRIVE_DRAWER_SEND()   -- global, as NIGHTDRIVE_SWAP: group_move_test.py calls it
    local w = hl.get_active_window()
    if not w then return end
    -- A tab goes alone, out of its group (window-groups.lua, #3220); it falls from the group's place, and coming
    -- back to that workspace it rejoins the group
    local x, y = xy(w.at)
    local sw, sh = xy(w.size)
    local was = { x = x, y = y, w = sw, h = sh }   -- copied: a window from hl may be read live
    local from
    w, from = NIGHTDRIVE_TAB_ALONE(w)
    if not w then return end
    if w.workspace and w.workspace.name == "special:drawer" then
        drawer_return(w)
    else
        drawer_throw(w, was, from)
    end
end
hl.bind(mod .. " + SHIFT + D", function() NIGHTDRIVE_DRAWER_SEND() end)
hl.bind(mod .. " + D", hl.dsp.workspace.toggle_special("drawer"))   -- empty, it shows a hint (quickshell/Drawer.qml)

-- Mouse: ⌘+drag moves, ⌘+right-drag resizes. Over the top bar there's no window, so the press goes on to the bar, where
-- ⌘+drag moves an icon (quickshell/Bar.qml); the bar has no keyboard focus to see ⌘, so this event tells it. It comes
-- first: the last binding's result decides whether the press goes on.
hl.bind(mod .. " + mouse:272", hl.dsp.event("nightdrive-cmd-press"), { non_consuming = true })
hl.bind(mod .. " + mouse:272", hl.dsp.window.drag(),   { mouse = true, dont_inhibit = true })
hl.bind(mod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true, dont_inhibit = true })


-- Media keys (MacBook top row)
hl.bind("XF86AudioRaiseVolume",  hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ 0 ; wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+ ; qs ipc call osd volume"), { locked = true, repeating = true })
-- At 0 % the speakers (Asahi's filter chain) still let sound through, so the step that reaches 0 also mutes.
hl.bind("XF86AudioLowerVolume",  hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%- ; if wpctl get-volume @DEFAULT_AUDIO_SINK@ | grep -q 'Volume: 0.00'; then wpctl set-mute @DEFAULT_AUDIO_SINK@ 1; else wpctl set-mute @DEFAULT_AUDIO_SINK@ 0; fi ; qs ipc call osd volume"), { locked = true, repeating = true })
hl.bind("XF86AudioMute",         hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle ; qs ipc call osd volume"),     { locked = true })
hl.bind("XF86MonBrightnessUp",   hl.dsp.exec_cmd(scripts .. "/brightness screen up"),   { locked = true, repeating = true })   -- F2: screen brightness, 5 % steps on the eye's curve (scripts/brightness)
hl.bind("XF86MonBrightnessDown", hl.dsp.exec_cmd(scripts .. "/brightness screen down"), { locked = true, repeating = true })   -- F1
hl.bind(mod .. " + XF86MonBrightnessUp",   hl.dsp.exec_cmd(scripts .. "/brightness kbd up"),   { locked = true, repeating = true })   -- ⌘F2: keyboard backlight (10 % steps)
hl.bind(mod .. " + XF86MonBrightnessDown", hl.dsp.exec_cmd(scripts .. "/brightness kbd down"), { locked = true, repeating = true })   -- ⌘F1
hl.bind("XF86PowerOff", hl.dsp.exec_cmd("qs ipc call power toggle"))   -- power button (Touch ID key): power dialog (PowerDialog.qml) instead of an instant shutdown; logind must be set to ignore the key, see config/system/logind-power-key.conf
hl.bind("XF86Sleep", hl.dsp.exec_cmd(scripts .. "/dnd --by key"), { locked = true })   -- F6 (Apple keyboard sends KEY_SLEEP): do not disturb (Quickshell notifications + toast); logind must be set to ignore the key, see config/system/logind-ignore-sleep-key.conf
-- The player that is playing, else the one that played last (hypr/scripts/media), not the first one playerctl lists
hl.bind("XF86AudioNext",  hl.dsp.exec_cmd(scripts .. "/media next"),     { locked = true })
hl.bind("XF86AudioPause", hl.dsp.exec_cmd(scripts .. "/media pause"),    { locked = true })   -- always pause, never toggle: Bluetooth headphones send PAUSE when taken off
hl.bind("XF86AudioPlay",  hl.dsp.exec_cmd(scripts .. "/media play"),     { locked = true })   -- F8: play/pause, or starts Deck (if installed) if no player is open
hl.bind("XF86AudioPrev",  hl.dsp.exec_cmd(scripts .. "/media previous"), { locked = true })
