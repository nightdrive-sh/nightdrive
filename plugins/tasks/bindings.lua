-- Tasks' key (plugins/README.md › Keys): its window, started if it isn't running, or brought forward. Hyper T was
-- Teams' until #4049; Teams now has no default key (Settings › Apps › App shortcuts gives it one).
local p = ...
hl.bind("MOD3 + T", hl.dsp.exec_cmd(p.dir .. "/bin/tasks"))
-- Hyper Space: New task (NewTaskDialog.qml), a window of its own for a new task, from any window (#4057, #4088), as
-- ⌘Space opens the launcher. Pressed again, it closes, or comes forward when another window has the keyboard (#4104). Not an app key, so App shortcuts leave it be (bindings.lua's
-- MOD3 + a letter only)
hl.bind("MOD3 + SPACE", hl.dsp.exec_cmd("qs ipc call newTask toggle"))
