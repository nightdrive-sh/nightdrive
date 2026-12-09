#!/usr/bin/env python3
"""Which signal units link.sh restarts after an update (#4689): only a running one whose code is newer than its start,
its code being the files its entry imports, lazily too. Run with .github/ci/check.py --test (AGENTS.md)."""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import stale  # noqa: E402

ROOT = os.path.realpath(os.path.join(HERE, "../.."))


def write(repo, rel, text="", mtime=1000):
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.utime(path, (mtime, mtime))
    return path


class Closure(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        write(self.repo, "config/signals/broker.py", "import os, wire\ndef later():\n    import actions\n")
        write(self.repo, "config/signals/wire.py", "import json\n")
        write(self.repo, "config/signals/actions.py", "from timers import arm\n")
        write(self.repo, "config/hypr/scripts/timers.py")
        write(self.repo, "config/hypr/scripts/unused.py")
        write(self.repo, "config/signals/sensors/journal.py", "import wire, sender\n")
        write(self.repo, "config/signals/sensors/sender.py")
        write(self.repo, "config/hypr/scripts/crash-report", "import timers\n")

    def rel(self, entry):
        return {os.path.relpath(p, self.repo) for p in stale.closure(entry, self.repo)}

    def test_follows_imports_lazy_ones_and_other_folders(self):
        self.assertEqual(self.rel("config/signals/broker.py"),
                         {"config/signals/broker.py", "config/signals/wire.py", "config/signals/actions.py",
                          "config/hypr/scripts/timers.py"})

    def test_a_sensor_finds_its_own_folder_and_a_file_loaded_by_path(self):
        self.assertEqual(self.rel("config/signals/sensors/journal.py"),
                         {"config/signals/sensors/journal.py", "config/signals/sensors/sender.py",
                          "config/signals/wire.py", "config/hypr/scripts/crash-report",
                          "config/hypr/scripts/timers.py"})

    def test_restarts_only_a_running_unit_whose_code_is_newer(self):
        starts = {"nightdrive-signals.service": 2000, "nightdrive-signals-journal.service": 2000}
        self.assertEqual(stale.stale(starts, self.repo), [])
        write(self.repo, "config/hypr/scripts/unused.py", mtime=3000)     # nobody's: nothing
        self.assertEqual(stale.stale(starts, self.repo), [])
        write(self.repo, "config/hypr/scripts/timers.py", mtime=3000)     # both load it, lazily or by path
        self.assertEqual(stale.stale(starts, self.repo),
                         ["nightdrive-signals.service", "nightdrive-signals-journal.service"])
        # not running (not in starts): try-restart wouldn't start it anyway
        self.assertEqual(stale.stale({"nightdrive-signals.service": 2000}, self.repo), ["nightdrive-signals.service"])

    def test_a_file_written_in_the_second_it_started_counts_as_newer(self):
        write(self.repo, "config/signals/wire.py", mtime=2000.7)
        self.assertEqual(stale.stale({"nightdrive-signals.service": 2000}, self.repo), ["nightdrive-signals.service"])
        write(self.repo, "config/signals/wire.py", mtime=1999.9)
        self.assertEqual(stale.stale({"nightdrive-signals.service": 2000}, self.repo), [])

    def test_a_changed_unit_file_counts(self):
        write(self.repo, "config/systemd/user/nightdrive-signals.service", mtime=3000)
        self.assertEqual(stale.stale({"nightdrive-signals.service": 2000}, self.repo), ["nightdrive-signals.service"])

    def test_started_reads_running_ones_only(self):
        out = ("ExecMainStartTimestamp=@1796828154\nId=nightdrive-signals.service\nActiveState=active\n\n"
               "ExecMainStartTimestamp=\nId=nightdrive-signals-logind.service\nActiveState=inactive\n\n"
               "Id=nightdrive-signals-journal.service\nActiveState=failed\nExecMainStartTimestamp=@17\n")
        with mock.patch.object(subprocess, "run", return_value=mock.Mock(stdout=out)):
            self.assertEqual(stale.started(list(stale.UNITS)), {"nightdrive-signals.service": 1796828154})
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(stale.started(list(stale.UNITS)), {})


class TheRepo(unittest.TestCase):
    def test_every_signal_unit_is_known_with_its_entry(self):
        units = sorted(f for f in os.listdir(os.path.join(ROOT, "config/systemd/user"))
                       if re.fullmatch(r"nightdrive-signals(-[a-z]+)?\.service", f))
        self.assertEqual(sorted(stale.UNITS), units)
        with open(os.path.join(ROOT, "bin/nightdrive")) as f:
            runs = dict(re.findall(r'== (\w+) \]\] && exec python3 -I "\$repo/(config/signals/\S+\.py)"', f.read()))
        for unit in units:
            with open(os.path.join(ROOT, "config/systemd/user", unit)) as f:
                sub = re.search(r"^ExecStart=\S+ signals (\w+)", f.read(), re.M).group(1)
            self.assertEqual(stale.UNITS[unit], runs[sub], unit)

    def test_the_broker_loads_the_catalogue_and_rules(self):
        got = {os.path.relpath(p, ROOT) for p in stale.closure(stale.UNITS["nightdrive-signals.service"], ROOT)}
        for f in ("config/signals/catalog.py", "config/signals/rules_engine.py", "config/signals/wire.py",
                  "config/mcp/areas.py"):
            self.assertIn(f, got)
        self.assertFalse(any(f.endswith("_test.py") for f in got))


if __name__ == "__main__":
    unittest.main()
