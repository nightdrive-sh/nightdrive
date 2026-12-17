-- The pointer gets out of a VM's window at every edge (#1871). qemu grabs as the pointer comes in (SDL: the pointer
-- confined to the window, the keyboard's shortcuts to the VM) and lets go when it is at the window's first or last
-- pixel. SDL counts those in the screen's own pixels, and Hyprland stops a confined pointer at the last whole logical
-- one: on a screen at scale 2 that is the last but one, so the right and bottom edges never let go. (At scale 1 they
-- do, and the left and top ones always.) So here a pointer pushed against the right or bottom edge is taken over it, to
-- the window or screen there. qemu is first shown it at the very last pixel and lets go by itself (an empty screen
-- takes no keyboard from the VM, whose grab would go on), and the keyboard goes before the pointer, as that ends the
-- confinement at once.
-- Pushed, not resting there (a scrollbar in the VM): the pointer is put a part of a pixel further, where only a push
-- gets it thrown back from. With a button down it stays, as the VM's drag would never see the button come up.
-- Hyprland has no pointer-motion event for Lua, so the pointer is read, and only while qemu's title says it has the grab.
local CLASS   = "^qemu%-system%-"
local GRABBED = "to exit grab$"   -- "QEMU (NAME-0) - Press Ctrl-Alt-G to exit grab"
local POLL_MS = 25
local PUSHES  = 2                 -- this many reads in a row thrown back to the edge: it is being pushed
local OUT_MIN, OUT_MAX, OUT_STEP = 20, 60, 8   -- how far over the edge to look: past the border's resize area and the gap

local poll
local pushes = 0

local function stop()
    if poll then poll:set_enabled(false); poll = nil end
    pushes = 0
    GARAGE_WATCH_BUTTONS(false)
end

local function grabbed(w)
    return w and w.class:match(CLASS) and w.title:match(GRABBED)
end

local function window_at(x, y, but)
    for _, w in ipairs(hl.get_windows()) do
        if w.address ~= but and w.mapped and w.visible and x >= w.at.x and y >= w.at.y
            and x < w.at.x + w.size.x and y < w.at.y + w.size.y then return w end
    end
end

-- Over the edge, dx or dy its direction: the first window there, else another screen. With neither it stays.
local function leave(vm, p, dx, dy, last)
    for out = OUT_MIN, OUT_MAX, OUT_STEP do
        local x = dx > 0 and vm.at.x + vm.size.x + out or p.x
        local y = dy > 0 and vm.at.y + vm.size.y + out or p.y
        local w, m = window_at(x, y, vm.address), hl.get_monitor_at({ x = x, y = y })
        local to = w and { window = "address:" .. w.address }
            or m and m.name ~= vm.monitor.name and { monitor = m.name }
        if to then
            -- Hyprland tells a window of a move only to another whole pixel: back a little, then to the last one
            hl.dispatch(hl.dsp.cursor.move({ x = last.x - 3 * dx, y = last.y - 3 * dy }))
            hl.dispatch(hl.dsp.cursor.move(last))
            hl.dispatch(hl.dsp.focus(to))
            hl.dispatch(hl.dsp.cursor.move({ x = x, y = y }))
            return
        end
    end
end

local function look()
    local vm, p = hl.get_active_window(), hl.get_cursor_pos()
    if not grabbed(vm) then return stop() end
    if not (p and vm.monitor) or vm.monitor.scale <= 1 then return end
    local right, bottom = vm.at.x + vm.size.x, vm.at.y + vm.size.y
    local half = 0.5 / vm.monitor.scale   -- to the middle of the last real pixel
    -- Thrown back, a pointer is at the last logical pixel, or for a moment over the edge: Hyprland skips every other
    -- move of a steady push. In the last real pixel it is where the read before put it, so it rests.
    local function pushed(v, edge) return v >= edge - 1 and not (v >= edge - 2 * half and v < edge) end
    local dx, dy = pushed(p.x, right) and 1 or 0, pushed(p.y, bottom) and 1 or 0
    if dx + dy == 0 or GARAGE_HELD > 0 then pushes = 0; return end
    local last = { x = dx > 0 and right - half or p.x, y = dy > 0 and bottom - half or p.y }
    pushes = pushes + 1
    if pushes >= PUSHES then
        pushes = 0
        leave(vm, p, dx, dy, last)
    else
        hl.dispatch(hl.dsp.cursor.move(last))
    end
end

local function watch()
    if not poll and grabbed(hl.get_active_window()) then
        GARAGE_WATCH_BUTTONS(true)   -- bindings.lua, which runs first
        poll = hl.timer(look, { timeout = POLL_MS, type = "repeat" })
    end
end
hl.on("window.title", watch)
hl.on("window.active", watch)   -- the title may have come first
watch()                         -- a config reload with the pointer in a VM
