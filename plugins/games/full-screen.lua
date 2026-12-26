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
-- Steam's other software (Blender, Aseprite) is no game, once Steam's list has been read (steam_apps below).
--
-- Steam's Big Picture (#5946) has a workspace of its own the same way. A game started from it closes back to it, and it
-- closes to where it was opened from, with Steam's window as it was. Its two calls for hypr/scripts/games_big_picture.py
-- are at the end: leave() and refuse().
--
-- "emptym": the workspace shown when it has no windows, else the first without any on this screen (display.lua gives
-- some to other screens).

local TestProcess = require("test-process")
local held = require("keyboard-layer").held

local CLASS       = "^steam_app_(%d+)$"
local OWN         = "emptym"
local RETURN_MS   = 400     -- a game's splash closes and its real window opens: no trip to the desktop between them
local STEAM_BACK_MS = 1500
local LIBRARY     = "/steamapps/common/"
-- Steam's own tools in the library folder, which run other programs too
local TOOLS       = { "^SteamLinuxRuntime", "^Proton" }

hl.window_rule({
    name  = "games-full-screen",
    match = { class = "^steam_app_\\d+$", float = false },
    fullscreen = true,
    workspace  = OWN,
})

local function read_file(path)
    local f = io.open(path, "rb")
    if not f then return "" end
    local text = f:read("a") or ""   -- nil: a process went meanwhile
    f:close()
    return text
end

local function read(pid, what) return read_file(string.format("/proc/%d/%s", pid, what)) end

-- The appids of Steam's software that isn't a game, from its list as games_library.py's steam_apps keeps it. Without the
-- list (Games' Library hasn't been opened) everything counts as a game.
local software, ids = {}, {}
local cache = os.getenv("XDG_CACHE_HOME") or (os.getenv("HOME") .. "/.cache")
for id, app in read_file(cache .. "/nightdrive/steam-appinfo.json"):gmatch('"(%d+)": (%b{})') do
    local kind = app:match('"type": "(%a+)"')
    if kind == "application" or kind == "tool" then
        software[id] = true
        ids[#ids + 1] = id
    end
end
if #ids > 0 then
    hl.window_rule({
        name  = "games-not-software",
        match = { class = "^steam_app_(" .. table.concat(ids, "|") .. ")$" },
        fullscreen = false,
        workspace  = "unset",
    })
end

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

-- Whether a program runs code of a game in Steam's library: its own, or a library beside it. The environment
-- (SteamAppId) wouldn't do: a browser a game opens has it too. Only code: an editor may have a game's data file open.
local function in_library(maps)
    for perms, path in maps:gmatch("%x+%-%x+ (%S+) [^\n/]*(/[^\n]*)") do
        local folder = perms:find("x", 1, true) and path:match(LIBRARY .. "(.*)")
        if folder then
            local tool = false
            for _, t in ipairs(TOOLS) do tool = tool or folder:match(t) ~= nil end
            if not tool then return true end
        end
    end
    return false
end

local function is_game(w)
    local appid = w.class:match(CLASS) or w.initial_class:match(CLASS)
    if appid then return not software[appid] end
    local pid = w.pid
    if not pid or pid <= 1 or TestProcess.name(pid) then return false end
    local class = w.class:lower()
    if class == "steam" or class == "steamwebhelper" then return false end
    local cmd = read(pid, "cmdline")
    local program = cmd:match("^[^%z]*")
    if program:match("([^/]*)$") == "muvm" then return w.xwayland and cmd:find("steam", 1, true) ~= nil end
    return in_library(read(pid, "maps")) and not software[read(pid, "environ"):match("SteamAppId=(%d+)") or ""]
end

local open = {}     -- a game's window: address -> its workspace
local home = {}     -- a game's workspace -> the one it was started from, never itself a game's
local big           -- Big Picture's window: { address, ws, from = where it was opened, steam = where Steam's window was }

local function remember(address, ws, from)
    open[address] = ws
    while home[from] do from = home[from] end      -- a game's second window: opened from its first one's workspace
    if from and from ~= ws then home[ws] = from end
end

