#!/usr/bin/env python3
"""The signal bus's catalogue read again after a landing that changed it (#5830, signals_reload.py): run with
`.github/ci/check.py --test plugins/tasks/lib/signals_reload_test.py`. `tasks land` and `tasks unland` run the
checkout's `signals reload` when the move changed a .json of config/signals/ or a plugin's signals.json in the desktop's
own checkout, and leave the bus alone otherwise. The signals command is a stand-in that writes down its calls."""

import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import signals_reload  # noqa: E402
import worktree_test  # noqa: E402


@unittest.skipUnless(shutil.which("git"), "needs git")
class SignalsReload(worktree_test.Worktree):
    # Its tests only: the base's run in worktree_test.py
    test_a_run_works_and_lands_from_its_worktree = test_a_conflict_stops_with_its_files = None
    test_the_notes_get_the_landed_hashes = test_the_hashes_follow_a_conflict_resolved_by_hand = None
    test_the_checkouts_own_changes_stop_it = test_a_done_task_not_landed_keeps_its_worktree = None
    test_switched_off_runs_in_the_checkout = None

    def setUp(self):
        super().setUp()
        self.log = self.home / "signals.log"
        hypr = self.repo / "config/hypr"
        (hypr / "scripts").mkdir(parents=True)
        self.write(hypr / "hyprland.lua", "-- keys\n")
        self.command = hypr / "scripts/signals"
        self.stand_in(0)
        self.commit(self.repo, "The desktop")
        # The live desktop's link, as link.sh makes it
        self.live = self.home / ".config/hypr/hyprland.lua"
        self.live.parent.mkdir(parents=True)
        self.live.symlink_to(hypr / "hyprland.lua")
        self.env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)   # the bus is reloaded outside Hyprland too

    def stand_in(self, code):
        self.write(self.command, f'#!/bin/sh\necho "$*" >> {self.log}\nexit {code}\n')
        self.command.chmod(0o755)

    def reloads(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def land(self, path):
        self.started()
        (self.wt / path).parent.mkdir(parents=True, exist_ok=True)
        self.write(self.wt / path, '{"signals": []}\n')
        self.commit(self.wt, "Change (#1)")
        return self.tasks("land", "--json", "1")

    def test_a_core_file_landed_and_taken_back(self):
        out = self.land("config/signals/power.json")
        self.assertTrue(out["landed"])
        self.assertTrue(out["signals_reloaded"])
        self.assertFalse(out["hypr_reloaded"])
        self.assertEqual(self.reloads(), ["reload"])
        # Taken back, the file is gone: read again too
        self.assertIn("The signal bus's catalogue reloaded.", self.tasks("unland", "1"))
        self.assertEqual(self.reloads(), ["reload", "reload"])

    def test_a_plugins_file(self):
        self.assertTrue(self.land("plugins/disk/signals.json")["signals_reloaded"])
        self.assertEqual(self.reloads(), ["reload"])

    def test_other_files_leave_the_bus_alone(self):
        self.assertFalse(self.land("plugins/disk/module.json")["signals_reloaded"])
        self.assertEqual(self.reloads(), [])

    def test_a_checkout_that_isnt_the_desktops_leaves_it_alone(self):
        self.live.unlink()
        self.live.symlink_to(self.home / "elsewhere/config/hypr/hyprland.lua")
        self.assertFalse(self.land("config/signals/power.json")["signals_reloaded"])
        self.assertEqual(self.reloads(), [])

    def test_no_bus_doesnt_stop_the_landing(self):
        self.stand_in(1)
        self.commit(self.repo, "No bus")
        out = self.land("config/signals/power.json")
        self.assertTrue(out["landed"])
        self.assertFalse(out["signals_reloaded"])


class Catalogue(unittest.TestCase):
    def test_the_files_the_bus_reads(self):
        for path, read in {"config/signals/core.json": True, "plugins/mail/signals.json": True,
                           "config/signals/broker.py": False, "config/signals/sensors/x.json": False,
                           "plugins/mail/lib/signals.json": False, "signals.json": False}.items():
            with self.subTest(path):
                self.assertEqual(signals_reload.in_catalogue(path), read)


if __name__ == "__main__":
    unittest.main()
