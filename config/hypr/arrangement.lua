-- The screens' arrangement (#1800): where each is, which is the main display and which virtual screens are away, as the
-- Displays page (config/settings/displays) and scripts/arrange save it in ~/.local/state/nightdrive/arrangement:
--
--     <x> <y> <screen>     its top left corner in layout pixels (after the scale)
--     away <screen>        a virtual screen out of the pointer's reach
--     main <screen>        the main display, which has workspaces 1–9
--     set <screen>|<screen>…   the places after it are that set of displays' alone (#4883)
--
-- <screen> is an external display's "desc:<description>" (its make, model and serial: its place follows it to another
-- port), else its output's name (eDP-1, HEADLESS-IPAD), as is each of two displays with one description (#4747).
-- display.lua and virtual-display.lua read it at every load; a screen it doesn't name keeps their places (display side,
-- vnc-display place), and without the file nothing changes.
--
-- The places before any set are the desk's whole arrangement. With some of its displays missing (unplugged, dark after
-- a wake, the lid closed), a set saved for the displays there is used; without one, the whole one's places compacted
-- (resolve below), as left where they were the laptop and the main display no longer touched and the pointer couldn't
-- cross (#4883). The whole one's places come back with the missing display.

local HOME = os.getenv("HOME")
local STATE = HOME .. "/.local/state/nightdrive/arrangement"
local LAYOUT = HOME .. "/.config/hypr/scripts/arrange_layout.py"   -- the geometry, shared with scripts/arrange

local M = {}

-- A set's name: its displays' keys sorted, as scripts/arrange writes it
local function setKey(keys)
    table.sort(keys)
    return table.concat(keys, "|")
end

local whole, sets, away, main = {}, {}, {}, nil
local f = io.open(STATE)
if f then
    local into = whole
    for line in f:lines() do
        local x, y, key = line:match("^(%-?%d+) (%-?%d+) (.+)$")
        if x then into[key] = x .. "x" .. y end
        local set = line:match("^set (.+)$")
        if set then
            local keys = {}
            for k in set:gmatch("[^|]+") do keys[#keys + 1] = k end
            into = {}
            sets[setKey(keys)] = into
        end
        away[line:match("^away (.+)$") or ""] = true
        -- A set's main: chosen while the whole one's main display was missing, for that set alone
        local m = line:match("^main (.+)$")
        if m and into == whole then main = m elseif m then into["\0main"] = m end
    end
    f:close()
end
away[""] = nil
local places = whole   -- the places in use: resolve's

-- Descriptions two connected displays share (one model without distinct serials): they go by their outputs, as one
-- key for both put them at one place (#4747). Noted from each list resolve and ordered get.
local twins = {}
local function noteTwins(list)
    local seen = {}
    twins = {}
    for _, m in ipairs(list or {}) do
        local d = m.description
        if d and d ~= "" then
            if seen[d] then twins[d] = true end
            seen[d] = true
        end
    end
end

local function byDesc(m)
    return m.description and m.description ~= "" and not twins[m.description]
end

-- The names a monitor goes by in the file: its description first (an external display), then its output
local function keys(m)
    local k = {}
    if byDesc(m) then k[#k + 1] = "desc:" .. m.description end
    k[#k + 1] = m.name
    return k
end

local function isVirtual(name) return name:match("^HEADLESS%-") ~= nil end
local function isBuiltin(name)
    return name:match("^eDP%-") or name:match("^LVDS%-") or name:match("^DSI%-")
end

-- The key scripts/arrange gives a screen: an external display's description, else its output
local function keyOf(m)
    if not isBuiltin(m.name) and not isVirtual(m.name) and byDesc(m) then
        return "desc:" .. m.description
    end
    return m.name
end

-- On the desk now: a laptop's panel by the lid (off), not by disabled, which on opening the lid still says it was off
-- at the first load, which then took the set without it (and two screens at one place)
local function isOn(m, off)
    if isBuiltin(m.name) then return not off[m.name] end
    return not m.disabled and not off[m.name]
end

-- The places for the screens there now, at each load before position() is asked (display.lua): list is Hyprland's
-- monitors, size(m) a monitor's w, h in layout pixels, off[name] true for one turned off (the lid closed). A set saved
-- for the displays on is taken as it is; else, when some of the whole arrangement's displays are missing, its places
-- for the rest go through arrange_layout.py's compact, which brings any cut off back beside the main display's.
function M.resolve(list, size, off)
    noteTwins(list)
    local desk, keys, present = {}, {}, {}
    for _, m in ipairs(list) do
        if not isVirtual(m.name) and isOn(m, off) then
            desk[#desk + 1] = m
            keys[#keys + 1] = keyOf(m)
            present[keyOf(m)] = true
        end
    end
    local own = sets[setKey(keys)]
    if own then
        places = setmetatable({}, { __index = whole })
        for k, v in pairs(own) do places[k] = v end
        main = own["\0main"] or main
        places["\0main"] = nil
        return
    end
    local missing = false
    for k in pairs(whole) do
        if not isVirtual(k) and not present[k] then missing = true end
    end
    if not missing then return end
    -- The displays on and the virtual screens there (they give way), each at its saved place; one without stays out
    local args, byName, first = {}, {}, nil
    for _, m in ipairs(list) do
        local at = (isOn(m, off) or isVirtual(m.name)) and M.position(m)
        if at and not (isVirtual(m.name) and away[m.name]) then
            local x, y = at:match("^(%-?%d+)x(%-?%d+)$")
            local w, h = size(m)
            args[#args + 1] = string.format("%s:%s:%s:%d:%d%s", m.name, x, y, w, h, isVirtual(m.name) and ":soft" or "")
            byName[m.name] = m
            if not first and not isVirtual(m.name) and M.isMain(m) then first = m.name end
        end
    end
    if #args < 2 then return end
    local p = io.popen("python3 -I " .. LAYOUT .. " compact" .. (first and (" --main " .. first) or "") ..
                       " '" .. table.concat(args, "' '") .. "' 2>/dev/null")
    if not p then return end
    local out = p:read("*a") or ""
    p:close()
    local resolved = setmetatable({}, { __index = whole })
    for name, x, y in out:gmatch("(%S+) (%-?%d+) (%-?%d+)") do
        if byName[name] then resolved[keyOf(byName[name])] = x .. "x" .. y end
    end
    places = resolved   -- python3 missing or failing: nothing read, the saved places stand
end

-- "XxY" for Hyprland's monitor rule, or nil when the file doesn't place it
function M.position(m)
    for _, k in ipairs(keys(m)) do
        if places[k] then return places[k] end
    end
    return nil
end

function M.isMain(m)
    if not main then return false end
    for _, k in ipairs(keys(m)) do
        if k == main then return true end
    end
    return false
end

-- Hyprland's monitors with the main display first, so code that takes "the first external display" takes it
function M.ordered(list)
    noteTwins(list)
    local out = {}
    for _, m in ipairs(list) do if M.isMain(m) then out[#out + 1] = m end end
    for _, m in ipairs(list) do if not M.isMain(m) then out[#out + 1] = m end end
    return out
end

-- virtual-display.lua's lines with the file's say: at = "XxY" for one it places, place = "away" for one it put away
-- (and one it placed is no longer away, whatever vnc-display's line says)
function M.virtual(list)
    for _, d in ipairs(list) do
        if away[d.name] then
            d.place = "away"
        elseif places[d.name] then
            d.at = places[d.name]
            if d.place == "away" then d.place = "right" end
        end
    end
    return list
end

return M
