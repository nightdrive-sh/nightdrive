-- One app per Hyper (MOD3) + letter or digit (and Hyper Enter), whoever binds it. Hyprland runs every binding of a key, so a plugin that
-- came with a key you had bound yourself opened both apps (#4620). Who wins:
--   1. your choice in App shortcuts (launcher › Settings › Apps, scripts/app-keys)
--   2. your own config: local.lua, local.d/*.lua
--   3. the defaults: Nightdrive's (bindings.lua) and the plugins'
-- bindings.lua puts bind() under its hl.bind, and hyprland.lua loads your own files through own(), which also writes
-- their keys down for app-keys: the key list can't know of them otherwise (SHORTCUTS.local.md needs no line for each).
local HOME = os.getenv("HOME")
local OWN = HOME .. "/.cache/nightdrive/own-keys"   -- KEY<TAB>its description (may be empty), or - for one you unbound

local M = { chosen = {} }   -- App shortcuts: KEY -> app.desktop, or - for a key that does nothing
local defaults = {}         -- KEY -> the default's bindings, to take away when your config has the key
local own = {}              -- KEY -> OWN's text
local loading_own = false

-- The shared settings' app-keys.json, as this machine has it (ndsettings.py: its own values over the shared ones, the
-- files from before moved in). Its output is one key a line, as ndsettings writes it: a pattern, as Lua here has no
-- JSON parser
local f = io.popen and io.popen("python3 -I " .. HOME .. "/.config/hypr/scripts/ndsettings.py get app-keys 2>/dev/null")
if f then
    for line in f:lines() do
        local key, app = line:match('^%s*"(%w)":%s*"([%w%._-]+)",?$')
        if key then M.chosen[key:upper()] = app end
    end
    f:close()
end

-- Hyper + a letter or digit, or Hyper Enter: a default terminal (bindings.lua) that your own line, one in another
-- folder say, replaces rather than opens beside it (#5271). App shortcuts only offer letters and digits, and app-keys
-- reads only those from OWN, so RETURN's line there is left alone
local function hyper(keys)
    local key = type(keys) == "string" and keys:upper():match("^%s*MOD3%s*%+%s*(%w+)%s*$")
    return key and (#key == 1 or key == "RETURN") and key or nil
end

local function drop_default(key)
    for _, b in ipairs(defaults[key] or {}) do b:remove() end
    defaults[key] = nil
end

-- hl.bind, given as `bind`, for every binding but the chosen apps' own
function M.bind(bind, keys, action, opts)
    local key = hyper(keys)
    if not key then return bind(keys, action, opts) end
    -- Written down even when a choice wins: it is what the key goes back to
    local function note()
        local text = opts and (opts.description or opts.desc) or ""
        if text ~= "" or not own[key] or own[key] == "-" then own[key] = text:gsub("%s+", " ") end
    end
    if M.chosen[key] then
        if loading_own then note() end
        return
    end
    local b = bind(keys, action, opts)
    if b and b.submap == "" then   -- a submap's key is another key: both stay
        if loading_own then
            -- Only the defaults go: your own file may bind a key twice (its press and its release)
            drop_default(key)
            note()
        else
            defaults[key] = defaults[key] or {}
            table.insert(defaults[key], b)
        end
    end
    return b
end

-- hl.unbind in your own files: a default you take away is gone from the key list too, and a choice in App shortcuts
-- stays (an unbind before your own bind was how to replace a default before this)
local unbind = hl.unbind
hl.unbind = function (keys, ...)
    local key = loading_own and hyper(keys)
    if key then
        own[key] = "-"
        if M.chosen[key] then return end
        drop_default(key)
    end
    return unbind(keys, ...)
end

-- Runs load(), which loads your own files. Their keys are written down even when one of them fails, as those bound
-- before the error work.
function M.own(load)
    loading_own = true
    local ok, err = pcall(load)
    loading_own = false
    local w = io.open(OWN .. ".tmp", "w")
    if w then
        for key, text in pairs(own) do w:write(key, "\t", text, "\n") end
        w:close()
        os.rename(OWN .. ".tmp", OWN)
    end
    if not ok then error(err, 0) end
end

return M
