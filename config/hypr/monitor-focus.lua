-- ⌘ + an arrow at a screen's edge goes on to a window on the screen beside it (#4193).
--
-- Hyprland's own fallback (binds.window_direction_monitor_fallback) went to the next screen whether it had a window or
-- not, so a press could land in an empty space, which was confusing (#3730 turned it off). Now ⌘ + an arrow first moves
-- within the space as before; only when that finds no window does it look at the screen touching this one on that side,
-- and focus the window on its shown workspace nearest to where the keyboard was. With no window there, nothing moves.
-- The drawer (a special workspace) is never a target, nor a session's test screen (test-display.lua), which is far off
-- and so never touches the desk.

-- Without this Hyprland, finding no window that way, focused "the next available" one in the space: at the left edge
-- ⌘← went to the window on the right. Now it stays, and the screen beside is looked at instead.
hl.config({ general = { no_focus_fallback = true } })

local TOUCH = 64   -- px (layout): screens arranged by hand may leave a small gap or overlap at the edge they share

local function xy(t) return t.x or t[1], t.y or t[2] end

-- A screen's box in layout coordinates: its position, and its size in logical pixels (scaled, turned)
local function box(m)
    local w, h = m.width / m.scale, m.height / m.scale
    if m.transform and m.transform % 2 == 1 then w, h = h, w end
    return { x = m.x, y = m.y, w = w, h = h }
end

local function overlap(a0, a1, b0, b1) return math.min(a1, b1) - math.max(a0, b0) end

-- The screen touching `from` on side `dir`, the one sharing most of that edge; the pointer's line (px, py) decides
-- between two that share as much
local function neighbour(from, dir, px, py)
    local f = box(from)
    local best, bestScore
    for _, m in ipairs(hl.get_monitors() or {}) do
        if m.id ~= from.id and not m.disabled then
            local b = box(m)
            local gap, shared, along
            if dir == "left" then
                gap, shared, along = f.x - (b.x + b.w), overlap(f.y, f.y + f.h, b.y, b.y + b.h), py
            elseif dir == "right" then
                gap, shared, along = b.x - (f.x + f.w), overlap(f.y, f.y + f.h, b.y, b.y + b.h), py
            elseif dir == "up" then
                gap, shared, along = f.y - (b.y + b.h), overlap(f.x, f.x + f.w, b.x, b.x + b.w), px
            else
                gap, shared, along = b.y - (f.y + f.h), overlap(f.x, f.x + f.w, b.x, b.x + b.w), px
            end
            if math.abs(gap) <= TOUCH and shared > 0 then
                local lo = (dir == "left" or dir == "right") and b.y or b.x
                local hi = lo + ((dir == "left" or dir == "right") and b.h or b.w)
                local score = shared + ((along >= lo and along < hi) and 1e6 or 0)
                if not bestScore or score > bestScore then best, bestScore = m, score end
            end
        end
    end
    return best
end

-- The window on `m`'s shown workspace nearest to (px, py): the distance to its nearest point, so a window along the
-- shared edge wins over one further in. Hidden tabs of a group and unmapped windows aren't candidates.
local function nearest(m, px, py)
    local ws = m.active_workspace
    if not ws or not ws.id or ws.id < 0 then return nil end
    local best, bestD
    for _, w in ipairs(hl.get_workspace_windows(ws.id) or {}) do
        if w.mapped and not w.hidden then
            local x, y = xy(w.at)
            local sw, sh = xy(w.size)
            local dx = math.max(x - px, 0, px - (x + sw))
            local dy = math.max(y - py, 0, py - (y + sh))
            local d = dx * dx + dy * dy
            if not bestD or d < bestD then best, bestD = w, d end
        end
    end
    return best
end

-- Global, so a test can call it with hyprctl eval (monitor_focus_test.py)
function NIGHTDRIVE_FOCUS(dir)
    local before = hl.get_active_window()
    hl.dispatch(hl.dsp.focus({ direction = dir }))
    local after = hl.get_active_window()
    if before and after and after.address ~= before.address then return end   -- found one in the space
    if not before and after then return end
    -- In the drawer the arrows stay there: it lies over the screen, and leaving it for the screen beside is a surprise
    if before and before.workspace and before.workspace.name and before.workspace.name:sub(1, 8) == "special:" then return end
    local from = before and before.monitor or hl.get_active_monitor()
    if not from then return end
    local px, py
    if before then
        local x, y = xy(before.at)
        local sw, sh = xy(before.size)
        px, py = x + sw / 2, y + sh / 2
    else
        local b = box(from)
        px, py = b.x + b.w / 2, b.y + b.h / 2
    end
    local m = neighbour(from, dir, px, py)
    local w = m and nearest(m, px, py)
    if w then hl.dispatch(hl.dsp.focus({ window = "address:" .. w.address })) end
end
