#!/usr/bin/env python3
"""A task's worktree kept while it is in use, whose it is after a renumbering, and made whole (#4698): run with
`.github/ci/check.py --test plugins/tasks/lib/worktree_keep_test.py`.

1. Tidy (worktree_tidy.py) leaves a worktree a process works in (Try's window, a held session's background
   command), and one whose task is starting (its start lock); a worktree git would refuse keeps its sandbox.
2. A task renumbered over the Hub (numbering.after_pull) keeps its worktree and landings under its new number: the
   task that has its old number sees none of them, and its Done doesn't remove them.
3. A worktree half made (git cut off by its time limit) or half removed (a read-only folder) isn't taken by the next
   run as it is: it is made again."""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import worktree_test  # noqa: E402


@unittest.skipUnless(shutil.which("git"), "needs git")
class Keep(unittest.TestCase):
    # Worktree's setUp calls setUp_, Work's: the same home, repo and task #1 as worktree_test's
    setUp_, tearDown, tasks, git, write, commit = (getattr(worktree_test.Worktree, n) for n in (
        "setUp_", "tearDown", "tasks", "git", "write", "commit"))

    def setUp(self):
        worktree_test.Worktree.setUp(self)
        self.uid = self.tasks("show", "--json", "1")["id"]
        self.procs = []
        self.addCleanup(lambda: [p.kill() for p in self.procs])

    def py(self, code, ok=True):
        """code run in this test's home, with Tasks' lib importable; its stdout"""
        p = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(HERE)!r})\n" + code],
                           capture_output=True, text=True, env=self.env, timeout=60)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip() if ok else p

    def made(self, n=1, uid=None):
        """Task n's worktree with a commit of its own, landed"""
        uid = self.uid if uid is None else uid
        wt = Path(self.py(f"import worktree; print(worktree.ensure({str(self.repo)!r}, {n}, {uid!r}))"))
        self.write(wt / f"f{n}.txt", "f\n")
        self.commit(wt, f"F (#{n})")
        self.tasks("land", str(n))
        return wt

    def background(self, argv, cwd=None):
        p = subprocess.Popen(argv, cwd=cwd, env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        self.procs.append(p)
        return p

    # 1. In use

    def test_a_process_working_in_it_keeps_it(self):
        """Try's window (qs -p, started in the worktree) or a held session's background command"""
        wt = self.made()
        held = self.background(["sleep", "60"], cwd=wt)
        self.tasks("done", "1")
        self.assertTrue(wt.is_dir(), "removed under a process working in it")
        self.assertEqual(self.tasks("worktrees", "--tidy", "--json")["removed"], [])
        held.kill()
        held.wait()
        self.assertEqual(self.tasks("worktrees", "--tidy", "--json")["removed"], [1])
        self.assertFalse(wt.exists())

    def test_a_task_starting_keeps_it(self):
        """Its start lock held (a start reads its folder, then launches): tidy leaves it, without waiting"""
        wt = self.made()
        flag = self.home / "holding"
        self.background([sys.executable, "-c", f"""import sys, time, pathlib; sys.path.insert(0, {str(HERE)!r})
import one_run, store
with one_run.starting(store.find("1")[2]):
    pathlib.Path({str(flag)!r}).touch()
    time.sleep(60)
"""])
        for _ in range(100):
            if flag.exists():
                break
            time.sleep(0.1)
        started = time.monotonic()
        self.tasks("done", "1")
        self.assertLess(time.monotonic() - started, 20, "tidy waited for the start lock")
        self.assertTrue(wt.is_dir(), "removed while its task was starting")
        self.procs[-1].send_signal(signal.SIGKILL)
        self.procs[-1].wait()
        self.assertEqual(self.tasks("worktrees", "--tidy", "--json")["removed"], [1])

    def test_one_git_refuses_keeps_its_sandbox(self):
        """The sandbox goes down only once the worktree will go: an untracked file keeps both"""
        downs = self.home / "downs"
        (self.repo / "config/sandbox").mkdir(parents=True)
        self.write(self.repo / "config/sandbox/sandbox", "#\n")
        (self.repo / "bin").mkdir()
        self.write(self.repo / "bin/nightdrive", f"#!/bin/sh\necho down >> {downs}\n")
        (self.repo / "bin/nightdrive").chmod(0o755)
        self.commit(self.repo, "Sandbox")
        wt = self.made()
        self.write(wt / "scratch.txt", "mine\n")
        self.tasks("done", "1")
        kept = self.tasks("worktrees", "--tidy", "--json")
        self.assertTrue(wt.is_dir())
        self.assertIn("changes of its own", kept["worktrees"][0]["kept"])
        self.assertFalse(downs.exists(), "its sandbox was taken down though the worktree stays")
        (wt / "scratch.txt").unlink()
        self.assertEqual(self.tasks("worktrees", "--tidy", "--json")["removed"], [1])
        self.assertEqual(downs.read_text(), "down\n")

    # 2. Renumbered

    def test_a_renumbered_task_keeps_its_worktree(self):
        """Another computer's older task came with #1: this one moves to #2 and its worktree with it"""
        wt = self.made()
        self.write(wt / "more.txt", "m\n")
        self.commit(wt, "More (#1)")    # waits to land
        out = json.loads(self.py(f"""import json, re, store, numbering
_, path, _ = store.find("1")
body = path.read_text()
other = re.sub(r"UID:.*", "UID:other-computer", body).replace("Redesign Tasks", "Their task")
other = re.sub(r"CREATED:\\d{{8}}", "CREATED:20200101", other)
o = path.with_name("other-computer.ics")
o.write_text(other)
print(json.dumps([str(p) == str(path) for p in numbering.after_pull([o])]))
"""))
        self.assertEqual(out, [True])
        self.assertEqual(self.tasks("show", "--json", "2")["id"], self.uid)
        self.assertIn("nothing", self.tasks("land", "--state", "1"))
        self.assertIn("More (#1)", self.tasks("land", "--state", "2"))
        listed = self.tasks("worktrees", "--json")["worktrees"]
        self.assertEqual([(r["number"], r["branch"]) for r in listed], [(2, "task/1")])
        # Its landing went with it: unland is #2's, and #1 has none
        self.assertIn("no landing", self.tasks("unland", "--card", "1", ok=False).stderr)
        self.assertIn("F (#1)", self.tasks("unland", "--card", "--json", "2")["Reverts"])
        # The other task's Done leaves it; a run of the other task here doesn't take it
        self.tasks("done", "1")
        self.assertTrue(wt.is_dir())
        p = self.py(f"import worktree; worktree.ensure({str(self.repo)!r}, 1, 'other-computer')", ok=False)
        self.assertIn("renumbered", p.stderr)
        # Its own lands and goes
        self.tasks("land", "2")
        self.tasks("done", "2")
        self.assertFalse(wt.exists())
        self.assertNotIn("task/1", self.git(self.repo, "branch", "--list"))

    # 3. Made whole

    def test_a_cut_off_add_is_made_again(self):
        """git's time limit cut worktree add off: nothing of it is left for the next run"""
        self.write(self.repo / ".gitattributes", "*.big filter=slow\n")
        for name in ("0.big", "b.txt", "zz.big"):
            self.write(self.repo / name, "x\n")
        self.commit(self.repo, "Files")
        self.git(self.repo, "config", "filter.slow.smudge", "sleep 2; cat")
        self.git(self.repo, "config", "filter.slow.clean", "cat")
        p = self.py(f"import worktree; worktree.LONG_S = 1; worktree.ensure({str(self.repo)!r}, 1, {self.uid!r})",
                    ok=False)
        self.assertIn("took longer", p.stderr)
        wt = self.home / ".local/share/nightdrive/worktrees/dotfiles-1"
        self.assertFalse(wt.exists())
        self.assertEqual(self.git(self.repo, "branch", "--list", "task/1"), "")
        got = self.py(f"import worktree; print(worktree.ensure({str(self.repo)!r}, 1, {self.uid!r}))")
        self.assertEqual(got, str(wt))
        self.assertEqual(self.git(wt, "status", "--porcelain"), "")
        self.assertTrue((wt / "zz.big").is_file())

    def test_a_remove_stopped_halfway_is_finished(self):
        """git let it go and stopped on a read-only folder (Go's module cache): the rest goes too"""
        self.write(self.repo / ".gitignore", "cache/\n")
        self.commit(self.repo, "Ignore")
        wt = Path(self.py(f"import worktree; print(worktree.ensure({str(self.repo)!r}, 1, {self.uid!r}))"))
        (wt / "cache/mod").mkdir(parents=True)
        self.write(wt / "cache/mod/a.go", "x")
        os.chmod(wt / "cache/mod", 0o555)
        self.addCleanup(lambda: os.path.isdir(wt / "cache/mod") and os.chmod(wt / "cache/mod", 0o755))
        self.assertEqual(self.py(f"import worktree; print(repr(worktree.remove({str(wt)!r}, 1)))"), "''")
        self.assertFalse(wt.exists())
        self.assertEqual(self.py("import worktree; print(worktree.every())"), "[]")

    def test_a_folder_git_doesnt_know_is_set_aside(self):
        """Its .git points nowhere: set aside, not taken, not deleted"""
        wt = Path(self.py(f"import worktree; print(worktree.ensure({str(self.repo)!r}, 1, {self.uid!r}))"))
        self.write(wt / "left.txt", "l\n")
        shutil.rmtree(self.repo / ".git/worktrees/dotfiles-1")
        got = self.py(f"import worktree; print(worktree.ensure({str(self.repo)!r}, 1, {self.uid!r}))")
        self.assertEqual(got, str(wt))
        self.assertEqual(self.git(wt, "status", "--porcelain"), "")
        aside = list((wt.parent / ".broken").iterdir())
        self.assertEqual(len(aside), 1)
        self.assertTrue((aside[0] / "left.txt").is_file())


if __name__ == "__main__":
    unittest.main()
