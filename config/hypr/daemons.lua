-- The programs that run as long as the session does, each under systemd's supervision (scripts/daemon): one that dies is
-- back in a second, not at the next login (#5947). autostart.lua names the core's, a plugin's hyprland.lua its own
-- (p.daemon), when the config loads; start_all, at the start of the session, starts them in that order.
--   add(name, cmd, opts)   opts.apps: it opens the user's programs, which a restart of it leaves alone
--                          opts.before: a command that has to have run before its first start
-- A program that does one thing and ends isn't one: that is a plain hl.exec_cmd (or p.start).

local SCRIPT = os.getenv("HOME") .. "/.config/hypr/scripts/daemon"
local daemons = { list = {} }
local by_name = {}

local function quoted(text) return "'" .. text:gsub("'", "'\\''") .. "'" end

function daemons.command(d, mode)
    return SCRIPT .. " " .. mode .. " " .. d.name .. (d.apps and " --apps" or "") .. " -- " .. d.cmd
end

function daemons.add(name, cmd, opts)
    -- Two of one name would each stop the other's
    if by_name[name] then error("two daemons named " .. name) end
    local d = { name = name, cmd = cmd, apps = opts and opts.apps, before = opts and opts.before }
    by_name[name] = d
    table.insert(daemons.list, d)
end

function daemons.start_all()
    for _, d in ipairs(daemons.list) do
        local cmd = daemons.command(d, "start")
        if d.before then cmd = "sh -c " .. quoted(d.before .. "; exec " .. cmd) end
        hl.exec_cmd(cmd)
    end
end

-- One by its name, for the scripts that start theirs again (`hyprctl eval 'NightdriveDaemon("dictate")'`): from here it
-- gets the session's environment, not that of whoever asks. mode: "restart" (the default) or "start", which leaves one
-- that runs alone
function NightdriveDaemon(name, mode)
    local d = by_name[name]
    if not d then error("no daemon named " .. tostring(name)) end
    hl.exec_cmd(daemons.command(d, mode or "restart"))
end

return daemons
