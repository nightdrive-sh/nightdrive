-- The screen another of one's computers made here for its window (`nightdrive connect`, config/connect/farscreen.py,
-- #5071): a headless output as large as that window, with the workspace it looks at on it while it looks.
--
-- far.py gives the output its rule and looks after its workspaces itself, so it works without this too (an older
-- Nightdrive). This keeps it steady: a rule set with hyprctl eval is gone at the next reload (a theme, a setting saved),
-- and the screen then changed its size back and forth under the viewer. And its coming and going doesn't reload the
-- config or arrange the desk's workspaces (display.lua's monitor.added), as a test screen's doesn't.
--
-- The state is far.py's, one file per look, removed as it ends: ID.screen, "NAME WxH@60 XxY SCALE".

local DIR = (os.getenv("XDG_RUNTIME_DIR") or "/tmp") .. "/nightdrive-connect"
local PREFIX = "HEADLESS-CONNECT-"

local M = {}

function M.is(name) return type(name) == "string" and name:sub(1, #PREFIX) == PREFIX end

function M.apply()
    local p = io.popen("cat '" .. DIR .. "'/*.screen 2>/dev/null")
    if not p then return end
    for line in p:lines() do
        local name, mode, position, scale = line:match("^(%S+)%s+(%d+x%d+@%d+)%s+(%-?%d+x%-?%d+)%s+([%d.]+)$")
        if M.is(name) then
            hl.monitor({ output = name, mode = mode, position = position, scale = tonumber(scale) })
            hl.workspace_rule({ workspace = "name:" .. name, monitor = name, default = true })
        end
    end
    p:close()
end

return M
