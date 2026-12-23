-- Which test window (`nightdrive testwin`) a process belongs to, for agent-windows.lua and test-layers.lua.
--
-- testwin's program has NIGHTDRIVE_TESTWIN=<the window's name> in its environment, but Chromium (Brave, Electron too)
-- writes its process title over its environment: /proc/PID/environ then has no variable, and its window opened on the
-- user's desktop instead of the test screen (#5747). So its ancestors are asked too, nearest first. One always has it:
-- testwin starts the program under a process that stays its parent, however it daemonizes (scripts/testwin_proc.py,
-- which looks the same way).

local DEPTH = 64   -- ancestors looked at, at most

local M = {}

local function read(pid, what)
    local f = io.open(string.format("/proc/%d/%s", pid, what), "rb")
    if not f then return "" end
    local text = f:read("a") or ""   -- nil: the process went meanwhile
    f:close()
    return text
end

-- The process's environment, a NUL before each variable ("" when it can't be read)
function M.environ(pid) return "\0" .. read(pid, "environ") end

-- The test window's name, or nil
function M.name(pid)
    pid = tonumber(pid)
    for _ = 1, DEPTH do
        if not pid or pid <= 1 then return nil end
        local name = M.environ(pid):match("\0NIGHTDRIVE_TESTWIN=([^\0]+)")
        if name then return name end
        -- "PID (name) S PPID …": the name may hold spaces and parentheses, so from the last one
        pid = tonumber(read(pid, "stat"):match("^.*%) %S (%d+)"))
    end
    return nil
end

return M
