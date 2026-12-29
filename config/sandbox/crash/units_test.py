#!/usr/bin/env python3
"""`check.py --test config/sandbox/crash/units_test.py`: what can be told of the services without running them (the
crash test itself needs a container: `nightdrive sandbox crash`). Every one that runs all the time has a Restart=, and
every oneshot has something that runs it again."""
import re
import sys
import tempfile
import unittest
from collections import Counter
from unittest import mock
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
import main  # noqa: E402
import probes  # noqa: E402
import session  # noqa: E402
import units  # noqa: E402

# Oneshots without a timer: what starts each
CALLED = {"nightdrive-unit-failed@.service": "OnFailure= of the others"}
# Root's units, which the crash test leaves alone: it kills what the user's own systemd runs (`systemctl --user`). Each
# is named here, not told by a rule, so that a new service in an odd place fails test_found_all until someone decides
SYSTEM = {"config/greeter/nightdrive-disk-login.service": "once at boot, before greetd; a failure locks as before"}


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
        """No unit file elsewhere that the two globs miss, but root's."""
        there = {str(p.relative_to(REPO)) for p in REPO.glob("*/**/*.service")
                 if re.search(r"^ExecStart=", p.read_text(encoding="utf-8"), re.M)}
        self.assertEqual(there - set(SYSTEM), {str(u.path.relative_to(REPO)) for u in units.found(REPO)})
        self.assertEqual(set(SYSTEM) - there, set(), "gone or moved")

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

    def killed(self, after):
        """The report's row of a service with these properties after its kill."""
        unit = next(u for u in units.services(REPO) if u.file == "nightdrive-gamepad.service")
        up = {"ActiveState": "active", "SubState": "running", "MainPID": "10", "NRestarts": "0", "Result": "success"}
        report = main.Report()
        with mock.patch.object(units, "show", side_effect=[{unit.name: up}, {unit.name: {**up, **after}}]), \
                mock.patch.object(units, "kill", return_value=True), mock.patch.object(main, "STAY_S", 0), \
                mock.patch.object(units, "wait_running", return_value={unit.name: 3.0}):
            main.kill_units([unit], {}, report)
        return report.rows[0]["result"], report.rows[0]["text"]

    def test_a_crash_loop_is_not_back(self):
        self.assertEqual(self.killed({"NRestarts": "1", "MainPID": "11"}), ("ok", "runs"))
        self.assertEqual(self.killed({"NRestarts": "4", "MainPID": "14"})[0], "FAIL")
        self.assertEqual(self.killed({"NRestarts": "1", "SubState": "auto-restart", "ActiveState": "activating"})[0], "FAIL")

    def test_a_lost_listener_is_named(self):
        bar, phone = "qs (alarm.raised)", "companion (session.status)"
        state = {("user.crashtest", ""): {"value": "kept"}}
        looks = [Counter([bar, bar, phone, "python3 (only sends)"]), Counter([bar, bar, phone]),    # before: a command came and went
                 Counter([bar]), Counter([bar, bar, phone])]
        probe = probes.Broker()
        with mock.patch.multiple(probes.bus, ask=mock.DEFAULT, states=lambda: state, clients=lambda: looks.pop(0)), \
                mock.patch.object(probes.time, "sleep"):
            probe.before()
            self.assertEqual(probe.after(), f"didn't connect again: {phone}, {bar}")
            self.assertEqual(probe.after(), "")

    def test_reads_what_the_session_starts(self):
        names = session.missing(REPO, [session.Daemon("nightdrive-daemon-lid.service")])
        self.assertIn("net-watch", names)
        self.assertIn("blueman-applet", names)
        self.assertNotIn("lid", names, "it runs")

    def test_a_helper_left_by_a_crash_is_one_too_many(self):
        def procs(*rows):
            return {pid: session.Proc(pid, ppid, 9, comm, args) for pid, ppid, comm, args in rows}
        shell, udev = (10, 1, "qs", "qs"), "udevadm monitor --udev"
        app = (20, 1, "qs", "qs -p /x/app"), (21, 20, "python3", "python3 watch.py")
        good = procs(shell, (11, 10, "udevadm", udev), *app)
        self.assertEqual(session.watchers(good), [udev], "the desktop's own, not an app's")
        self.assertEqual(session.not_one_each([udev], good), [])
        left = procs(shell, (11, 10, "udevadm", udev), (9, 1, "udevadm", udev))
        self.assertEqual(session.not_one_each([udev], left), ["2 × udevadm monitor run, 1 of them the shell's"])
        self.assertEqual(len(session.not_one_each([udev], procs(shell, (9, 1, "udevadm", udev)))), 1, "only the old one")
        self.assertEqual(len(session.not_one_each([udev], procs(shell))), 1, "none")

    def test_what_looks_like_a_shell_for_a_moment(self):
        def shells(*rows):
            return [p.pid for p in session.shells({pid: session.Proc(pid, ppid, 0, "qs", args) for pid, ppid, args in rows})]
        self.assertEqual(shells((10, 1, "qs"), (11, 10, "qs"), (12, 11, "qs")), [10], "forked, not yet the script it is for")
        self.assertEqual(shells((10, 5, "qs"), (11, 7, "[qs]")), [10], "a qs ipc call as it ends")
        self.assertEqual(shells((10, 5, "qs"), (11, 1, "qs")), [10, 11], "a real second one")
        self.assertEqual(shells((10, 5, "qs"), (20, 1, "qs -p /x/app")), [10], "an app's")


if __name__ == "__main__":
    unittest.main()
