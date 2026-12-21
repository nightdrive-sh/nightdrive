-- ⌘Tab / ⌘⇧Tab: the next / previous workspace the user can see, by number, round to the first after the last (#5647).
--
-- This was Hyprland's "e+1", the next open workspace on any screen, and that counts the ones nobody sees: a test
-- screen's (test-display.lua, HEADLESS-AGENT-…, far off the desk with a test window on it) came after 2, so the first
-- ⌘Tab from 2 put the keyboard on a window out of sight and only the second reached 1. Now only numbered workspaces
-- count (a special one, the drawer or special:bg, and a test screen's named one have no number), and none on a test
-- screen. A virtual display the user looks at (HEADLESS-IPAD) and the second display's SIDE_WORKSPACE stay in.

local TestDisplay = require("test-display")

local M = {}

-- The workspace to go to from `current` (a number, or nil on a special or named one), `step` 1 or -1, among
-- `workspaces` as hl.get_workspaces() gives them; nil when there is nowhere else to go. Without Hyprland, for the test.
function M.pick(workspaces, current, step)
    local ids = {}
    for _, w in ipairs(workspaces or {}) do
        local screen = w.monitor and w.monitor.name
        if type(w.id) == "number" and w.id >= 1 and not w.special and not TestDisplay.is(screen) then
            table.insert(ids, w.id)
        end
    end
    table.sort(ids)
    if #ids == 0 then return nil end
    if step > 0 then
        for _, id in ipairs(ids) do if current == nil or id > current then return id end end
        return ids[1] ~= current and ids[1] or nil
    end
    for i = #ids, 1, -1 do if current == nil or ids[i] < current then return ids[i] end end
    return ids[#ids] ~= current and ids[#ids] or nil
end

function M.go(step)
    local ws = hl.get_active_workspace()
    local id = M.pick(hl.get_workspaces(), ws and ws.id, step)
    if id then hl.dispatch(hl.dsp.focus({ workspace = id })) end
end

return M
