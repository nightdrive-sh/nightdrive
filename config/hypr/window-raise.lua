-- A window brought up: the focus, and a floating one over the other floating windows (#6148, #6158).
--
-- Hyprland's focus dispatcher leaves the drawing order as it is, so a floating window asked for by its key, a
-- notification or a session's card got the keyboard under another floating one. A tiled window has nothing to rise over
-- and only gets the focus. Everything that brings a window up goes through here, scripts and QML too:
--
--     hyprctl dispatch 'NIGHTDRIVE_RAISE("address:0x…")'      any window selector: "pid:123" as well
--
-- It returns a dispatcher, as hyprctl dispatch needs one back; in Lua: hl.dispatch(NIGHTDRIVE_RAISE(win)). A window that
-- isn't there gets the plain focus, whose error the caller sees as before. Not for a focus that only undoes another
-- (quiet-focus.lua) or follows the arrows or the pointer: those leave the order alone. window_raise_test.py holds the
-- rest to this.
function NIGHTDRIVE_RAISE(win)
    local focus = hl.dsp.focus({ window = win })
    local ok, w = pcall(hl.get_window, win)
    if not (ok and w and w.floating) then return focus end
    hl.dispatch(focus)
    return hl.dsp.window.alter_zorder({ mode = "top", window = win })
end
