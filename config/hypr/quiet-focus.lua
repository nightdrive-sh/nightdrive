-- Focus given back without moving the pointer (#4076).
--
-- Hyprland's focus dispatcher warps the pointer to the middle of the window it focuses, unless cursor.no_warps is on.
-- That is right for a key or a click that asks for a window, but not for a focus that only undoes one the user didn't
-- ask for: a window an agent opened taking the keyboard (agent-windows.lua), a session's tab added to a project
-- manager's group (pm-space.lua). There the pointer jumped to the middle of whatever window the user was in (most
-- often Tasks, watching its runs), while their hand was on the mouse elsewhere. So no_warps is on for that one
-- dispatch only, and back to the user's own value after it: everything else warps as before.

return function (target)
    local was = hl.get_config("cursor.no_warps")
    if was == true then
        hl.dispatch(hl.dsp.focus(target))
        return
    end
    hl.config({ cursor = { no_warps = true } })
    local ok, err = pcall(hl.dispatch, hl.dsp.focus(target))
    hl.config({ cursor = { no_warps = false } })
    if not ok then error(err) end
end
