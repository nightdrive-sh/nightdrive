#!/usr/bin/env python3
"""The services' check of nightdrive doctor (#5928): `.github/ci/check.py --test config/doctor/check_units_test.py`, with
systemctl's answers made up."""
import json
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import check_units  # noqa: E402
from found import Skip  # noqa: E402

FINE = {"LoadState": "loaded", "ActiveState": "active", "SubState": "running", "UnitFileState": "enabled",
        "ConditionResult": "yes", "ConditionTimestamp": "Thu", "Transient": "no", "Restart": "on-failure"}
FAILED = {"ActiveState": "failed", "SubState": "failed"}
IDLE = {"ActiveState": "inactive", "SubState": "dead"}


class Units(unittest.TestCase):
    def setUp(self):
        self.units = {u: dict(FINE) for u in check_units.ALWAYS}
        self.state, self.streaks, self.off = "running", {}, set()
        for target, name, fake in ((check_units, "run", self.run_), (check_units.watch, "load", lambda: self.streaks),
                                   (check_units.watch, "last_error", lambda u: "boom"),
                                   (check_units, "plugin_off", lambda u: u in self.off)):
            p = mock.patch.object(target, name, fake)
            p.start()
            self.addCleanup(p.stop)

    def run_(self, cmd, **_):
        args = cmd[2:]
        if args[0] == "is-system-running":
            return (0 if self.state == "running" else 1), self.state + "\n", ""
        if args[0] == "is-active":
            return 0, "active\n", ""
        if args[0] == "show":
            names = args[args.index("--") + 1:]
            blocks = [{"Id": n, **self.units.get(n, {"LoadState": "not-found", "ActiveState": "inactive"})} for n in names]
            return 0, "\n\n".join("\n".join(f"{k}={v}" for k, v in b.items()) for b in blocks) + "\n", ""
        if args[0] == "list-unit-files":
            return 0, json.dumps([{"unit_file": u} for u, p in self.units.items() if p["UnitFileState"] == "enabled"]), ""
        failed = "--state=failed" in args
        return 0, json.dumps([{"unit": u} for u, p in self.units.items()
                              if (p["ActiveState"] == "failed" if failed else u.startswith("nightdrive-"))]), ""

    def add(self, unit, *props):
        self.units[unit] = {**self.units.get(unit, FINE), **{k: v for p in props for k, v in p.items()}}

    def found(self):
        return check_units.check()[0]

    def test_all_well(self):
        self.assertEqual(self.found(), [])
        # Ended well by itself, or its condition isn't met here: both on purpose
        self.add("nightdrive-forge-watch.service", IDLE)
        self.add("nightdrive-gamepad.service", IDLE, {"ConditionResult": "no"})
        self.assertEqual(self.found(), [])

    def test_a_failed_one_can_be_started_again(self):
        self.add("nightdrive-x.service", FAILED)
        self.streaks = {"nightdrive-x.service": {"count": 4}}
        f, = self.found()
        self.assertEqual((f.level, f.title), ("error", "nightdrive-x.service has failed"))
        self.assertEqual(f.detail, "4 failures in a row. Its last line: boom")
        self.assertEqual(f.fix[:2], ["bash", "-c"])
        self.assertNotIn("restart", f.fix[2])       # a run the timer started meanwhile goes on

    def test_one_that_keeps_restarting_is_found_between_its_tries(self):
        self.add("nightdrive-x.service", {"ActiveState": "activating", "SubState": "auto-restart"})
        self.assertEqual([f.title for f in self.found()], ["nightdrive-x.service keeps failing and restarting"])

    def test_someone_elses_is_told_but_not_touched(self):
        self.add("other.service", FAILED)
        self.assertEqual([(f.level, f.fix, f.detail) for f in self.found()], [("warning", None, "")])

    def test_a_single_run_is_only_a_note(self):
        self.add("nightdrive-rule-a.service", FAILED, {"Transient": "yes", "UnitFileState": "transient"})
        f, = self.found()
        self.assertEqual((f.level, f.fix, f.command), ("note", None, "systemctl --user reset-failed nightdrive-rule-a.service"))

    def test_a_plugin_turned_off_rests(self):
        self.add("nightdrive-x.service", FAILED)
        self.off.add("nightdrive-x.service")
        self.assertEqual(self.found(), [])

    def test_stopped_and_turned_off(self):
        self.add("nightdrive-x.timer", IDLE)
        self.add("nightdrive-signals.service", IDLE, {"UnitFileState": "linked"})
        self.assertEqual([(f.title, f.fix[2]) for f in self.found()],
                         [("Turned off: nightdrive-signals.service", "enable"), ("Not running: nightdrive-x.timer", "start")])

    def test_a_disabled_one_is_gone_from_systemd(self):
        del self.units["nightdrive-printers.service"]       # disable removes a linked unit's link
        f, = self.found()
        self.assertEqual((f.level, f.title), ("warning", "Turned off: nightdrive-printers.service"))
        self.assertTrue(f.fix[-1].endswith("/config/systemd/user/nightdrive-printers.service") and f.fix_note)

    def test_turned_off_after_it_failed(self):
        self.add("nightdrive-x.timer", FAILED, {"LoadState": "not-found", "UnitFileState": ""})
        self.assertEqual(self.found(), [])
        self.add("nightdrive-printers.service", FAILED, {"LoadState": "not-found", "UnitFileState": ""})
        self.assertEqual([f.title for f in self.found()], ["Turned off: nightdrive-printers.service"])

    def test_the_update_check_may_be_off(self):
        del self.units["nightdrive-update-check.timer"]
        self.assertEqual([f.level for f in self.found()], ["note"])

    def test_never_started_isnt_a_condition_unmet(self):
        self.add("nightdrive-x.timer", IDLE, {"ConditionResult": "no", "ConditionTimestamp": ""})
        self.assertEqual([f.title for f in self.found()], ["Not running: nightdrive-x.timer"])

    def test_no_user_systemd(self):
        self.state = "offline"
        self.assertRaises(Skip, self.found)

    def test_always_is_what_link_sh_turns_on_for_everyone(self):
        with open(os.path.join(HERE, "../../link.sh"), encoding="utf-8") as f:
            text = f.read().replace("\\\n", " ")
        # Its lines from the first column: an indented one, or after a condition, is only for those who have the thing
        lines = re.findall(r"^systemctl --user enable --now (.*?) 2>", text, re.M)
        self.assertEqual(sorted(" ".join(lines).split()), sorted(check_units.ALWAYS))


if __name__ == "__main__":
    unittest.main()
