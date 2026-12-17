-- `Hyprland --verify-config` makes no timers (#3722). Hyprland 0.56–0.57 (and main as of 2026-12-01) segfaults as verify
-- mode exits whenever the config made one: CConfigManager::cleanTimers() removes each timer from the event loop
-- manager, which verify mode never creates (hl.timer itself checks for it, cleanTimers doesn't; upstream #16591, closed
-- unfixed). The result is printed before the crash, but every `nightdrive sandbox check` left a 2 MB coredump behind.
-- Verify mode runs no timer anyway, so hl.timer becomes a stub there that keeps none. Hyprland sets nothing a config can
-- read for it, and the environment may be a running session's, so the command line tells. Required first in
-- hyprland.lua, before any part makes its timer.
local f = io.open("/proc/self/cmdline", "rb")
local cmdline = f and f:read("a") or ""
if f then f:close() end
-- each argument ends in a NUL, and the program's name comes first
if not cmdline:find("\0--verify-config\0", 1, true) then return end

-- A timer's methods (set_enabled, set_timeout …) do nothing on it, as no callback ever runs.
local stub = setmetatable({}, { __index = function () return function () end end })
hl.timer = function () return stub end