-- A game's window once its map is over: only what the rule didn't do. from: the workspace it was started from; behind:
-- the window that was full screen there (Steam's Big Picture), which a native game's moment as a tile ended.
local function settle_game(address, from, behind)
    local win = "address:" .. address
    local w = hl.get_window(win)
    if not w or w.floating or not w.workspace then return end
    if #w.workspace:get_windows() > 1 then
        -- Going along focuses it, which would take the keyboard from the launcher or a menu
        hl.dispatch(hl.dsp.window.move({ workspace = OWN, follow = not held(), window = win }))
        w = hl.get_window(win)
    end
    -- Hyprland leaves the rule's full screen out while a layer has the keyboard
    if (w.fullscreen or 0) < 2 then
        hl.dispatch(hl.dsp.window.fullscreen_state({ internal = 2, client = 2, action = "set", window = win }))
    end
    remember(address, w.workspace.id, from)
    local b = behind and hl.get_window("address:" .. behind.address)
    if b and w.workspace.id ~= from and (b.fullscreen or 0) ~= behind.internal then
        hl.dispatch(hl.dsp.window.fullscreen_state({ internal = behind.internal, client = behind.client, action = "set",
                                                     window = "address:" .. behind.address }))
    end
end

-- The full-screen window where the next one opens. Read before it has a place: by window.open its place as a tile, or
-- its own full screen, has ended the other's.
local under
hl.on("window.open_early", function (w)
    local full = w and w.workspace and w.workspace.fullscreen_window
    under = full and full.address ~= w.address
        and { address = full.address, internal = full.fullscreen, client = full.fullscreen_client or 0 } or nil
end)

hl.on("window.open", function (w)
    if not w or w.floating or not w.workspace or not is_game(w) then return end
    -- The rule has changed the workspace already; a native game opened on the one shown
    local address, behind = w.address, under
    local from = w.class:match(CLASS) and settled or w.workspace.id
    -- After the map: full screen set in the middle of it is taken for another window's, which the new one ends
    hl.timer(function () settle_game(address, from, behind) end, { timeout = 1, type = "oneshot" })
end)

hl.on("window.close", function (w)
    local ws = w and open[w.address]
    if not ws then return end
    open[w.address] = nil
    hl.timer(function ()
        for _, other in pairs(open) do if other == ws then return end end
        local back = home[ws]
        home[ws] = nil
        local now = hl.get_active_workspace()
        if back and now and now.id == ws and #now:get_windows() == 0 then hl.dispatch(hl.dsp.focus({ workspace = back })) end
    end, { timeout = RETURN_MS, type = "oneshot" })
end)

local function is_big(w) return w.class:lower() == "steam" and w.title:lower():match("big.picture") ~= nil end

-- Steam's own window, which gives way to Big Picture and comes back as that closes. Not its dialogs and menus, which float
local function steam_window()
    for _, w in ipairs(hl.get_windows() or {}) do
        if w.class:lower() == "steam" and w.title == "Steam" and not w.floating and w.workspace then return w end
    end
end

local refused           -- the refuse() in force, a table of its own
-- Meanwhile neither it nor Steam's own window, which comes back after it, takes the keyboard from what the user opened.
-- Not special:bg: a window that asks for the focus there is brought forward (hyprland.lua)
local AWAY = "special:steam-away"
local away = {
    hl.window_rule({ name = "games-refused", match = { class = "^[Ss]team$", title = "(?i).*big.picture.*" }, workspace = AWAY .. " silent",
                     no_initial_focus = true, suppress_event = "activate activatefocus fullscreen" }),
    hl.window_rule({ name = "games-refused-steam", match = { class = "^[Ss]team$", title = "^Steam$" },
                     no_initial_focus = true, suppress_event = "activate activatefocus" }),
}
local function keep_away(on) for _, r in ipairs(away) do r:set_enabled(on) end end
keep_away(false)

local function settle_big(address, from, steam)
    local win = "address:" .. address
    local w = hl.get_window(win)
    if not w or not w.workspace or (big and big.address == address) then return end
    if refused then
        big = { address = address, steam = steam, away = true }
        if w.workspace.name ~= AWAY then hl.dispatch(hl.dsp.window.move({ workspace = AWAY, follow = false, window = win })) end
        return
    end
    local others = 0
    for _, o in ipairs(w.workspace:get_windows()) do
        if o.address ~= address and not (o.class:lower() == "steam" and o.title == "Steam") then others = others + 1 end
    end
    if others > 0 then
        hl.dispatch(hl.dsp.window.move({ workspace = OWN, follow = not held(), window = win }))
        w = hl.get_window(win)
    end
    if (w.fullscreen or 0) < 2 then
        hl.dispatch(hl.dsp.window.fullscreen_state({ internal = 2, client = 2, action = "set", window = win }))
    end
    while home[from] do from = home[from] end
    big = { address = address, ws = w.workspace.id, from = from, steam = steam }
end

local function opened_big(w)
    if not is_big(w) or not w.workspace or (big and big.address == w.address) then return end
    local s = steam_window()        -- gone in a moment
    local address, from, steam = w.address, w.workspace.id, s and s.workspace.name
    hl.timer(function () settle_big(address, from, steam) end, { timeout = 1, type = "oneshot" })
end
hl.on("window.open", function (w) if w then opened_big(w) end end)
hl.on("window.title", function (w) if w then opened_big(w) end end)     -- a window Steam uses again

-- Steam's window is back, on the workspace shown: to its own, or out of the desktop (Steam stays in the tray) if it had none
local function put_steam_back(was)
    local s = steam_window()
    if not s or was.kept or s.workspace.name == was.steam then return end
    was.kept = true
    local win = "address:" .. s.address
    if was.steam then hl.dispatch(hl.dsp.window.move({ workspace = was.steam, follow = false, window = win }))
    else hl.dispatch(hl.dsp.window.close({ window = win })) end
end

hl.on("window.close", function (w)
    if not w or not big or w.address ~= big.address then return end
    local was = big
    big = nil
    for ws, from in pairs(home) do if from == was.ws then home[ws] = was.from end end
    hl.timer(function ()
        put_steam_back(was)
        local now = hl.get_active_workspace()
        if was.from and was.from ~= was.ws and now and now.id == was.ws then hl.dispatch(hl.dsp.focus({ workspace = was.from })) end
    end, { timeout = 1, type = "oneshot" })
    hl.timer(function () put_steam_back(was) end, { timeout = STEAM_BACK_MS, type = "oneshot" })     -- on a slow machine it comes after
end)

-- A reload in the middle of a game (a screen comes, an update) starts this file anew: its games are found again, and
-- the way back is the workspace shown before
for _, w in ipairs(hl.get_windows() or {}) do
    if (w.fullscreen or 0) >= 2 and w.workspace and w.workspace.id and is_game(w) then
        open[w.address] = w.workspace.id
        home[w.workspace.id] = "previous"
    elseif w.workspace and w.workspace.id and is_big(w) then
        big = { address = w.address, ws = w.workspace.id, from = "previous", kept = true }
    end
end

local M = {}

-- The desktop, from a game or Big Picture, which stay as they are: where they were started from, else the first workspace
-- that is neither's
function M.leave()
    local now = hl.get_active_workspace()
    local to = now and home[now.id]
    -- Opened on an empty workspace Big Picture stands where it was opened from
    if big and (to or (now and now.id)) == big.ws then to = big.from ~= big.ws and big.from or nil end
    if to and now and to ~= now.id then return hl.dispatch(hl.dsp.focus({ workspace = to })) end
    local taken, first = { [big and big.ws or 0] = true }, nil
    for _, ws in pairs(open) do taken[ws] = true end
    for _, ws in ipairs(hl.get_workspaces() or {}) do
        if type(ws.id) == "number" and ws.id > 0 and not taken[ws.id] and (not first or ws.id < first) then first = ws.id end
    end
    hl.dispatch(hl.dsp.focus({ workspace = first or OWN }))
end

-- For so long a Big Picture that opens is kept out of sight; gamepad-home closes it
function M.refuse(ms)
    local mine = {}
    refused = mine
    keep_away(true)
    hl.timer(function ()
        if refused == mine then refused = nil; keep_away(false) end
    end, { timeout = ms, type = "oneshot" })
end

-- One is asked for after all: the next opens as it should, and one kept out of sight comes to it
function M.allow()
    refused = nil
    keep_away(false)
    if not big or not big.away then return end
    local was, now = big, hl.get_active_workspace()
    big = nil
    local win = "address:" .. was.address
    hl.dispatch(hl.dsp.window.move({ workspace = OWN, follow = true, window = win }))
    settle_big(was.address, now and now.id, was.steam)
end

package.loaded["games-full-screen"] = M
