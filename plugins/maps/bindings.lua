-- Maps' key (plugins/README.md › Keys): its window, started if it isn't running, or brought forward. O for
-- OpenStreetMap: M is Mail's and Music's
local p = ...
hl.bind("MOD3 + O", hl.dsp.exec_cmd(p.dir .. "/bin/maps"))
