#!/usr/bin/env python3
"""The session's programs in nightdrive doctor (#5947): `.github/ci/check.py --test config/doctor/check_daemons_test.py`,
with systemctl's answer made up and a runtime dir of its own."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_daemons  # noqa: E402
from found import Skip  # noqa: E402


class Daemons(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = os.path.join(tmp.name, "nightdrive/daemons")
        self.units = {}
        for p in (mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": tmp.name, "HYPRLAND_INSTANCE_SIGNATURE": "now"}),
                  mock.patch.object(check_daemons, "run", self.run_),
                  mock.patch.object(check_daemons.watch, "last_error", lambda u: "boom")):
            p.start()
            self.addCleanup(p.stop)

    def run_(self, cmd, **_):
        blocks = []
        for unit in cmd[cmd.index("--") + 1:]:
            sub = self.units.get(unit)
            active = {"running": "active", "auto-restart": "activating"}.get(sub, "inactive")
            blocks.append(f"Id={unit}\nLoadState={'loaded' if sub else 'not-found'}\nActiveState={active}\nSubState={sub or 'dead'}")
        return 0, "\n\n".join(blocks) + "\n", ""

    def add(self, name, sub, session="now"):
        os.makedirs(self.folder, exist_ok=True)
        with open(os.path.join(self.folder, name), "w") as f:
            f.write(session + "\n")
        if sub:
            self.units[f"nightdrive-daemon-{name}.service"] = sub

    def test_all_there(self):
        self.add("lid", "running")
        self.add("vm-display", None, session="now\nended")
        self.add("gone-with-its-session", None, session="yesterday's")
        self.assertEqual(check_daemons.check(), ([], "1 running, each started again if it dies (1 more had nothing to do here)"))

    def test_one_missing_and_one_in_a_loop(self):
        self.add("idle", None)
        self.add("lid", "auto-restart")
        self.add("swaybg", None)
        found = check_daemons.check()[0]
        self.assertEqual([(f.level, f.title) for f in found],
                         [("error", "idle isn't running"), ("error", "lid keeps failing and restarting"),
                          ("error", "swaybg isn't running")])
        self.assertEqual(found[0].command, "hyprctl eval 'NightdriveDaemon(\"idle\")'")
        self.assertEqual(found[1].detail, "boom")
        self.assertTrue(found[2].command.endswith("/wallpaper restore"), found[2].command)

    def test_started_again_after_it_ended(self):
        self.add("easyeffects", "running", session="now\nended")
        self.assertIn("1 running", check_daemons.check()[1])

    def test_a_session_from_before(self):
        with self.assertRaises(Skip):
            check_daemons.check()


if __name__ == "__main__":
    unittest.main()
