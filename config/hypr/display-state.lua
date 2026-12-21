-- The scales and resolutions chosen for each screen (Settings › Display, the Displays window, Claude's display_*
-- tools), as scripts/display saves them in ~/.local/state/nightdrive/display, one per line:
--
--     scale <scale> <screen>      the scale (1.5)
--     mode <WxH@Hz> <screen>      a resolution and rate other than the display's preferred one
--     builtin <side>              where the laptop's own screen is (display side; the Displays window replaces it)
--
-- <screen> is the arrangement's (arrangement.lua): an external display's "desc:<description>" (make, model and
-- serial), so a TV and a work display plugged into the same HDMI port each keep their own scale (#5636), else the
-- output's name (eDP-1, HEADLESS-IPAD), as is each of two connected displays that share a description.
-- A screen <screen> rule is written for a display not here, so it comes at its scale before the reload its arrival
-- sets off.
--
-- Before #5636 the lines named the port ("HDMI-A-1 1.5", "mode HDMI-A-1 3840x2160@120.00"), so a display on that port
-- took the previous one's. Those are still read for that port, and at a load with the port's display there they
-- become that display's (migrate), the value it has now.
--
-- A value on trial (display … --keep: Claude's change while the card asks whether to keep it) is in the runtime dir in
-- the same form, over the saved one; "auto" there is the default again. A restart empties it, so a hard restart on a
-- black screen comes back with the saved value (#1887).

local HOME = os.getenv("HOME")
local M = {}
M.STATE = HOME .. "/.local/state/nightdrive/display"
M.TRIAL = (os.getenv("XDG_RUNTIME_DIR") or "/tmp") .. "/nightdrive/display-trial"

local function isBuiltin(name)
    return name:match("^eDP%-") or name:match("^LVDS%-") or name:match("^DSI%-")
end
local function isVirtual(name) return name:match("^HEADLESS%-") ~= nil end

-- Descriptions two connected displays share (one model without distinct serials): those go by their outputs
local function twinsOf(list)
    local seen, twins = {}, {}
    for _, m in ipairs(list or {}) do
        local d = m.description
        if d and d ~= "" then
            if seen[d] then twins[d] = true end
            seen[d] = true
        end
    end
    return twins
end

-- The key a screen goes by: as arrangement.lua's keyOf and scripts/display's keyof
local function keyOf(m, twins)
    local d = m.description
    if not isBuiltin(m.name) and not isVirtual(m.name) and d and d ~= "" and not twins[d] then
        return "desc:" .. d
    end
    return m.name
end
M.keyOf = function(m, list) return keyOf(m, twinsOf(list or { m })) end

-- One line: { kind = "scale"|"mode"|"builtin", key = <screen>, value = …, legacy = true for a port's line } or nil
function M.parseLine(line)
    local side = line:match("^builtin%s+(%a+)$")
    if side then return { kind = "builtin", value = side } end
    local kind, value, key = line:match("^(%a+) (%S+) (.+)$")
    if (kind == "scale" or kind == "mode") and (value == "auto" or value:match("^%d")) then
        return { kind = kind, key = key, value = value }
    end
    local out, mode = line:match("^mode%s+(%S+)%s+(%S+)$")
    if out then return { kind = "mode", key = out, value = mode, legacy = true } end
    local output, scale = line:match("^(%S+)%s+(%S+)$")
    if output and (scale == "auto" or scale:match("^[%d.]+$")) then
        return { kind = "scale", key = output, value = scale, legacy = true }
    end
    return nil
end

local function readLines(path)
    local lines = {}
    local f = io.open(path)
    if not f then return lines end
    for line in f:lines() do lines[#lines + 1] = line end
    f:close()
    return lines
end

-- A file's values: [kind][key] for the screens' lines, [kind][port] for the old ones
local function parse(path)
    local v = { scale = {}, mode = {}, port = { scale = {}, mode = {} } }
    for _, line in ipairs(readLines(path)) do
        local e = M.parseLine(line)
        if e and e.kind == "builtin" then v.builtin = e.value
        elseif e and e.legacy then v.port[e.kind][e.key] = e.value
        elseif e then v[e.kind][e.key] = e.value end
    end
    return v
end

-- Each port line of the state whose port has a display now becomes that display's, unless it has its own already;
-- either way the port's line goes, or the next display on the port would take it. Written whole and moved over it.
function M.migrate(list)
    if not list or #list == 0 then return false end
    local twins, keyFor = twinsOf(list), {}
    for _, m in ipairs(list) do keyFor[m.name] = keyOf(m, twins) end
    local lines = readLines(M.STATE)
    local own = { scale = {}, mode = {} }
    for _, line in ipairs(lines) do
        local e = M.parseLine(line)
        if e and e.kind ~= "builtin" and not e.legacy then own[e.kind][e.key] = true end
    end
    local out, changed = {}, false
    for _, line in ipairs(lines) do
        local e = M.parseLine(line)
        local key = e and e.legacy and keyFor[e.key]
        if key then
            changed = true
            if not own[e.kind][key] and e.value ~= "auto" then
                out[#out + 1] = e.kind .. " " .. e.value .. " " .. key
                own[e.kind][key] = true
            end
        else
            out[#out + 1] = line
        end
    end
    if not changed then return false end
    local tmp = M.STATE .. ".migrate"   -- not scripts/display's .tmp, which may be written meanwhile
    local f = io.open(tmp, "w")
    if not f then return false end
    f:write(table.concat(out, "\n") .. (#out > 0 and "\n" or ""))
    f:close()
    return os.rename(tmp, M.STATE) ~= nil
end

-- The values for this load: scales and modes by output for the screens there (list: hl.get_monitors()), and by key
-- ("desc:…", or a port's old line) for those not here, whose rules wait for them; and the builtin side.
function M.load(list)
    list = list or {}
    local state, trial = parse(M.STATE), parse(M.TRIAL)
    local twins = twinsOf(list)
    local scales, modes, present = {}, {}, {}
    -- The trial over the saved; a screen's own line over its port's. false: auto on trial, the default
    local function lookup(kind, key, name)
        for _, v in ipairs({ trial, state }) do
            local x = v[kind][key]
            if x == nil then x = v.port[kind][name] end
            if x ~= nil then return x ~= "auto" and x or false end
        end
        return nil
    end
    local into = { scale = scales, mode = modes }
    for _, m in ipairs(list) do
        local key = keyOf(m, twins)
        present[key], present[m.name] = true, true
        for kind, t in pairs(into) do t[m.name] = lookup(kind, key, m.name) or nil end
    end
    for kind, t in pairs(into) do
        for _, v in ipairs({ state, trial }) do
            for key in pairs(v[kind]) do
                if not present[key] then t[key] = lookup(kind, key, nil) or nil end
            end
            for port in pairs(v.port[kind]) do
                if not present[port] and t[port] == nil then t[port] = lookup(kind, nil, port) or nil end
            end
        end
    end
    for k, v in pairs(scales) do scales[k] = tonumber(v) end
    return scales, modes, state.builtin
end

return M
