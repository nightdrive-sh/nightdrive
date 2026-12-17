-- The right button while a region is picked for a screenshot (⌘⇧S): the whole display the pointer is on (#5039).
-- slurp, which draws the selection, takes every mouse button as the same one, so the right one is bound here, only for
-- as long as slurp's layer is open: Hyprland sees the layer go however slurp ends, a crash too, and the button is the
-- apps' again. The click ends slurp with SIGUSR1, which tells scripts/screenshot-pick what was clicked.
--
-- Shift's press or release is followed by a move of the pointer to where it is. slurp takes Shift as a change to a drag's
-- shape (it makes it square) even with no drag under way, once a window is lit under the pointer: ⌘⇧S's own Shift coming
-- up drew a region from the screen's corner to the pointer, and a click without a move took that. The move lights the
-- window again; in a drag it changes nothing. slurp is stopped (SIGSTOP) for that moment, so it reads the key and the
-- move together: else it drew the wrong region for a frame, now and then. (A bind can't keep Shift from it: Hyprland
-- passes on the release of a key that went down before the bind.)
--
-- Only that region: a window's pick and the OCR's region run slurp too, and other programs may. Ours has MARK, the
-- first word of its output format (REGION_FORMAT in screenshot-pick), in its command line.

local NAMESPACE = "selection"   -- slurp's layers, one on each display
local MARK = "screenshot-region"
local RIGHT = "mouse:273"       -- a two-finger click or tap too

local SHIFT = { [50] = true, [62] = true }   -- the left and right one's key codes
local STOP_S = 0.02             -- the timer's 1 ms, with room for a frame Hyprland is drawing then

local open = {}    -- our slurp's layers: address -> its pid
local bind = nil

local function ours(pid)
    local f = io.open("/proc/" .. pid .. "/cmdline", "rb")
    if not f then return false end
    local cmd = f:read("a") or ""
    f:close()
    return cmd:find(MARK, 1, true) ~= nil
end

-- The key pressed twice before slurp was up leaves two of them: one takes the picture, the other ends with nothing
local function click()
    local taker
    for _, pid in pairs(open) do
        if not taker then
            taker = pid
        elseif pid ~= taker then
            hl.dispatch(hl.dsp.exec_cmd("kill -TERM " .. pid))
        end
    end
    if taker then hl.dispatch(hl.dsp.exec_cmd("kill -USR1 " .. taker)) end
end

hl.on("layer.opened", function (l)
    if not l or l.namespace ~= NAMESPACE then return end
    local pid = math.floor(tonumber(l.pid) or 0)
    if pid <= 0 or not ours(pid) then return end
    open[l.address] = pid
    if bind then return end
    -- ignore_mods: ⌘⇧ may still be down from the key that started it
    bind = hl.bind(RIGHT, click, { ignore_mods = true })
end)

hl.on("input.keyboard.key", function (code)
    if next(open) == nil or not SHIFT[code] then return end
    -- The event comes before slurp is sent the key. The shell that stops slurp also lets it go on, whatever becomes of
    -- the timer (a config reload): a stopped slurp would keep the keyboard
    local pids = {}
    for _, pid in pairs(open) do pids[pid] = true end   -- one layer on each display, one slurp
    for pid in pairs(pids) do
        os.execute(("kill -STOP %d 2>/dev/null; { sleep %s; kill -CONT %d; } >/dev/null 2>&1 &"):format(pid, STOP_S, pid))
    end
    hl.timer(function ()
        local p = next(open) ~= nil and hl.get_cursor_pos()
        if p then hl.dispatch(hl.dsp.cursor.move({ x = p.x, y = p.y })) end
    end, { timeout = 1, type = "oneshot" })
end)

hl.on("layer.closed", function (l)
    if not l or not open[l.address] then return end
    open[l.address] = nil
    if next(open) == nil and bind then
        bind:remove()
        bind = nil
    end
end)
