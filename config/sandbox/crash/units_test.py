#!/usr/bin/env python3
"""`check.py --test config/sandbox/crash/units_test.py`: what can be told of the services without running them (the
crash test itself needs a container: `nightdrive sandbox crash`). Every one that runs all the time has a Restart=, and
every oneshot has something that runs it again."""
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
import probes  # noqa: E402
import units  # noqa: E402

# Oneshots without a timer: what starts each
CALLED = {"nightdrive-unit-failed@.service": "OnFailure= of the others"}


class UnitsTest(unittest.TestCase):
    def test_every_service_starts_again(self):
        for u in units.services(REPO):
            with self.subTest(u.file):
                self.assertIn(u.restart, ("on-failure", "always"), "a crash leaves it down: Restart=on-failure")
                # systemd gives up after 5 starts in 10 s: with no wait between them a short trouble ends the service
                self.assertGreaterEqual(u.delay, 1, "RestartSec= of a second or more")

    def test_every_oneshot_has_a_timer(self):
        for u in units.found(REPO):
            if u.type == "oneshot" and u.file not in CALLED:
                with self.subTest(u.file):
                    self.assertTrue(u.path.with_suffix(".timer").exists())

    def test_the_lists_name_real_units(self):
        files = {u.file for u in units.services(REPO)}
        self.assertEqual(set(units.STAND_IN) - files, set())
        self.assertEqual(set(probes.probes()) - files, set())
        self.assertEqual(set(probes.probes()) & set(units.STAND_IN), set(), "a stand-in has no state to probe")

    def test_found_all(self):
        """No unit file elsewhere that the two globs miss."""
        there = {p.name for p in REPO.glob("*/**/*.service")
                 if re.search(r"^ExecStart=", p.read_text(encoding="utf-8"), re.M)}
        self.assertEqual(there, {u.file for u in units.found(REPO)})

    def test_reads_a_unit(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "nightdrive-x@.service"
            f.write_text("[Service]\nExecStart=x\nRestart=always\nRestartSec=500ms\n")
            u = units.Unit(f)
        self.assertEqual((u.name, u.short, u.type, u.restart, u.delay),
                         ("nightdrive-x@crashtest.service", "x@", "simple", "always", 0.5))

    def test_a_pid_of_none_is_never_killed(self):
        # os.kill(0) is the caller's own process group
        self.assertFalse(units.kill(0))
        self.assertEqual(units.main_pid({"ActiveState": "activating", "SubState": "auto-restart", "MainPID": "0"}), 0)


if __name__ == "__main__":
    unittest.main()
