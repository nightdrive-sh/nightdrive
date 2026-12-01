-- Tasks' key (plugins/README.md › Keys): its window, started if it isn't running, or brought forward. Hyper T was
-- Teams' until #4049; Teams now has no default key (Settings › Apps › App shortcuts gives it one).
local p = ...
hl.bind("MOD3 + T", hl.dsp.exec_cmd(p.dir .. "/bin/tasks"))
