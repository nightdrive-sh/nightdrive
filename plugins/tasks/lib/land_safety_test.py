#!/usr/bin/env python3
"""Land and Done lose no work (#4697, lander.py): run with `.github/ci/check.py --test
plugins/tasks/lib/land_safety_test.py`. Review #4655 found four ways they did, each said to have gone well: a fix
made in a merge commit dropped by the rebase, commits on a detached HEAD left to git's gc, work taken back by unland
never landing again, and an ignored private file in the checkout overwritten. Here each either lands whole or stops
saying why, with nothing removed."""

import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))

import worktree  # noqa: E402
import worktree_test  # noqa: E402


@unittest.skipUnless(shutil.which("git"), "needs git")
class LandSafety(worktree_test.Worktree):
    # Its own tests only: the base's run in worktree_test.py
    locals().update({k: None for k in dir(worktree_test.Worktree) if k.startswith("test_")})

    def files(self, where):
        return sorted(self.git(where, "ls-tree", "-r", "--name-only", "HEAD").split())

    def finished(self):
        self.until(lambda: not any(r["running"] for r in self.tasks("runs", "--json").values()))

    def done_unlanded(self):
        """Done on a task whose commits aren't in dev asks first (#4700): no terminal here, so it refuses and
        --anyway is the user's yes (#4924)"""
        p = self.tasks("done", "1", ok=False)
        self.assertIn("#1 still waits: 1 commit not in dev.", p.stderr)
        self.assertFalse(self.tasks("show", "--json", "1")["done"])
        self.tasks("done", "--anyway", "1")

    def test_a_fix_made_in_a_merge_commit_lands(self):
        # 8_merge_moved.py: the run merges dev and fixes its caller in the merge commit; dev moves on, and
        # --rebase-merges redid the merge from scratch without the fix
        self.write(self.repo / "lib.txt", "old_name()\n")
        self.commit(self.repo, "Lib")
        self.started()
        self.write(self.wt / "use.txt", "call old_name\n")
        self.commit(self.wt, "Use (#1)")
        self.write(self.repo / "lib.txt", "new_name()\n")
        self.commit(self.repo, "Rename on dev")
        self.git(self.wt, "merge", "-q", "--no-commit", "--no-ff", "dev")
        self.write(self.wt / "use.txt", "call new_name\n")
        self.write(self.wt / "extra.txt", "made in merge\n")
        self.commit(self.wt, "Merge dev, fix the caller")
        self.write(self.wt / "later.txt", "l\n")
        self.commit(self.wt, "Later (#1)")
        self.write(self.repo / "z.txt", "unrelated\n")
        self.commit(self.repo, "Someone else lands meanwhile")
        out = self.tasks("land", "--json", "1")
        self.assertTrue(out["landed"] and out["merged"])
        self.assertEqual((self.repo / "use.txt").read_text(), "call new_name\n")
        self.assertEqual((self.repo / "extra.txt").read_text(), "made in merge\n")
        self.assertTrue((self.repo / "z.txt").exists() and (self.repo / "later.txt").exists())
        self.assertEqual(self.git(self.repo, "log", "-1", "--format=%P").count(" "), 1)   # one merge commit
        self.assertEqual(self.git(self.repo, "log", "-1", "--first-parent", "--format=%s", "HEAD^"),
                         "Someone else lands meanwhile")
        # The rebase it threw away left copies on the worktree's detached HEAD: they aren't work to keep (#4843)
        self.assertEqual(worktree.off_branch(self.wt, "task/1", "dev"), "")

    def test_a_merge_of_its_own_that_conflicts_as_a_whole_stops(self):
        # The review's case: the branch's merge with dev conflicts, so there is no tree to check the rebase against,
        # and the rebase went through (or stopped elsewhere) without the merge's fix
        self.write(self.repo / "lib.txt", "def f(a)\n")
        self.commit(self.repo, "Lib")
        self.started()
        self.write(self.wt / "new.txt", "f(1)\n")
        self.commit(self.wt, "New (#1)")
        self.write(self.repo / "lib.txt", "def f(a, b)\n")
        self.commit(self.repo, "D1")
        self.git(self.wt, "merge", "-q", "--no-commit", "--no-ff", "dev")
        self.write(self.wt / "new.txt", "f(1, 2)\n")
        self.write(self.wt / "lib.txt", "def f(a, b=2)\n")
        self.commit(self.wt, "Merge dev, fix the caller")
        self.write(self.repo / "lib.txt", "def f(a, b, c=0)\n")
        self.commit(self.repo, "D2")
        before = self.git(self.repo, "rev-parse", "HEAD")
        err = self.tasks("land", "1", ok=False).stderr
        self.assertIn("merges with changes of their own", err)
        self.assertIn("git merge dev", err)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), before)
        self.assertEqual(self.git(self.wt, "status", "--porcelain"), "")     # no rebase left in progress
        # Merged and resolved in the branch, it lands with the fix
        merge(self, self.wt, "dev")
        self.write(self.wt / "lib.txt", "def f(a, b=2, c=0)\n")
        self.commit(self.wt, "Merge dev again")
        self.assertTrue(self.tasks("land", "--json", "1")["landed"])
        self.assertEqual((self.repo / "new.txt").read_text(), "f(1, 2)\n")
        self.assertEqual((self.repo / "lib.txt").read_text(), "def f(a, b=2, c=0)\n")

    def test_a_plain_branch_is_still_rebased(self):
        self.started()
        self.write(self.wt / "b.txt", "mine\n")
        self.commit(self.wt, "Mine (#1)")
        self.write(self.repo / "c.txt", "other\n")
        self.commit(self.repo, "Other")
        self.assertFalse(self.tasks("land", "--json", "1")["merged"])
        self.assertEqual(self.git(self.repo, "log", "--format=%s", "-2"), "Mine (#1)\nOther")

    def test_commits_off_the_branch_stop_land_and_done(self):
        # 6_detached.py: Land said it had nothing to land, and Done removed the worktree and the only way to its commit
        self.started()
        self.git(self.wt, "switch", "-q", "--detach")
        self.write(self.wt / "work.txt", "work\n")
        self.commit(self.wt, "Work (#1)")
        sha = self.git(self.wt, "rev-parse", "HEAD")
        err = self.tasks("land", "1", ok=False).stderr
        self.assertIn("has a detached HEAD, not task/1", err)
        self.assertIn("Work (#1)", err)
        self.finished()
        self.tasks("done", "1")
        self.assertTrue(self.wt.exists())
        self.assertEqual(self.git(self.wt, "rev-parse", "HEAD"), sha)
        self.assertIn("detached HEAD", self.tasks("show", "--json", "1")["worktree"]["off_branch"])
        # Another branch: the same
        self.git(self.wt, "switch", "-q", "-c", "fix-thing")
        self.assertIn("has fix-thing out, not task/1", self.tasks("land", "1", ok=False).stderr)
        # Back on its branch with them, it lands
        self.git(self.wt, "switch", "-q", "task/1")
        self.git(self.wt, "merge", "-q", "--ff-only", "fix-thing")
        self.tasks("undone", "1")
        self.assertTrue(self.tasks("land", "--json", "1")["landed"])
        self.assertEqual((self.repo / "work.txt").read_text(), "work\n")

    def test_commits_left_on_a_detached_head_stop_land_and_done(self):
        # #4843: back on its branch, the commit made detached was only in the worktree's reflog, which Done removed
        self.started()
        self.write(self.wt / "a.txt", "a\n")
        self.commit(self.wt, "On the branch (#1)")
        self.git(self.wt, "switch", "-q", "--detach")
        self.write(self.wt / "work.txt", "work\n")
        self.commit(self.wt, "Detached work (#1)")
        sha = self.git(self.wt, "rev-parse", "HEAD")
        self.git(self.wt, "switch", "-q", "task/1")
        err = self.tasks("land", "1", ok=False).stderr
        self.assertIn("made on a detached HEAD", err)
        self.assertIn("Detached work (#1)", err)
        self.assertNotIn("On the branch", err)
        self.finished()
        self.done_unlanded()
        self.assertTrue(self.wt.exists())
        # Brought to the branch, it lands, and the original counts as there (the same patch)
        self.git(self.wt, "cherry-pick", sha)
        self.assertEqual(worktree.off_branch(self.wt, "task/1", "dev"), "")
        self.tasks("undone", "1")
        self.assertTrue(self.tasks("land", "--json", "1")["landed"])
        self.assertEqual((self.repo / "work.txt").read_text(), "work\n")

    def test_what_the_branch_left_on_purpose_isnt_a_stray(self):
        # An amend, a reset and an aborted rebase on the branch leave commits only reflogs reach: none stops Done
        self.started()
        self.write(self.wt / "a.txt", "a\n")
        self.commit(self.wt, "First (#1)")
        self.git(self.wt, "commit", "-q", "--amend", "-m", "First, reworded (#1)")
        self.write(self.wt / "b.txt", "b\n")
        self.commit(self.wt, "Unwanted (#1)")
        self.git(self.wt, "reset", "-q", "--hard", "HEAD~1")
        self.write(self.wt / "c.txt", "mine\n")
        self.commit(self.wt, "Mine (#1)")
        self.write(self.repo / "c.txt", "theirs\n")
        self.commit(self.repo, "Theirs")
        self.write(self.repo / "d.txt", "d\n")
        self.commit(self.repo, "More on dev")
        # The rebase applies First (a detached copy), stops on Mine, and is given up
        self.assertNotEqual(run(self, self.wt, "rebase", "dev").returncode, 0)
        run(self, self.wt, "rebase", "--abort")
        self.assertEqual(worktree.off_branch(self.wt, "task/1", "dev"), "")
        # A commit made detached and then left as unwanted counts until it is on a branch
        self.git(self.wt, "switch", "-q", "--detach")
        self.write(self.wt / "e.txt", "e\n")
        self.commit(self.wt, "Try (#1)")
        self.git(self.wt, "switch", "-q", "task/1")
        self.assertIn("Try (#1)", worktree.off_branch(self.wt, "task/1", "dev"))
        self.git(self.wt, "branch", "keep-try", "HEAD@{1}")
        self.assertEqual(worktree.off_branch(self.wt, "task/1", "dev"), "")

    def test_work_taken_back_lands_again(self):
        # 4_unland_reland.py: the landed commits stayed in dev's history, so the next Land took only the new one, and
        # its rebase took the reverted work out of the worktree as well
        self.started()
        self.write(self.wt / "feature.txt", "feature\n")
        self.commit(self.wt, "Feature (#1)")
        self.tasks("land", "--json", "1")
        self.write(self.repo / "other.txt", "other\n")
        self.commit(self.repo, "Other session")
        self.assertTrue(self.tasks("unland", "--json", "1")["lands_again"])
        self.assertFalse((self.repo / "feature.txt").exists())
        # It waits to land again, its Land offered and Done keeping the worktree
        self.assertEqual(self.waits(), (1, "Land in dev"))
        state = self.tasks("land", "--state", "--json", "1")
        self.assertEqual(state["state"], "ready")
        self.assertIn("Reland #1", state["commits"][0])
        self.write(self.wt / "feature2.txt", "fix\n")
        self.commit(self.wt, "Fix it (#1)")
        out = self.tasks("land", "--json", "1")
        self.assertTrue(out["landed"])
        self.assertEqual([c.split(" ", 1)[1].split(":")[0] for c in out["commits"]], ["Fix it (#1)", "Reland #1"])
        for where in (self.repo, self.wt):
            self.assertEqual(self.files(where), ["a.txt", "feature.txt", "feature2.txt", "other.txt"])
        self.assertEqual(self.waits(), (None, None))
        self.assertFalse(self.tasks("land", "--json", "1")["landed"])
        # Taken back once more, the reland goes too
        self.tasks("unland", "--json", "1")
        self.assertEqual(self.files(self.repo), ["a.txt", "other.txt"])

    def test_taken_back_alone_lands_again(self):
        # Nothing new committed: the Land brings back what was taken back
        self.started()
        self.write(self.wt / "feature.txt", "feature\n")
        self.commit(self.wt, "Feature (#1)")
        self.tasks("land", "--json", "1")
        self.tasks("unland", "--json", "1")
        self.finished()
        self.done_unlanded()
        self.assertTrue(self.wt.exists())   # its work waits to land again
        self.tasks("undone", "1")
        self.assertTrue(self.tasks("land", "--json", "1")["landed"])
        self.assertEqual((self.repo / "feature.txt").read_text(), "feature\n")

    def test_merging_dev_after_an_unland_doesnt_count_as_landed(self):
        # The review's case: the run merges dev, which has the revert, and its files lose the work too: the branch
        # having the revert isn't the work brought back
        self.started()
        self.write(self.wt / "feature.txt", "feature\n")
        self.commit(self.wt, "Feature (#1)")
        self.tasks("land", "--json", "1")
        self.tasks("unland", "--json", "1")
        self.git(self.wt, "merge", "-q", "--ff-only", "dev")
        self.assertEqual(self.waits(), (1, "Land in dev"))
        self.finished()
        self.done_unlanded()
        self.assertTrue(self.wt.exists())
        self.tasks("undone", "1")
        self.assertTrue(self.tasks("land", "--json", "1")["landed"])
        for where in (self.repo, self.wt):
            self.assertEqual((where / "feature.txt").read_text(), "feature\n")

    def test_a_reland_that_conflicts_says_how_to_undo_it_by_hand(self):
        self.started()
        self.write(self.wt / "feature.txt", "feature\n")
        self.commit(self.wt, "Feature (#1)")
        self.tasks("land", "--json", "1")
        revert = self.tasks("unland", "--json", "1")["head"]
        self.write(self.repo / "feature.txt", "someone else's\n")
        self.commit(self.repo, "Someone else's feature.txt")
        before = self.git(self.repo, "rev-parse", "HEAD")
        err = self.tasks("land", "1", ok=False).stderr
        self.assertIn("conflicts with what came after it in: feature.txt", err)
        self.assertIn("git merge dev", err)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), before)
        # As it says: merge dev, revert the unland, resolve; then it lands once, with no second reland
        full = self.git(self.repo, "rev-parse", revert)
        self.assertIn(f"git revert {full}", err)
        merge(self, self.wt, "dev")
        run(self, self.wt, "revert", "--no-edit", full)
        self.write(self.wt / "feature.txt", "feature\nsomeone else's\n")
        self.git(self.wt, "add", "feature.txt")
        run(self, self.wt, "revert", "--continue")
        out = self.tasks("land", "--json", "1")
        self.assertTrue(out["landed"])
        self.assertFalse(any("Reland" in c for c in out["commits"]))
        self.assertEqual((self.repo / "feature.txt").read_text(), "feature\nsomeone else's\n")

    def test_an_ignored_file_in_the_checkout_stops_it(self):
        # 5_ignored.py: the branch adds a file at an ignored path, and the merge overwrote the private one there
        self.write(self.repo / ".gitignore", "local.lua\n")
        self.commit(self.repo, "Ignore")
        self.write(self.repo / "local.lua", "MY PRIVATE SETTINGS\n")
        self.started()
        self.write(self.wt / ".gitignore", "")
        self.write(self.wt / "local.lua", "-- example\n")
        self.commit(self.wt, "Ship an example local.lua (#1)")
        before = self.git(self.repo, "rev-parse", "HEAD")
        err = self.tasks("land", "1", ok=False).stderr
        self.assertIn("didn't take task/1", err)
        self.assertIn("local.lua", err)
        self.assertEqual((self.repo / "local.lua").read_text(), "MY PRIVATE SETTINGS\n")
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), before)


def run(test, where, *argv):
    """git that may stop (a merge or revert with a conflict): its result unchecked, the editor never opened"""
    return subprocess.run(["git", "-C", str(where), *argv], capture_output=True, text=True,
                          env=dict(test.env, GIT_EDITOR="true"), timeout=30)


def merge(test, where, rev):
    run(test, where, "merge", "-q", "--no-edit", rev)


if __name__ == "__main__":
    unittest.main()
