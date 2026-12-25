-- The user's own commands (~/.local/bin, where link.sh puts nightdrive, and ~/bin) in the session's PATH, for every
-- program started here and, through Hyprland's own import, the user's systemd. On Fedora only ~/.bashrc adds them, which
-- no login reads: with the login screen or autologin the apps had them only when opened from a terminal, and
-- a Tasks run started from the window didn't find `nightdrive` (#5984). Set here as every way in ends up in this file.
-- First and in this order, as ~/.bashrc has them: it then adds nothing in a terminal. A reload adds nothing either.
local HOME = os.getenv("HOME")
local dirs = { HOME .. "/.local/bin", HOME .. "/bin" }
local own = { [dirs[1]] = true, [dirs[2]] = true }
for dir in (os.getenv("PATH") or "/usr/local/bin:/usr/bin"):gmatch("[^:]+") do
    if not own[dir] then table.insert(dirs, dir) end
end
hl.env("PATH", table.concat(dirs, ":"))
