#!/usr/bin/env python3
"""A task's run in a worktree of its own (#3905, worktree.py): run with `.github/ci/check.py --test
plugins/tasks/lib/worktree_test.py`. A project in a git repo runs each task on branch task/N in
~/.local/share/nightdrive/worktrees/<repo>-N, told so in its first prompt; land rebases the branch onto the checkout's
branch and fast-forwards it, stopping on uncommitted work, a conflict or the checkout's own changes in the way; a done,
landed task's worktree goes, and comes back on its branch if the task is resumed; a project switched off runs in its
checkout. Claude is work_test.py's fake."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import work_test  # noqa: E402

GIT_ID = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
          "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid", "GIT_CONFIG_NOSYSTEM": "1"}


@unittest.skipUnless(shutil.which("git"), "needs git")
class Worktree(unittest.TestCase):
    setUp_, tearDown, tasks, fake_claude, calls, until = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until"))

    def setUp(self):
        self.setUp_()
        self.env.update(GIT_ID, NIGHTDRIVE_TASKS_NO_SIGNALS="1")
        live = self.home / "live"   # the terminals' sessions (handoff.in_terminal): none
        live.write_text(f"#!{sys.executable}\nprint('[]')\n")
        live.chmod(0o755)
        self.env["NIGHTDRIVE_TASKS_LIVE"] = str(live)
        self.repo = self.home / "dotfiles"
        self.repo.mkdir()
        self.git(self.repo, "init", "-q", "-b", "dev")
        self.write(self.repo / "a.txt", "one\n")
        self.commit(self.repo, "First")
        self.tasks("add", "--list", "Nightdrive", "--", "Redesign Tasks")
        self.tasks("folder", "Nightdrive", str(self.repo))
        self.wt = self.home / ".local/share/nightdrive/worktrees/dotfiles-1"

    def git(self, where, *argv):
        p = subprocess.run(["git", "-C", str(where), *argv], capture_output=True, text=True, env=self.env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def write(self, path, text):
        path.write_text(text)

    def commit(self, where, message):
        self.git(where, "add", "-A")
        self.git(where, "commit", "-q", "-m", message)

    def started(self):
        log = self.fake_claude()
        out = self.tasks("start", "--json", "1")
        return out, self.calls(log, 1)[0]

    def test_a_run_works_and_lands_from_its_worktree(self):
        out, call = self.started()
        self.assertEqual((out["dir"], call["cwd"]), (str(self.wt), str(self.wt)))
        self.assertEqual(self.git(self.wt, "branch", "--show-current"), "task/1")
        self.assertIn("on branch task/1 made from dev", call["argv"][-1])
        self.assertIn("tasks_land", call["argv"][-1])
        self.assertTrue(self.tasks("folder", "--json", "Nightdrive")["worktree"])
        # Uncommitted work doesn't land
        self.write(self.wt / "a.txt", "two\n")
        self.assertIn("uncommitted", self.tasks("land", "1", ok=False).stderr)
        self.commit(self.wt, "Second (#1)")
        # Meanwhile dev moved on: the branch is rebased onto it, and dev fast-forwarded
        self.write(self.repo / "b.txt", "other\n")
        self.commit(self.repo, "Other session")
        card = self.tasks("land", "--card", "--json", "1")
        self.assertIn("Second (#1)", card["Commits"])
        shown = self.tasks("show", "--json", "1")["worktree"]
        self.assertEqual((shown["branch"], shown["base"], len(shown["commits"])), ("task/1", "dev", 1))
        out = self.tasks("land", "--json", "1")
        self.assertTrue(out["landed"])
        self.assertFalse(out["removed"])    # not done yet
        self.assertEqual(self.git(self.repo, "log", "--format=%s"), "Second (#1)\nOther session\nFirst")
        self.assertEqual((self.repo / "a.txt").read_text(), "two\n")
        self.assertFalse(self.tasks("land", "--json", "1")["landed"])
        # Done: its worktree and branch go. Resumed: the same place again, on dev's commits
        self.until(lambda: not self.tasks("runs", "--json")[out_sid(self)]["running"])
        self.assertEqual(self.tasks("show", "--json", "1")["waits"], [], "landed: Done has nothing to ask")
        self.tasks("done", "1")
        self.assertFalse(self.wt.exists())
        self.assertEqual(self.git(self.repo, "branch", "--list", "task/1"), "")
        self.tasks("undone", "1")
        self.tasks("start", "--json", "1")
        self.assertEqual(self.git(self.wt, "log", "-1", "--format=%s"), "Second (#1)")

    def test_a_conflict_stops_with_its_files(self):
        self.started()
        self.write(self.wt / "a.txt", "mine\n")
        self.commit(self.wt, "Mine (#1)")
        self.write(self.repo / "a.txt", "theirs\n")
        self.commit(self.repo, "Theirs")
        err = self.tasks("land", "1", ok=False).stderr
        self.assertIn("conflict in: a.txt", err)
        self.assertEqual(self.git(self.repo, "log", "-1", "--format=%s"), "Theirs")
        self.assertIn("rebase is in progress", self.tasks("land", "1", ok=False).stderr)

    def test_the_notes_get_the_landed_hashes(self):
        # A run adds the release's line naming its commit before it lands; the rebase gives the commit a new hash
        self.tasks("add", "--list", "Nightdrive", "--", "Release")
        self.started()
        self.write(self.wt / "b.txt", "mine\n")
        self.commit(self.wt, "Mine (#1)")
        old = self.git(self.wt, "rev-parse", "HEAD")
        self.tasks("edit", "--note-append", f"- [ ] Mine is new (#1, {old[:8]})", "2")
        self.tasks("edit", "--note-append", f"Committed {old[:7]}; not a hash: deadbeef00", "1")
        self.write(self.repo / "c.txt", "other\n")
        self.commit(self.repo, "Other session")
        out = self.tasks("land", "--json", "1")
        new = self.git(self.repo, "rev-parse", "HEAD")
        self.assertNotEqual(old, new)
        self.assertEqual(sorted(out["rehashed"]), [1, 2])
        self.assertIn(f"- [ ] Mine is new (#1, {new[:8]})", self.tasks("show", "--json", "2")["note"])
        self.assertIn(f"Committed {new[:7]}; not a hash: deadbeef00", self.tasks("show", "--json", "1")["note"])

    def test_the_hashes_follow_a_conflict_resolved_by_hand(self):
        self.tasks("add", "--list", "Nightdrive", "--", "Release")
        self.started()
        self.write(self.wt / "a.txt", "mine\n")
        self.commit(self.wt, "Mine (#1)")
        old = self.git(self.wt, "rev-parse", "HEAD")
        self.tasks("edit", "--note-append", f"- [ ] Mine (#1, {old[:8]})", "2")
        self.write(self.repo / "a.txt", "theirs\n")
        self.commit(self.repo, "Theirs")
        self.tasks("land", "1", ok=False)
        self.write(self.wt / "a.txt", "both\n")
        self.git(self.wt, "add", "a.txt")
        p = subprocess.run(["git", "-C", str(self.wt), "rebase", "--continue"], capture_output=True, text=True,
                           env=dict(self.env, GIT_EDITOR="true"), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.tasks("land", "--json", "1")["rehashed"], [2])
        new = self.git(self.repo, "rev-parse", "HEAD")
        self.assertIn(f"(#1, {new[:8]})", self.tasks("show", "--json", "2")["note"])

    def test_the_checkouts_own_changes_stop_it(self):
        self.started()
        self.write(self.wt / "a.txt", "mine\n")
        self.commit(self.wt, "Mine (#1)")
        self.write(self.repo / "a.txt", "half done\n")     # another session's, not committed
        self.assertIn("didn't take task/1", self.tasks("land", "1", ok=False).stderr)
        self.assertEqual((self.repo / "a.txt").read_text(), "half done\n")

    def test_a_done_task_not_landed_keeps_its_worktree(self):
        self.started()
        self.write(self.wt / "a.txt", "mine\n")
        self.commit(self.wt, "Mine (#1)")
        self.until(lambda: not any(r["running"] for r in self.tasks("runs", "--json").values()))
        # Done asks first (#4700): a done task leaves Needs you's Land, so the commit would wait unseen. No terminal
        # to ask in here: it refuses, and --anyway is the user's yes
        p = self.tasks("done", "1", ok=False)
        self.assertIn("#1 still waits: 1 commit not in dev.", p.stderr)
        self.assertFalse(self.tasks("show", "--json", "1")["done"])
        self.tasks("done", "--anyway", "1")
        self.assertTrue(self.wt.exists())
        rows = self.tasks("worktrees", "--json", "--tidy")["worktrees"]
        self.assertEqual([(r["number"], r["done"], len(r["commits"])) for r in rows], [(1, True, 1)])
        # The `tasks` command passes them on too (tasks_land runs it, not cli.py)
        p = subprocess.run([str(HERE.parent / "bin/tasks"), "worktrees", "--json"], capture_output=True, text=True,
                           env=self.env, timeout=30)
        self.assertEqual((p.returncode, json.loads(p.stdout or "{}").get("worktrees", [{}])[0].get("number")), (0, 1), p.stderr)
        p = subprocess.run([str(HERE.parent / "bin/tasks"), "land", "--card", "--json", "1"], capture_output=True,
                           text=True, env=self.env, timeout=30)
        self.assertIn("Mine (#1)", json.loads(p.stdout or "{}").get("Commits", ""), p.stderr)

    def test_a_project_that_is_a_worktree_lands_in_its_own_branch(self):
        # #4696: AGENTS.md's ~/dotfiles-calendar on branch calendar. The common .git folder's parent is ~/dotfiles:
        # the task and all of calendar's unfinished work landed in its dev
        start = self.git(self.repo, "log", "--format=%s")   # a subclass's setUp adds its own (hypr_reload_test)
        side = self.home / "dotfiles-x"
        self.git(self.repo, "worktree", "add", "-q", "-b", "x", str(side), "dev")
        self.write(side / "x.txt", "half\n")
        self.commit(side, "X half done")
        self.tasks("folder", "Nightdrive", str(side))
        self.wt = self.home / ".local/share/nightdrive/worktrees/dotfiles-x-1"
        out, call = self.started()
        self.assertEqual(out["dir"], str(self.wt))
        self.assertIn("made from x", call["argv"][-1])
        self.write(self.wt / "b.txt", "fix\n")
        self.commit(self.wt, "Fix (#1)")
        dev = self.git(self.repo, "rev-parse", "dev")
        shown = self.tasks("show", "--json", "1")["worktree"]
        self.assertEqual((shown["checkout"], shown["base"]), (str(side.resolve()), "x"))
        self.assertTrue(self.tasks("land", "--json", "1")["landed"])
        self.assertEqual(self.git(side, "log", "--format=%s"), f"Fix (#1)\nX half done\n{start}")
        self.assertEqual((side / "b.txt").read_text(), "fix\n")
        self.assertEqual(self.git(self.repo, "rev-parse", "dev"), dev)

    def test_a_checkout_switched_to_another_branch_refuses(self):
        # #4696: made from dev, the checkout on main by Land (`nightdrive channel stable`): main was fast-forwarded
        # with dev's unreleased commits along. A worktree made before the target was kept tells it from the reflog
        start = self.git(self.repo, "log", "--format=%s")
        self.git(self.repo, "branch", "main")
        self.write(self.repo / "u.txt", "new\n")
        self.commit(self.repo, "Unreleased on dev")
        self.started()
        self.write(self.wt / "b.txt", "fix\n")
        self.commit(self.wt, "Fix (#1)")
        tip = self.git(self.wt, "rev-parse", "HEAD")
        self.git(self.repo, "switch", "-q", "main")
        kept = Path(self.git(self.wt, "rev-parse", "--absolute-git-dir")) / "nightdrive-land-into"
        for legacy in (False, True):
            if legacy:
                kept.unlink()
            err = self.tasks("land", "1", ok=False).stderr
            self.assertIn("dotfiles has main out, #1 was made from dev", err)
            self.assertEqual(self.git(self.repo, "log", "--format=%s", "main"), start)
            self.assertEqual(self.git(self.repo, "log", "-1", "--format=%s", "dev"), "Unreleased on dev")
            self.assertEqual(self.git(self.wt, "rev-parse", "HEAD"), tip)
            if not legacy:  # Needs you still offers it for dev, as made, and its Land says the above
                self.assertEqual(self.waits(), (1, "Land in dev"))
        # Switched back, it lands there
        self.git(self.repo, "switch", "-q", "dev")
        self.assertEqual(self.waits(), (1, "Land in dev"))
        self.assertTrue(kept.is_file())     # the reflog's answer kept
        self.assertTrue(self.tasks("land", "--json", "1")["landed"])
        self.assertEqual(self.git(self.repo, "log", "-1", "--format=%s", "dev"), "Fix (#1)")
        self.assertEqual(self.git(self.repo, "log", "--format=%s", "main"), start)

    def test_relative_worktree_paths(self):
        # worktree.useRelativePaths (git 2.48) writes the .git file's gitdir relative to the worktree, not to us
        self.git(self.repo, "config", "worktree.useRelativePaths", "true")
        self.started()
        self.write(self.wt / "b.txt", "fix\n")
        self.commit(self.wt, "Fix (#1)")
        self.assertTrue(self.tasks("land", "--json", "1")["landed"])
        self.assertEqual(self.git(self.repo, "log", "-1", "--format=%s"), "Fix (#1)")

    def waits(self):
        """Task 1's Land in Needs you: how many commits and the button's word"""
        row = next(r for r in self.tasks("list", "--json", "--view", "all")["tasks"] if r["number"] == 1)
        return row.get("to_land"), row.get("land_word")

    def test_switched_off_runs_in_the_checkout(self):
        self.assertFalse(self.tasks("folder", "--json", "--worktree", "off", "Nightdrive")["worktree"])
        out, call = self.started()
        self.assertEqual(call["cwd"], str(self.repo))
        self.assertNotIn("worktree", call["argv"][-1])
        self.assertIsNone(self.tasks("show", "--json", "1")["worktree"])

    def test_a_repo_with_no_commit_runs_in_the_checkout(self):
        # Nothing to branch a worktree from: Do failed (#4709)
        shutil.rmtree(self.repo / ".git")
        self.git(self.repo, "init", "-q", "-b", "dev")
        self.assertFalse(self.tasks("folder", "--json", "Nightdrive")["worktree"])
        out, call = self.started()
        self.assertEqual(call["cwd"], str(self.repo))
        self.assertIsNone(self.tasks("show", "--json", "1")["worktree"])

    def test_a_folder_the_repo_doesnt_track_runs_in_itself(self):
        # Not in the worktree, so the run had no folder to start in (#4709)
        new = self.repo / "scratch"
        new.mkdir()
        self.write(new / "notes.txt", "not committed\n")
        self.tasks("folder", "Nightdrive", str(new))
        out, call = self.started()
        self.assertEqual(call["cwd"], str(new))
        self.assertIsNone(self.tasks("show", "--json", "1")["worktree"])

    def with_submodule(self):
        self.env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="protocol.file.allow", GIT_CONFIG_VALUE_0="always")
        lib = self.home / "lib"
        lib.mkdir()
        self.git(lib, "init", "-q")
        self.write(lib / "code.txt", "library\n")
        self.commit(lib, "Library")
        self.git(self.repo, "submodule", "add", "-q", str(lib), "lib")
        self.commit(self.repo, "With a submodule")

    def test_submodules_are_checked_out_and_removed(self):
        # A new worktree's submodule was an empty folder, and git refused to remove the worktree ever after (#4709)
        self.with_submodule()
        self.started()
        self.assertEqual((self.wt / "lib/code.txt").read_text(), "library\n")
        self.until(lambda: not self.tasks("runs", "--json")[out_sid(self)]["running"])
        self.tasks("done", "1")
        self.assertFalse(self.wt.exists())
        self.assertEqual(self.git(self.repo, "branch", "--list", "task/1"), "")

    def test_a_submodule_commit_kept_nowhere_else_keeps_the_worktree(self):
        # The submodule's repo is the worktree's own: removed by force, a commit the run made there was lost (#4709)
        self.with_submodule()
        self.started()
        self.write(self.wt / "lib/code.txt", "better\n")
        self.commit(self.wt / "lib", "Better library")
        self.commit(self.wt, "Bump the library (#1)")
        self.assertTrue(self.tasks("land", "--json", "1")["landed"])
        self.until(lambda: not self.tasks("runs", "--json")[out_sid(self)]["running"])
        self.tasks("done", "1")
        self.assertTrue((self.wt / "lib/code.txt").exists())
        self.assertIn("kept nowhere else", self.tasks("worktrees", "--json", "--tidy")["worktrees"][0]["kept"])


def out_sid(test):
    return test.tasks("show", "--json", "1")["session"]


if __name__ == "__main__":
    unittest.main()
