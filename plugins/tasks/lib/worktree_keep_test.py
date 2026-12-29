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
        downs.unlink()      # landing took it down (#5849); one brought up since is the tidy's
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

    def test_renumbered_elsewhere_reaches_its_worktree(self):
        """The other computer renumbered this one's task, and the new number came in a merge: no duplicate here, the
        worktree and landings follow it by its UID all the same"""
        wt = self.made()
        self.py(f"""import re, store, numbering
_, path, _ = store.find("1")
path.write_text(re.sub(r"X-NIGHTDRIVE-NUMBER:1", "X-NIGHTDRIVE-NUMBER:5", path.read_text()))
numbering.after_pull([path])
""")
        self.assertEqual([r["number"] for r in self.tasks("worktrees", "--json")["worktrees"]], [5])
        self.assertIn("F (#1)", self.tasks("unland", "--card", "--json", "5")["Reverts"])
        self.assertIn("#5: landed", self.tasks("land", "--state", "5"))   # its landing is #5's
        self.tasks("done", "5")     # its own Done, by its new number, removes it
        self.assertFalse(wt.exists())

    def test_a_start_keeps_its_own_renumbered_worktree(self):
        """A done, landed task renumbered since its worktree was made, given a message: the start's tidy (but=its
        UID) leaves the folder its turn is about to work in"""
        wt = self.made()
        held = self.background(["sleep", "60"], cwd=wt)     # Done's own tidy must leave it for this test
        self.tasks("done", "1")
        held.kill()
        held.wait()
        self.py(f"""import re, store, numbering
_, path, _ = store.find("1")
path.write_text(re.sub(r"X-NIGHTDRIVE-NUMBER:1", "X-NIGHTDRIVE-NUMBER:5", path.read_text()))
numbering.after_pull([path])
import runs, ics, work
_, path, t = store.find("5")
t.put(ics.Line(work.SESSION, {{}}, "11111111-1111-4111-8111-111111111111"))
store.save(path, t)
runs.remember("11111111-1111-4111-8111-111111111111", dir={str(wt)!r})
print(work.tidy(but=t.get("UID")))
""")
        self.assertTrue(wt.is_dir(), "the start's tidy removed the worktree its turn was given")

    # 3. Made whole

    def test_git_cut_off_takes_what_it_started_along(self):
        """worktree add checks out in a git of its own: out of time, it goes too, not on writing"""
        mark = self.home / "child.pid"
        out = self.py(f"""import os, worktree
try:
    worktree.run(["sh", "-c", "sleep 30 & echo $! > {mark}; wait"], 1)
except Exception as e:
    print(type(e).__name__)
""")
        self.assertEqual(out, "TimeoutExpired")
        pid = int(mark.read_text())
        time.sleep(0.2)
        try:
            state = Path(f"/proc/{pid}/stat").read_text().split()[2]
        except (FileNotFoundError, ProcessLookupError):     # the latter: it ended between the open and the read
            state = "gone"
        self.assertIn(state, ("gone", "Z"))

    def test_a_kept_folder_half_made_isnt_taken(self):
        """A session's folder whose making was cut off (its marker left by a kill): made again, not worked in"""
        wt = Path(self.py(f"import worktree; print(worktree.ensure({str(self.repo)!r}, 1, {self.uid!r}))"))
        mark = wt.parent / f".{wt.name}.making"
        mark.write_text("resume\n")
        (wt / "a.txt").unlink()     # what a cut-off checkout leaves: files that look deleted
        got = self.py(f"""import store, work, runs
lst, _, t = store.find("1")
runs.remember("11111111-1111-4111-8111-111111111111", dir={str(wt)!r})
print(work.place(lst, "11111111-1111-4111-8111-111111111111", "", 1, uid=t.get("UID")))
""")
        self.assertEqual(got, str(wt))
        self.assertFalse(mark.exists())
        self.assertEqual(self.git(wt, "status", "--porcelain"), "")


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
