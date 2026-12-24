-- A game of Steam's opens full screen on a workspace of its own, as on a Steam Deck (#5939): beside other windows it was a
-- tile like any, and one that draws at the screen's size whatever its window's (News Tower) showed only its left part.
-- When it closes, the desktop goes back to the workspace it was started from. ⌘Tab leaves it running meanwhile.
--
-- Two kinds of window:
-- - Proton's, and many native games', have the class steam_app_<appid>: a rule, so they are never a tile even for a frame.
-- - Other native games name their windows as they like (Splittown: "visplayer"), and a rule can't match a process: known
--   by the program, one in Steam's library folder, and made so as soon as the window is open. On an ARM Mac every window
--   from Steam's VM has the VM's process: there, one that isn't Steam's own is a game's.
-- One that floats by its own wish (a launcher or a dialog of a fixed size, a menu) stays as it is, over what is there.
--
-- "emptym": the workspace shown when it has no windows, else the first without any on this screen (display.lua gives
-- some to other screens).

local TestProcess = require("test-process")

local CLASS       = "steam_app_%d+"
local OWN         = "emptym"
local RETURN_MS   = 400     -- a game's splash closes and its real window opens: no trip to the desktop between them
local LIBRARY     = "/steamapps/common/"
-- Steam's own tools in the library folder, which run other programs too
local TOOLS       = { "^SteamLinuxRuntime", "^Proton" }

hl.window_rule({
    name  = "games-full-screen",
    match = { class = "^steam_app_\\d+$", float = false },
    fullscreen = true,
    workspace  = OWN,
})

-- The workspace the user was on before the one shown now, while a window's map changes it: that all happens in one go,
-- and a timer runs only after it
local settled
local function settle()
    hl.timer(function ()
        local ws = hl.get_active_workspace()
        settled = ws and ws.id
    end, { timeout = 1, type = "oneshot" })
end
settle()
hl.on("workspace.active", settle)
hl.on("monitor.focused", settle)

local function steams_class(w)
    return w.class:match("^" .. CLASS .. "$") ~= nil or w.initial_class:match("^" .. CLASS .. "$") ~= nil
end

local function read(pid, what)
    local f = io.open(string.format("/proc/%d/%s", pid, what), "rb")
    if not f then return "" end
    local text = f:read("a") or ""   -- nil: the process went meanwhile
    f:close()
    return text
end

-- Whether a program's memory map has a file of a game in Steam's library: its own program, or a library beside it. The
-- environment (SteamAppId) wouldn't do: a browser a game opens has it too.
local function in_library(maps)
    for folder in maps:gmatch(LIBRARY .. "([^\n]+)") do
        local tool = false
        for _, t in ipairs(TOOLS) do tool = tool or folder:match(t) ~= nil end
        if not tool then return true end
    end
    return false
end

local function native_game(w)
    local pid = w.pid
    if not pid or pid <= 1 then return false end
    local class = w.class:lower()
    if class == "steam" or class == "steamwebhelper" then return false end
    local cmd = read(pid, "cmdline")
    local program = cmd:match("^[^%z]*")
    if program:match("([^/]*)$") == "muvm" then return w.xwayland and cmd:find("steam", 1, true) ~= nil end
    return in_library(read(pid, "maps"))
end

local open = {}     -- a game's window: address -> { ws = its workspace, from = the one it was started from }

-- behind: the window that was full screen where it opened (Steam's Big Picture), which its moment there as a tile ended
local function own_workspace(address, from, behind)
    local win = "address:" .. address
    local w = hl.get_window(win)
    if not w or w.floating or not w.workspace then return end
    if #w.workspace:get_windows() > 1 then hl.dispatch(hl.dsp.window.move({ workspace = OWN, window = win })) end
    w = hl.get_window(win)
    if (w.fullscreen or 0) < 2 then
        hl.dispatch(hl.dsp.window.fullscreen({ mode = "fullscreen", action = "set", window = win }))
    end
    open[address] = { ws = w.workspace.id, from = from }
    local b = behind and hl.get_window("address:" .. behind.address)
    if b and w.workspace.id ~= from and (b.fullscreen or 0) ~= behind.internal then
        hl.dispatch(hl.dsp.window.fullscreen_state({ internal = behind.internal, client = behind.client, action = "set",
                                                     window = "address:" .. behind.address }))
    end
end

hl.on("window.open", function (w)
    if not w or w.floating or not w.workspace then return end
    if steams_class(w) then
        open[w.address] = { ws = w.workspace.id, from = settled }
    elseif not (w.pid and TestProcess.name(w.pid)) and native_game(w) then
        -- After the map: full screen set in the middle of it is taken for another window's, which the new one ends
        local address, from, full = w.address, w.workspace.id, w.workspace.fullscreen_window
        local behind = full and full.address ~= address
            and { address = full.address, internal = full.fullscreen, client = full.fullscreen_client or 0 } or nil
        hl.timer(function () own_workspace(address, from, behind) end, { timeout = 1, type = "oneshot" })
    end
end)

hl.on("window.close", function (w)
    local game = w and open[w.address]
    if not game then return end
    open[w.address] = nil
    if not game.from or game.from == game.ws then return end
    hl.timer(function ()
        local ws = hl.get_active_workspace()
        if ws and ws.id == game.ws and #ws:get_windows() == 0 then hl.dispatch(hl.dsp.focus({ workspace = game.from })) end
    end, { timeout = RETURN_MS, type = "oneshot" })
end)
