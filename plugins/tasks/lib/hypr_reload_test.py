#!/usr/bin/env python3
"""Hyprland reloaded after a landing that changed its config (#4166, hypr_reload.py): run with `.github/ci/check.py
--test plugins/tasks/lib/hypr_reload_test.py`. Git's rewrite of a changed hyprland.lua can fall in Hyprland's own
reload, which then stays on the old config: `tasks land` and `tasks unland` run `hyprctl reload` when the move
changed a .lua of config/hypr/ or of a plugin in the checkout ~/.config/hypr links to, inside a Hyprland session,
and leave Hyprland alone otherwise. hyprctl is a stand-in that writes down its calls."""

import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import worktree_test  # noqa: E402


@unittest.skipUnless(shutil.which("git"), "needs git")
class HyprReload(worktree_test.Worktree):
    # Its tests only: the base's run in worktree_test.py
    test_a_run_works_and_lands_from_its_worktree = test_a_conflict_stops_with_its_files = None
    test_the_notes_get_the_landed_hashes = test_the_hashes_follow_a_conflict_resolved_by_hand = None
    test_the_checkouts_own_changes_stop_it = test_a_done_task_not_landed_keeps_its_worktree = None
    test_switched_off_runs_in_the_checkout = None

    def setUp(self):
        super().setUp()
        hypr = self.repo / "config/hypr"
        hypr.mkdir(parents=True)
        self.write(hypr / "hyprland.lua", 'require("bindings")\n')
        self.write(hypr / "bindings.lua", "-- keys\n")
        self.commit(self.repo, "Hyprland")
        # The live desktop's link, as link.sh makes it
        self.live = self.home / ".config/hypr/hyprland.lua"
        self.live.parent.mkdir(parents=True)
        self.live.symlink_to(hypr / "hyprland.lua")
        bin_ = self.home / "bin"
        bin_.mkdir()
        self.log = self.home / "hyprctl.log"
        (bin_ / "hyprctl").write_text(f'#!/bin/sh\necho "$*" >> {self.log}\n')
        (bin_ / "hyprctl").chmod(0o755)
        self.env.update(PATH=f"{bin_}:{self.env.get('PATH', '/usr/bin:/bin')}", HYPRLAND_INSTANCE_SIGNATURE="test")

    def reloads(self):
        return self.log.read_text().splitlines().count("reload") if self.log.exists() else 0

    def land(self, path, text):
        self.started()
        (self.wt / path).parent.mkdir(parents=True, exist_ok=True)
        self.write(self.wt / path, text)
        self.commit(self.wt, "Change (#1)")
        return self.tasks("land", "--json", "1")

    def test_a_failure_after_the_merge_still_reloads(self):
        # Review of #4699: the reload moved to the end, after the record and Ready, and an error there skipped it. The
        # merge's hook trashes the task, so the button's Ready finds none
        hook = self.repo / ".git/hooks/post-merge"
        hook.write_text(f"#!/bin/sh\n'{sys.executable}' '{HERE / 'cli.py'}' trash 1 >/dev/null\n")
        hook.chmod(0o755)
        self.started()
        self.write(self.wt / "config/hypr/bindings.lua", "-- more keys\n")
        self.commit(self.wt, "Change (#1)")
        p = self.tasks("land", "--json", "--ready", "1", ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.git(self.repo, "log", "-1", "--format=%s"), "Change (#1)")
        self.assertEqual(self.reloads(), 1)

    def test_a_landing_that_changes_hyprlands_config_reloads_it(self):
        out = self.land("config/hypr/hyprland.lua", 'require("bindings")\nrequire("test-keys")\n')
        self.assertTrue(out["landed"])
        self.assertTrue(out["hypr_reloaded"])
        self.assertEqual(self.reloads(), 1)
        # Taken back: the old config again, reloaded too
        self.assertIn("Hyprland reloaded.", self.tasks("unland", "1"))
        self.assertEqual(self.reloads(), 2)

    def test_a_plugins_hyprland_file_counts_too(self):
        self.assertTrue(self.land("plugins/disk/hyprland.lua", "-- rules\n")["hypr_reloaded"])
        self.assertEqual(self.reloads(), 1)

    def test_other_files_leave_hyprland_alone(self):
        out = self.land("a.txt", "two\n")
        self.assertTrue(out["landed"])
        self.assertFalse(out["hypr_reloaded"])
        self.assertEqual(self.reloads(), 0)

    def test_outside_a_hyprland_session_nothing_reloads(self):
        del self.env["HYPRLAND_INSTANCE_SIGNATURE"]
        self.assertFalse(self.land("config/hypr/bindings.lua", "-- more keys\n")["hypr_reloaded"])
        self.assertEqual(self.reloads(), 0)

    def test_a_checkout_that_isnt_the_desktops_leaves_it_alone(self):
        self.live.unlink()
        self.live.symlink_to(self.home / "elsewhere/config/hypr/hyprland.lua")
        self.assertFalse(self.land("config/hypr/bindings.lua", "-- more keys\n")["hypr_reloaded"])
        self.assertEqual(self.reloads(), 0)


if __name__ == "__main__":
    unittest.main()
