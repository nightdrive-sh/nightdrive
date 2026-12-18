-- The screens: their scales, refresh rates and places (Settings › Display), the lid with an external display, and
-- which workspaces each screen has. Run at each load from hyprland.lua, with the machine's values from its top:
-- require("display")({ scale = MONITOR_SCALE, builtin = BUILTIN_DISPLAY }).

local HOME = os.getenv("HOME")

-- No auto HDR: by default Hyprland switches a screen whose EDID says HDR into HDR (PQ, BT.2020) while a fullscreen
-- window's surface is HDR (YouTube in Brave). Nightdrive sets no screen to 10-bit or HDR, and a driver without
-- HDR_OUTPUT_METADATA (Asahi's) can't tell the screen, which then shows the PQ signal as SDR: washed-out colours and
-- "wide color gamut is enabled but the display is not in 10-bit mode" (#4217). A machine with working HDR sets it back
-- in local.lua: hl.config({ render = { cm_auto_hdr = 1 } }).
hl.config({ render = { cm_auto_hdr = 0 } })

-- Where the screens are and which is the main one, as the Displays window saves it: the main display is the first
-- external one below, with workspaces 1–9
local Arrangement = require("arrangement")

-- A virtual screen (hyprctl output create headless: a phone or a tablet showing it over VNC) is not an external display:
-- it takes neither workspaces 1–9 from the laptop's own screen nor the place beside it
local function isVirtual(m) return m.name:match("^HEADLESS%-") ~= nil end

-- Chosen in the launcher (Settings › Display, hypr/scripts/display): "<output> <scale>" per line, "mode <output>
-- <width>x<height>@<hz>" for a refresh rate other than the display's preferred one (a TV's is often 60 Hz though it does
-- 120), and "builtin <side>" for where the laptop's own screen is next to the external one. A named output's rule wins
-- over the "" rule below and those in local.lua.
local scales, modes, builtinSide = {}, {}, nil
local state = io.open(HOME .. "/.local/state/nightdrive/display")
if state then
    for line in state:lines() do
        local output, scale = line:match("^(%S+)%s+([%d.]+)$")
        if output then scales[output] = tonumber(scale) end
        local mo, mode = line:match("^mode%s+(%S+)%s+(%S+)$")
        if mo then modes[mo] = mode end
        builtinSide = line:match("^builtin%s+(%a+)$") or builtinSide
    end
    state:close()
end
-- A scale or resolution on trial (display … --keep): Claude's change while the card asks whether to keep it, over the
-- saved one. It is in the runtime dir, which a restart empties, so a hard restart on a black screen comes back with the
-- saved value; Keep saves it (#1887). "auto" there is the default again.
local trial = io.open((os.getenv("XDG_RUNTIME_DIR") or "/tmp") .. "/nightdrive/display-trial")
if trial then
    for line in trial:lines() do
        local mo, mode = line:match("^mode%s+(%S+)%s+(%S+)$")
        if mo then
            modes[mo] = mode ~= "auto" and mode or nil
        else
            local output, scale = line:match("^(%S+)%s+(%S+)$")
            if output then scales[output] = tonumber(scale) end
        end
    end
    trial:close()
end

-- Lid closed with an external display (logind: docked, so it doesn't suspend): the built-in screen is turned off, so the
-- windows, workspaces and the pointer move to the external one instead of staying under the lid. scripts/lid follows
-- logind's LidClosed and reloads the config, which reads the state again.
local function login1(prop)
    local p = io.popen("busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager "
                       .. prop .. " 2>/dev/null")
    if not p then return false end
    local out = p:read("*a") or ""
    p:close()
    return out:match("true") ~= nil
end

-- The first parse comes before Hyprland has its screens, so then they are read from the kernel's connectors: each screen
-- has to come up on its own workspace at once. Without rules a laptop with an external display came up with 1 on its
-- own screen and 2 on the external one, and moving 1 over afterwards left the external one showing 2.
-- Only on the DRM backend: a nested Hyprland (the sandbox, in KWin) has WAYLAND_DISPLAY from its host already, and the
-- connectors it would see are the host's, not its own window.
local function connectedScreens()
    local list = {}
    if os.getenv("WAYLAND_DISPLAY") then return list end
    local p = io.popen("grep -lx connected /sys/class/drm/card*-*/status 2>/dev/null")
    if not p then return list end
    for path in p:lines() do
        local name = path:match("/card%d+%-(.+)/status$")
        if name then list[#list + 1] = { name = name } end
    end
    p:close()
    return list
end

return function(machine)
    local MONITOR_SCALE, BUILTIN_DISPLAY = machine.scale, machine.builtin

    hl.monitor({
        output   = "",
        mode     = "preferred",
        position = "auto",
        scale    = MONITOR_SCALE,
    })
    -- A screen's size in layout pixels (after the scale it is about to get)
    local function size(m)
        local s = scales[m.name] or m.scale
        local w, h = math.floor(m.width / s + 0.5), math.floor(m.height / s + 0.5)
        if m.transform % 2 == 1 then return h, w end   -- turned 90° or 270°
        return w, h
    end
    -- The lid: as scripts/lid last saw it, and logind's before it has started. Closed with an external display, the
    -- laptop's screen is turned off below.
    local lidClosed
    local lid = io.open((os.getenv("XDG_RUNTIME_DIR") or "") .. "/nightdrive-lid")
    if lid then lidClosed = lid:read("*l") == "closed"; lid:close() else lidClosed = login1("LidClosed") end
    local lidOff = lidClosed and login1("Docked")
    -- The arrangement's places for the screens there now: with one of them gone, the rest brought together (#4883)
    Arrangement.resolve(hl.get_monitors(), size, lidOff and { [BUILTIN_DISPLAY] = true } or {})
    -- The arrangement from the Displays window (arrangement.lua, scripts/arrange) first: each desk screen it places is
    -- where it says. Without it, the side: the external screen at 0,0 and the laptop's centred along its edge, in layout
    -- pixels (after the scale), so the pointer crosses where the screens really meet. Without one, or alone, Hyprland
    -- places them itself (auto: side by side).
    local positions = {}
    for _, m in ipairs(hl.get_monitors()) do
        local at = not isVirtual(m) and Arrangement.position(m)
        if at then positions[m.name] = { m = m, pos = at } end
    end
    do
        local builtin, ext
        for _, m in ipairs(Arrangement.ordered(hl.get_monitors())) do
            if m.name == BUILTIN_DISPLAY then builtin = m elseif not ext and not isVirtual(m) then ext = m end
        end
        if builtinSide and builtin and ext and next(positions) == nil then
            local ew, eh = size(ext)
            local bw, bh = size(builtin)
            local at = ({ left  = { -bw, (eh - bh) // 2 }, right = { ew, (eh - bh) // 2 },
                          above = { (ew - bw) // 2, -bh }, below = { (ew - bw) // 2, eh } })[builtinSide]
            if at then
                positions[ext.name] = { m = ext, pos = "0x0" }
                positions[builtin.name] = { m = builtin, pos = at[1] .. "x" .. at[2] }
            end
        end
        -- Otherwise side by side from 0,0, in Hyprland's order, as auto does, but written out: auto places a screen past
        -- all the others, a virtual one too (virtual-display.lua), and the laptop's screen would move behind an iPhone set
        -- to its right, leaving an iPad on its left unreachable
        if next(positions) == nil then
            local x = 0
            for _, m in ipairs(hl.get_monitors()) do
                if not isVirtual(m) and not m.disabled then
                    local s = scales[m.name] or m.scale
                    positions[m.name] = { m = m, pos = x .. "x0" }
                    x = x + math.floor((m.transform % 2 == 1 and m.height or m.width) / s + 0.5)
                end
            end
        end
    end
    -- An output with only a rate keeps the scale it has (MONITOR_SCALE or local.lua's), since its own rule replaces those
    local current = {}
    for _, m in ipairs(hl.get_monitors()) do current[m.name] = m.scale end
    local named = {}
    for output in pairs(scales) do named[output] = true end
    for output in pairs(modes) do named[output] = true end
    for output in pairs(named) do
        if not positions[output] then
            hl.monitor({ output = output, mode = modes[output] or "preferred", position = "auto",
                         scale = scales[output] or current[output] or "auto" })
        end
    end
    for output, p in pairs(positions) do
        hl.monitor({ output = output, mode = modes[output] or "preferred", position = p.pos, scale = scales[output] or p.m.scale })
    end
    -- In a VM, its screen follows its window (vm-display.lua, scripts/vm-display)
    require("vm-display")(scales, modes)
    if lidOff then hl.monitor({ output = BUILTIN_DISPLAY, disabled = true }) end

    -- Workspaces with an external display (like GNOME's "workspaces on the primary display only"): the laptop's own screen
    -- has one workspace, LAPTOP_WORKSPACE (⌘0, a laptop icon in the bar), and 1–9 are on the external display. Alone, the
    -- laptop's screen has them all, from 1 (an HDMI display that dropped out for a moment at boot left the MacBook on 3).
    -- The rules follow the screens at each reload; NightdriveArrangeWorkspaces moves the workspaces that already exist.
    LAPTOP_WORKSPACE = 10
    -- A second external display: the main one (the Displays window's, arrangement.lua) keeps 1–9, and the other has one
    -- workspace of its own, SIDE_WORKSPACE, as the laptop's screen and a virtual one do: ⌘§, the key left of 1, as it is
    -- usually left of the main one (bindings.lua; a monitor icon in the bar, Bar.qml). Without a rule Hyprland gave it
    -- whatever number was free, 11 or 2, out of reach of the keys. A third one gets none: Hyprland's choice stands.
    SIDE_WORKSPACE = 11
    local function screens()
        local builtin, ext, others = nil, nil, {}
        local list = Arrangement.ordered(hl.get_monitors() or {})
        if #list == 0 then list = connectedScreens() end   -- none in a headless sandbox either: then no rules at all
        for _, m in ipairs(list) do
            -- Under a closed lid the laptop's screen isn't one: it is still listed in the load that turns it off, and
            -- 10's rule on it would send ⌘0 to a workspace nobody can see (#5394)
            if m.name == BUILTIN_DISPLAY then
                if not lidOff then builtin = m end
            elseif not isVirtual(m) then
                if not ext then ext = m else others[#others + 1] = m.name end
            end
        end
        return builtin, ext, others
    end
    do
        local builtin, ext, others = screens()
        if builtin and ext then
            hl.workspace_rule({ workspace = tostring(LAPTOP_WORKSPACE), monitor = BUILTIN_DISPLAY, default = true })
        elseif ext then
            -- Lid closed: 10 is an ordinary workspace of the main display, as 1–9 are, not one of the side display's
            -- (Hyprland would open it on the focused screen). With the laptop's screen back it goes there, windows and
            -- all (NightdriveArrangeWorkspaces): it is the laptop's again, as ⌘0 says (#5394)
            hl.workspace_rule({ workspace = tostring(LAPTOP_WORKSPACE), monitor = ext.name })
        end
        if ext and (builtin or others[1]) then
            for i = 1, 9 do hl.workspace_rule({ workspace = tostring(i), monitor = ext.name, default = i == 1 }) end
        end
        if ext and others[1] then
            -- Persistent: it is there as the screen comes, so the screen opens on it, not on a new empty one
            hl.workspace_rule({ workspace = tostring(SIDE_WORKSPACE), monitor = others[1], default = true, persistent = true })
        end
        if not (ext and (builtin or others[1])) and (builtin or ext) then
            -- 1 on the one screen there is. Never on a screen that isn't there (a VM's or a desktop's built-in one): 1 was
            -- kept for it and the real screen opened on 2
            hl.workspace_rule({ workspace = "1", monitor = (builtin or ext).name, default = true })
        end
    end
    -- Whether a workspace is a screen's own just now (bindings.lua): 10 with the laptop's screen beside a display, 11
    -- with a second display. ⌘§ does nothing without that display, and ⌘⌥⇧ never renumbers such a workspace away.
    function NightdriveScreenWorkspace(id)
        local builtin, ext, others = screens()
        if id == LAPTOP_WORKSPACE then return builtin ~= nil and ext ~= nil end
        if id == SIDE_WORKSPACE then return ext ~= nil and others[1] ~= nil end
        return false
    end
    -- The second external display's workspace on it and shown there, without the focus (set_workspace), as
    -- NightdriveArrangeVirtual does for a virtual screen. 1–9 that are on it go to the main one, as from the laptop's.
    local function arrangeSide(ext, side)
        for _, w in ipairs(hl.get_workspaces()) do
            if w.id and w.id >= 1 and w.id <= 9 and w.monitor and w.monitor.name == side then   -- a special one has no id
                hl.dispatch(hl.dsp.workspace.move({ workspace = w.id, monitor = ext.name }))
            end
        end
        local sw = hl.get_workspace(SIDE_WORKSPACE)
        if sw and not (sw.monitor and sw.monitor.name == side) then
            hl.dispatch(hl.dsp.workspace.move({ workspace = SIDE_WORKSPACE, monitor = side }))
        end
        -- Moving the workspace that had the focus takes it along: back to the screen under the pointer
        local now, here = hl.get_active_monitor(), hl.get_monitor_at_cursor()
        if now and here and now.name ~= here.name then hl.dispatch(hl.dsp.focus({ monitor = here.name })) end
        local m = hl.get_monitor(side)
        if m and not (m.active_workspace and m.active_workspace.id == SIDE_WORKSPACE) then
            m:set_workspace(tostring(SIDE_WORKSPACE))   -- a selector: Hyprland 0.57 refuses a table here
        end
    end
    function NightdriveArrangeWorkspaces()
        local builtin, ext, others = screens()
        if ext and others[1] then arrangeSide(ext, others[1]) end
        if not (builtin and ext) then return end
        local was = hl.get_active_workspace()
        local shown = builtin.active_workspace and builtin.active_workspace.id
        -- The laptop's workspace on its screen first, so moving the others away leaves no gap there to fill
        local lw = hl.get_workspace(LAPTOP_WORKSPACE)
        if lw and lw.monitor and lw.monitor.name ~= BUILTIN_DISPLAY then
            hl.dispatch(hl.dsp.workspace.move({ workspace = LAPTOP_WORKSPACE, monitor = BUILTIN_DISPLAY }))
        end
        if not (builtin.active_workspace and builtin.active_workspace.id == LAPTOP_WORKSPACE) then
            hl.dispatch(hl.dsp.focus({ workspace = LAPTOP_WORKSPACE }))
        end
        for _, w in ipairs(hl.get_workspaces()) do
            if w.id and w.id >= 1 and w.id <= 9 and w.monitor and w.monitor.name == BUILTIN_DISPLAY then
                hl.dispatch(hl.dsp.workspace.move({ workspace = w.id, monitor = ext.name }))
            end
        end
        -- The external screen shows what the laptop's screen showed (it moved there), else what had the focus. Never an empty
        -- workspace Hyprland opened for the screen as it came, while 1 was bound elsewhere: 1 instead. That left it on 2 when
        -- plugged in at the login screen, and when it dropped out for a moment at boot (then 1, empty, was gone)
        local target = shown and shown >= 1 and shown <= 9 and shown or nil
        if not target and was and was.id >= 1 and was.id <= 9 then target = was.id end
        local showing = target or (ext.active_workspace and ext.active_workspace.id)   -- the focus stays on the laptop's
        local tw = showing and hl.get_workspace(showing)
        if not (tw and tw.windows > 0) then target = 1 end
        if target then hl.dispatch(hl.dsp.focus({ workspace = target })) end
    end
    -- A tablet or a phone over VNC: a screen with a workspace of its own (virtual-display.lua). After the rules above, as
    -- its rules take 9, 8… from the external display.
    require("virtual-display")(positions, scales)   -- the desk's screens' places as just set, which it counts from
    -- A session's test screen (nightdrive testwin): far off, with a workspace of its own (test-display.lua)
    local TestDisplay = require("test-display")
    TestDisplay.apply()
    -- A screen made for another computer's window (nightdrive connect): its size and place (connect-display.lua)
    local ConnectDisplay = require("connect-display")
    ConnectDisplay.apply()
    local function apart(m) return TestDisplay.is(m and m.name) or ConnectDisplay.is(m and m.name) end
    -- The focus back on the desk when it has landed on one of those screens, which nobody sees: when the focused screen
    -- goes (the lid closed turns the built-in one off), Hyprland gives the focus to the first screen in its list, and a
    -- test screen made before the external display was plugged in comes first. Under the lock the password prompt and
    -- the keyboard then went there, and only opening the lid brought them back (#5393). The gone screen's workspaces
    -- went there too: a numbered one there is a stray (a test screen has only its named one), so it comes to the desk
    -- first, or focusing it (scripts/lid focuses the laptop's) would take the focus back out of sight.
    -- The first desk screen there is.
    function NightdriveFocusDesk()
        local desk
        for _, m in ipairs(hl.get_monitors()) do
            if m.enabled ~= false and not apart(m) then desk = m; break end
        end
        if not desk then return end
        for _, w in ipairs(hl.get_workspaces()) do
            if w.id and w.id >= 1 and w.monitor and apart(w.monitor) then
                hl.dispatch(hl.dsp.workspace.move({ workspace = w.id, monitor = desk.name }))
            end
        end
        local f = hl.get_active_monitor()
        if f and apart(f) then hl.dispatch(hl.dsp.focus({ monitor = desk.name })) end
    end
    -- A screen that comes or goes: the rules again (reload), then the workspaces. Not for these two: each has its
    -- rules before it comes, and the reload and the arranging moved the desk's focus. The reload waits while the lock is
    -- being replaced (scripts/lid reload): one then left a screen on "lockscreen app died" (#2342, #3363)
    hl.on("monitor.added",   function (m)
        if apart(m) then return end
        hl.exec_cmd(HOME .. "/.config/hypr/scripts/lid reload && hyprctl eval 'NightdriveArrangeWorkspaces(); NightdriveArrangeVirtual()'")
    end)
    hl.on("monitor.removed", function (m)
        if apart(m) then return end
        hl.exec_cmd(HOME .. "/.config/hypr/scripts/lid reload; hyprctl eval 'NightdriveFocusDesk()'")
    end)
end
