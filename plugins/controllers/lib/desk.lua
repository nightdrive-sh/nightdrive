-- What a controller asks of Hyprland, run in it at the press (hyprctl eval, presses.py): nothing of this is loaded otherwise.
local M = {}

-- A group's tab by its place in the group, any other window 0
local function tab(w)
    for i, m in ipairs(w.group and w.group.members or {}) do
        if m.address == w.address then return i end
    end
    return 0
end

-- The workspace's windows as they are on the screen, from the left and then down, a group's tabs in their order; floating
-- ones last. So a step goes to the window beside, not to the one used before
function M.order(windows)
    local list = {}
    for _, w in ipairs(windows or {}) do
        if w.mapped then table.insert(list, { w = w, tab = tab(w) }) end
    end
    table.sort(list, function (a, b)
        if a.w.floating ~= b.w.floating then return not a.w.floating end
        if a.w.at.x ~= b.w.at.x then return a.w.at.x < b.w.at.x end
        if a.w.at.y ~= b.w.at.y then return a.w.at.y < b.w.at.y end
        if a.tab ~= b.tab then return a.tab < b.tab end
        return a.w.address < b.w.address
    end)
    return list
end

-- The next (1) or previous (-1) window of the workspace, round to the first after the last
function M.window(step)
    local ws = hl.get_active_special_workspace() or hl.get_active_workspace()
    local active, list = hl.get_active_window(), ws and M.order(hl.get_workspace_windows(ws.id)) or {}
    if #list == 0 then return end
    local at = step > 0 and 0 or 1
    for i, o in ipairs(list) do if active and o.w.address == active.address then at = i end end
    local target = list[(at - 1 + step) % #list + 1].w
    if active and target.address == active.address then return end
    hl.dispatch(hl.dsp.focus({ window = "address:" .. target.address }))
    -- Focus alone leaves a floating window under the others
    hl.dispatch(hl.dsp.window.alter_zorder({ mode = "top", window = "address:" .. target.address }))
end

-- The pointer into the window in use, before a stick scrolls: a wheel goes to what is under the pointer
function M.aim()
    local w, p = hl.get_active_window(), hl.get_cursor_pos()
    if not (w and p) then return end
    if p.x >= w.at.x and p.x < w.at.x + w.size.x and p.y >= w.at.y and p.y < w.at.y + w.size.y then return end
    hl.dispatch(hl.dsp.cursor.move({ x = math.floor(w.at.x + w.size.x / 2), y = math.floor(w.at.y + w.size.y / 2) }))
end

return M
