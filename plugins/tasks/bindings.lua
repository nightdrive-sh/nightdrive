-- Tasks' key (plugins/README.md › Keys): its window, started if it isn't running, or brought forward. Hyper T was
-- Teams' until #4049; Teams now has no default key (Settings › Apps › App shortcuts gives it one).
local p = ...
hl.bind("MOD3 + T", hl.dsp.exec_cmd(p.dir .. "/bin/tasks"))
-- Hyper ⇧T beside it: the launcher's Tasks (TasksLevels.qml), its field ready for a new task, from any window (#4057).
-- Not an app key, so App shortcuts leave it be (bindings.lua's MOD3 + a letter only)
hl.bind("MOD3 + SHIFT + T", hl.dsp.exec_cmd("qs ipc call launcher openLevel tasks"))
