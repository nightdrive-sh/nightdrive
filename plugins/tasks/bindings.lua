-- Tasks' key (plugins/README.md › Keys): its window, started if it isn't running, or brought forward. Hyper T was
-- Teams' until #4049; Teams now has no default key (Settings › Apps › App shortcuts gives it one).
local p = ...
hl.bind("MOD3 + T", hl.dsp.exec_cmd(p.dir .. "/bin/tasks"))
-- ⌘⌥Space: New task (NewTaskDialog.qml), a window of its own for a new task, from any window (#4057, #4088), as
-- ⌘Space opens the launcher. Pressed again, it closes, or comes forward when another window has the keyboard (#4104).
-- It was Hyper Space till #5156, which made that Ask Claude's (the core's) and gave its old ⌘⌥Space here
hl.bind(p.mod .. " + ALT + SPACE", hl.dsp.exec_cmd("qs ipc call newTask toggle"))
