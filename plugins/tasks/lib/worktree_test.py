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
        self.tasks("done", "1")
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

    def test_switched_off_runs_in_the_checkout(self):
        self.assertFalse(self.tasks("folder", "--json", "--worktree", "off", "Nightdrive")["worktree"])
        out, call = self.started()
        self.assertEqual(call["cwd"], str(self.repo))
        self.assertNotIn("worktree", call["argv"][-1])
        self.assertIsNone(self.tasks("show", "--json", "1")["worktree"])


def out_sid(test):
    return test.tasks("show", "--json", "1")["session"]


if __name__ == "__main__":
    unittest.main()
