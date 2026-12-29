-- What starts with the session, and the autologin start under the login screen (greeter/lock.qml). Required once
-- from hyprland.lua; returns the session's state for the rest of the config:
--   locked()   under the login screen at an autologin start (the screen's corners stay off then: corners.lua)
--   starts     the commands the plugins that are on run once as the session starts (hyprland.lua's PLUGINS: p.start)
--   daemon     daemon(name, cmd, opts): a program that runs as long as the session, supervised (daemons.lua); a
--              plugin's p.daemon
--   unlocked   run once the login apps have started (corners.lua sets it)

local HOME = os.getenv("HOME")
local daemons = require("daemons")
local daemon = daemons.add
local session = { starts = {}, daemon = daemon, unlocked = function () end }

-- Autologin (config/greeter/switch.sh autologin) starts this session with NIGHTDRIVE_LOCKED_START=1: the login screen
-- (greeter/lock.qml) locks it first, and nothing else starts until the lock is secure. If the lock isn't up in
-- LOCK_TIMEOUT seconds, the session exits to greetd's login screen rather than stay open.
local LOCK_TIMEOUT = 20
local LOCKED_START = os.getenv("NIGHTDRIVE_LOCKED_START") == "1"
hl.env("NIGHTDRIVE_LOCKED_START", "")   -- not for apps started here (a nested Hyprland would lock itself too)
local RUNTIME = os.getenv("XDG_RUNTIME_DIR") or "/tmp"
-- Flags rather than variables: they survive a config reload, and each step runs once even if the lock is started again
local LOCKED_FLAG   = RUNTIME .. "/nightdrive-session-started"
local UNLOCKED_FLAG = RUNTIME .. "/nightdrive-apps-started"

local function exists(path)
    local f = io.open(path)
    if f then f:close() end
    return f ~= nil
end
-- Under the login screen at an autologin start: before the password (the login apps start with it)
function session.locked()
    return (LOCKED_START or exists(LOCKED_FLAG)) and not exists(UNLOCKED_FLAG)
end

local function once(flag)
    local f = io.open(flag)
    if f then f:close(); return false end
    f = io.open(flag, "w")
    if f then f:close() end
    return true
end

-- Before the lock is secure at an autologin start, no key does anything: the session is open under no lock for that
-- moment (up to LOCK_TIMEOUT), and a key could start a terminal. Keys typed then go to no window, as there is none yet.
-- (catchall: every key, and a submap with no binding in it isn't registered)
hl.define_submap("boot", function () hl.bind("catchall", function () end) end)

-- What runs all through the session: a new one goes here, not in an exec_cmd below (daemons_test.py), so that it comes
-- back after a crash. Theme colours (~/.cache/nightdrive, hypr/scripts/theme) before the first: Quickshell (the top bar,
-- its menus and the notifications) reads them on startup. hypr/scripts/desktop-shell runs qs and starts it again after a crash.
local SCRIPTS = HOME .. "/.config/hypr/scripts/"
daemon("desktop-shell", SCRIPTS .. "desktop-shell run", { apps = true, before = SCRIPTS .. "theme apply" })
daemon("idle", SCRIPTS .. "idle start", { apps = true })   -- hypridle with the screensaver and screen-off times (launcher › Settings › Screensaver); apps: the lock
daemon("lid", SCRIPTS .. "lid watch")   -- the lid with an external display (display.lua)
daemon("vm-display", SCRIPTS .. "vm-display watch")   -- in a VM, its screen follows its window (display.lua)
daemon("vm-clipboard", SCRIPTS .. "vm-clipboard watch")   -- in a Garage VM, the host's clipboard sent to it
daemon("dictate", SCRIPTS .. "dictate daemon")   -- speech to text (F5), Parakeet
-- Headphone EQ in the background (presets: config/easyeffects, picked from the headphone icon in the top bar). Only with
-- PipeWire's socket (socket-activated, there before the session): without it EasyEffects aborts with a core dump, as in
-- the sandbox, which has no audio. ee-follow starts it, supervised too, and starts it again when it stays on an old
-- output (#2038).
daemon("ee-follow", "sh -c '[ -S \"$XDG_RUNTIME_DIR/pipewire-0\" ] || exit 0; exec \"$HOME/.config/hypr/scripts/ee-follow\"'")
daemon("bt-audio-follow", SCRIPTS .. "bt-audio-follow")   -- Bluetooth headphones become the output when they connect
daemon("jack-volume", SCRIPTS .. "jack-volume")   -- headphones or speakers in the jack: a volume for each, starts quiet
daemon("airplay-volume", SCRIPTS .. "airplay-volume")   -- AirPlay speakers start at most at 30 %: their volume is the speaker's own
daemon("headphones-ctl", SCRIPTS .. "headphones-ctl")   -- Sony / AirPods: listening mode in the headphones menu, AirPods ear detection
daemon("remote-login", SCRIPTS .. "remote-login watch")   -- Remote login on: a network joined for the first time asks whether to allow it
daemon("net-watch", SCRIPTS .. "net-watch", { apps = true })   -- "No internet" and "Back online" from NetworkManager's connectivity check; opens a portal's page
daemon("nm-applet", "nm-applet --indicator", { apps = true })
daemon("blueman-applet", SCRIPTS .. "blueman-start")   -- once Bluetooth is on, or it would block the radio; not apps: its tray icon is a program of its own, and one left behind would show twice
daemon("bt-notify", SCRIPTS .. "bt-notify")   -- Connected / Disconnected with a Disconnect button, in place of Blueman's
daemon("clipboard-text", "wl-paste --type text --watch cliphist store")
daemon("clipboard-image", "wl-paste --type image --watch cliphist store")
daemon("clipboard-keep", SCRIPTS .. "clipboard-keep")   -- what was copied stays when the program it was copied in closes

-- The session: everything but the login apps. Runs under the lock at an autologin start (lock.qml calls it once secure).
function NightdriveLocked()
    if not once(LOCKED_FLAG) then return end
    hl.dispatch(hl.dsp.submap("reset"))   -- the keys again ("boot" above), the lock's own (volume, brightness) among them
    -- The keyring daemon that greetd's PAM started gets its secrets and pkcs11 parts (a desktop's login does this): without
    -- them the lock's PAM can't open the login keyring with the password, and an app asking for a secret started a
    -- second daemon that asked for the password again
    hl.exec_cmd("gnome-keyring-daemon --start --components=secrets,pkcs11")
    -- graphical-session.target for xdg-desktop-portal (config/systemd/user); restart: fresh environment after a re-login.
    -- XDG_SESSION_TYPE first: Hyprland sets it (wayland) only for its own children and leaves it out of what it imports
    -- into systemd, so an app a user service starts (a Tasks turn, the crash report terminal) took it for an X11
    -- session: Chromium browsers opened in XWayland at scale 1, all tiny (#3990).
    -- PATH: Hyprland imports it too, but not for sure after path.lua has added the user's own commands (#5984).
    -- A fresh login id beside the bus's kept states (config/signals/states_file.py): a runtime dir that outlived the last
    -- session (linger, an ssh session) keeps its states, and the bus then knows they are another login's (#4943)
    -- Files' Open and Save window (`files picker`): put in place before the portal can start, as it reads its backends only
    -- then, and looked at once it has (timeout: the session never waits for it long)
    -- The display and Hyprland's own names with them: Hyprland imports them by itself, but not for sure before the portal
    -- and Files' backend start below, and a nested one (the sandbox) not at all (#6226)
    hl.exec_cmd("sh -c 'dbus-update-activation-environment --systemd XDG_SESSION_TYPE PATH WAYLAND_DISPLAY "
        .. "XDG_CURRENT_DESKTOP HYPRLAND_INSTANCE_SIGNATURE; "
        .. "mkdir -m 700 -p \"$XDG_RUNTIME_DIR/nightdrive\" && cat /proc/sys/kernel/random/uuid > \"$XDG_RUNTIME_DIR/nightdrive/login\"; "
        .. "files=\"$HOME/.local/bin/files\"; [ -x \"$files\" ] && timeout 20 \"$files\" picker login; "
        .. "systemctl --user restart nightdrive-session.target; "
        .. "[ ! -x \"$files\" ] || exec \"$files\" picker guard'")
    hl.exec_cmd(HOME .. "/.config/hypr/scripts/wallpaper restore")   -- swaybg with the remembered wallpaper (change: launcher › Settings › Background)
    hl.exec_cmd("playerctld daemon")   -- remembers which player played last, for the media keys (hypr/scripts/media); D-Bus starts it again
    -- reset-failed: the previous session's agent crash-loops after logout (Restart=on-failure) and hits the start limit
    hl.exec_cmd("sh -c 'systemctl --user reset-failed hyprpolkitagent; systemctl --user restart hyprpolkitagent'")
    daemons.start_all()
    for _, cmd in ipairs(session.starts) do hl.exec_cmd(cmd) end
end

-- The login apps: after the password at an autologin start, as they may ask the keyring (the lock's PAM opens it)
-- The lock calls it at every unlock (lock.qml, and hyprlock's in scripts/lock): the ones after the first are for places
-- (schedule's and remind's rows wait for the unlock themselves, as rules on the signal bus: #3762)
function NightdriveUnlocked()
    if not once(UNLOCKED_FLAG) then
        hl.exec_cmd(HOME .. "/.config/hypr/scripts/places check")   -- arrived or left while locked (net-watch tells the rest)
        return
    end
    hl.exec_cmd(HOME .. "/.config/hypr/scripts/autostart")   -- the user's login apps (launcher › Settings › Apps › Startup; 1Password by default)
    hl.exec_cmd(HOME .. "/.config/hypr/scripts/reopen session offer")   -- the battery ran out: open its windows again?
    hl.exec_cmd(HOME .. "/.config/hypr/scripts/remind restore")   -- quick reminders: their timers again, the missed ones told
    hl.exec_cmd(HOME .. "/.config/hypr/scripts/schedule restore")   -- scheduled commands: timers again, login's and missed ones run or asked
    hl.exec_cmd(HOME .. "/.config/hypr/scripts/followup restore")   -- Claude's follow-ups: timers again, a missed round runs now
    -- Arriving at or leaving a place: --wake, as a login is like waking (it may have been shut down elsewhere)
    hl.exec_cmd(HOME .. "/.config/hypr/scripts/places check --wake")
    hl.exec_cmd(HOME .. "/.config/welcome/welcome login")   -- a new install's first login: Welcome to Nightdrive (later ones: a reminder)
    session.unlocked()
end

hl.on("hyprland.start", function ()
    -- The flags are from an earlier session of this login (the runtime dir lives as long as the user has a session)
    os.remove(LOCKED_FLAG); os.remove(UNLOCKED_FLAG)
    if not LOCKED_START then
        NightdriveLocked(); NightdriveUnlocked()
        return
    end
    hl.dispatch(hl.dsp.submap("boot"))
    -- Through the lock script, which starts the lock again if it dies (a screen going away as it starts). No lock when the
    -- encrypted disk was just opened with the login password (greeter/disk-login.py)
    hl.exec_cmd(HOME .. "/.config/hypr/scripts/boot-lock")
    hl.exec_cmd("sh -c 'sleep " .. LOCK_TIMEOUT .. "; [ -e \"" .. LOCKED_FLAG .. "\" ] || hyprctl dispatch \"hl.dsp.exit()\"'")
end)

return session
