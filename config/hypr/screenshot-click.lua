-- The right button while a region is picked for a screenshot (⌘⇧S): the whole display the pointer is on (#5039).
-- slurp, which draws the selection, takes every mouse button as the same one, so the right one is bound here, only for
-- as long as slurp's layer is open: Hyprland sees the layer go however slurp ends, a crash too, and the button is the
-- apps' again. The click ends slurp with SIGUSR1, which tells scripts/screenshot-pick what was clicked.
--
-- Only that region: a window's pick and the OCR's region run slurp too, and other programs may. Ours has MARK, the
-- first word of its output format (REGION_FORMAT in screenshot-pick), in its command line.

local NAMESPACE = "selection"   -- slurp's layers, one on each display
local MARK = "screenshot-region"
local RIGHT = "mouse:273"       -- a two-finger click or tap too

local open = {}    -- the addresses of our slurp's layers
local bind = nil

local function ours(pid)
    local f = io.open("/proc/" .. pid .. "/cmdline", "rb")
    if not f then return false end
    local cmd = f:read("a") or ""
    f:close()
    return cmd:find(MARK, 1, true) ~= nil
end

hl.on("layer.opened", function (l)
    if not l or l.namespace ~= NAMESPACE then return end
    local pid = math.floor(tonumber(l.pid) or 0)
    if pid <= 0 or not ours(pid) then return end
    open[l.address] = true
    if bind then return end
    -- ignore_mods: ⌘⇧ may still be down from the key that started it
    bind = hl.bind(RIGHT, hl.dsp.exec_cmd("kill -USR1 " .. pid), { ignore_mods = true })
end)

hl.on("layer.closed", function (l)
    if not l or not open[l.address] then return end
    open[l.address] = nil
    if next(open) == nil and bind then
        bind:remove()
        bind = nil
    end
end)
