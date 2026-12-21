#!/usr/bin/env python3
"""⌘Tab's pick (workspace-cycle.lua, #5647): the next / previous numbered workspace the user can see, from a made-up
list as hl.get_workspaces() gives it. A test screen's workspace (named, no number, on HEADLESS-AGENT-…), a special one
(the drawer, special:bg) and a numbered one that strayed onto a test screen are skipped; a virtual display the user
looks at (HEADLESS-IPAD) is not. Hyprland's "e+1" went from 2 to the test screen first, and only then to 1."""

import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))

# The module from this checkout, Hyprland's list as JSON in arg[1] (null for a workspace without a number), the
# current workspace and the step after it; prints the pick or "nil"
STAND_IN = """
package.path = arg[0] .. "/?.lua;" .. package.path
local function decode(s)   -- the list below is flat: {id, name, screen, special} per workspace
    local list = {}
    for id, name, screen, special in s:gmatch("([%-%w]+),([^,]+),([^,]+),(%a+);") do
        table.insert(list, { id = tonumber(id), name = name, monitor = { name = screen }, special = special == "true" })
    end
    return list
end
local pick = require("workspace-cycle").pick(decode(arg[1]), tonumber(arg[2]), tonumber(arg[3]))
print(pick == nil and "nil" or pick)
"""

# The desk as Jari had it (#5647): Tasks on 1, Reader on 2, the background apps' special:bg, and a test window's
# Reader on the test screen's own named workspace
DESK = [
    (1, "1", "eDP-1", False),
    (None, "special:bg", "eDP-1", True),
    (2, "2", "eDP-1", False),
    (None, "HEADLESS-AGENT-X100", "HEADLESS-AGENT-X100", False),
]


@unittest.skipUnless(shutil.which("lua"), "needs lua")
class WorkspaceCycle(unittest.TestCase):
    def pick(self, workspaces, current, step=1):
        flat = "".join(f"{'nil' if i is None else i},{n},{m},{str(s).lower()};" for i, n, m, s in workspaces)
        args = "arg = { [0] = %s }\n" % ", ".join(json.dumps(a) for a in (HERE, flat, str(current), str(step)))
        p = subprocess.run(["lua", "-e", args + STAND_IN], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = p.stdout.strip()
        return None if out == "nil" else int(out)

    def test_from_2_goes_round_to_1_past_the_test_screen(self):
        self.assertEqual(self.pick(DESK, 2), 1)
        self.assertEqual(self.pick(DESK, 1), 2)

    def test_back_skips_them_too(self):
        self.assertEqual(self.pick(DESK, 1, -1), 2)
        self.assertEqual(self.pick(DESK, 2, -1), 1)

    def test_a_numbered_workspace_on_a_test_screen_is_skipped(self):
        stray = DESK + [(3, "3", "HEADLESS-AGENT-X200", False)]
        self.assertEqual(self.pick(stray, 2), 1)

    def test_a_virtual_display_and_the_side_workspace_count(self):
        desk = DESK + [(5, "5", "HEADLESS-IPAD", False), (11, "11", "DP-2", False)]
        self.assertEqual(self.pick(desk, 2), 5)
        self.assertEqual(self.pick(desk, 5), 11)
        self.assertEqual(self.pick(desk, 11), 1)
        self.assertEqual(self.pick(desk, 1, -1), 11)

    def test_one_workspace_goes_nowhere(self):
        self.assertIsNone(self.pick(DESK[:2] + DESK[3:], 1))

    def test_from_a_workspace_without_a_number_goes_to_the_first(self):
        self.assertEqual(self.pick(DESK, None), 1)
        self.assertEqual(self.pick(DESK, None, -1), 2)


if __name__ == "__main__":
    unittest.main()
