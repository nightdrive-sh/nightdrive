#!/usr/bin/env python3
"""A landing's bookkeeping (#4699, review #4655): `.github/ci/check.py --test plugins/tasks/lib/land_record_test.py`.
A Land killed right after its merge is still recorded (Unland takes it back), the window's Land finishes and leaves
the task Ready when the window that ran it goes, two Lands into one repo at once both land, and a landed.json that
can't be read isn't written over. A git hook (post-merge) holds the Land just after its merge, where the window's
reload killed it."""

import json
import os
import shutil
import signal
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import worktree_test  # noqa: E402


@unittest.skipUnless(shutil.which("git"), "needs git")
class LandRecord(worktree_test.Worktree):
    # Its own tests only: the base's run in worktree_test.py
    locals().update({k: None for k in dir(worktree_test.Worktree) if k.startswith("test_")})

    def to_land(self, n=1, name="b.txt"):
        """Task n started, with a commit in its worktree to land"""
        if n > 1:
            self.tasks("add", "--list", "Nightdrive", "--", f"Task {n}")
            self.tasks("start", "--json", str(n))
        else:
            self.started()
        wt = self.wt.with_name(f"dotfiles-{n}")
        self.write(wt / name, f"{n}\n")
        self.commit(wt, f"Work (#{n})")
        return wt

    def held_after_merge(self):
        """The checkout's post-merge hook: it says it has come (the file merged) and waits there"""
        hook = self.repo / ".git/hooks/post-merge"
        hook.write_text(f"#!/bin/sh\ntouch '{self.home}/merged'\nsleep 30\n")
        hook.chmod(0o755)
        return self.home / "merged"

    def land(self, *argv, apart=False):
        env = dict(self.env, **({"NIGHTDRIVE_TASKS_APART": "1"} if apart else {}))
        return subprocess.Popen([sys.executable, str(HERE / "cli.py"), "land", "--json", *argv], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)

    def state(self):
        """Tasks' state folder, landed.json's"""
        return Path(self.env.get("XDG_STATE_HOME") or self.home / ".local/state") / "nightdrive/tasks"

    def test_a_land_killed_after_its_merge_can_be_taken_back(self):
        # 17_reload_kills.py: the merge stood, but nothing recorded it: "has no landing to take back"
        self.to_land()
        merged = self.held_after_merge()
        p = self.land("1", apart=True)     # the process doing the work itself, as when the whole group dies
        self.until(merged.exists)
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        self.assertEqual(self.git(self.repo, "log", "-1", "--format=%s"), "Work (#1)")
        (self.repo / ".git/hooks/post-merge").unlink()
        self.assertEqual(self.tasks("land", "--state", "--json", "1")["state"], "landed")
        out = self.tasks("unland", "--json", "1")
        self.assertEqual([c.split(" ", 1)[1] for c in out["reverted"]], ["Work (#1)"])
        self.assertFalse((self.repo / "b.txt").exists())

    def test_the_windows_land_finishes_when_the_window_goes(self):
        # Tasks' window reloads when a landing changes its QML, and its Land was its child: the task wasn't Ready
        self.to_land()
        merged = self.held_after_merge()
        (self.repo / ".git/hooks/post-merge").write_text(f"#!/bin/sh\ntouch '{self.home}/merged'\nsleep 1\n")
        p = self.land("--ready", "1")
        self.until(merged.exists)
        p.kill()            # the caller only: the landing goes on in a session of its own
        p.communicate()
        row = self.until(lambda: next((r for r in self.tasks("list", "--json", "--view", "all")["tasks"]
                                       if r["number"] == 1 and r.get("ready")), None))
        self.assertTrue(row["ready"])
        self.assertEqual(self.tasks("land", "--state", "--json", "1")["state"], "landed")

    def test_the_caller_gets_the_landings_output(self):
        self.to_land()
        p = self.land("--ready", "1")      # through its process apart
        out, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 0, err)
        self.assertTrue(json.loads(out)["landed"])
        self.assertIn("nothing that dev doesn't have", self.tasks("land", "1"))

    def test_two_lands_into_one_repo_both_land(self):
        # 15_same_repo.py: the second's fast-forward stopped on git's "Diverging branches"
        for n in (1, 2, 3):
            self.to_land(n, f"f{n}.txt")
        ps = [self.land(str(n)) for n in (1, 2, 3)]
        for p in ps:
            out, err = p.communicate(timeout=120)
            self.assertEqual(p.returncode, 0, err)
            self.assertTrue(json.loads(out)["landed"])
        log = self.git(self.repo, "log", "--format=%s").splitlines()
        self.assertEqual(sorted(log[:3]), ["Work (#1)", "Work (#2)", "Work (#3)"])
        for n in (1, 2, 3):
            self.assertEqual(self.tasks("land", "--state", "--json", str(n))["state"], "landed")

    def test_a_record_that_cant_be_read_isnt_written_over(self):
        # 16_record_race.py: a torn landed.json was read as empty, and the next landing left only itself
        self.to_land()
        state = self.state()
        state.mkdir(parents=True, exist_ok=True)
        torn = '{"9": [{"checkout": "/c"'
        (state / "landed.json").write_text(torn)
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.assertIn("is broken", self.tasks("land", "1", ok=False).stderr)
        self.assertEqual((state / "landed.json").read_text(), torn)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)    # nothing landed unrecorded

    def test_writers_at_once_keep_every_landing(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import landing\n"
                "for k in range(15): landing.record(int(sys.argv[2]), dict(checkout='/c', base='dev', before='a',"
                " full=f'{sys.argv[2]}-{k}', commits=['c']))")
        ps = [subprocess.Popen([sys.executable, "-c", code, str(HERE), str(n)], env=self.env, stderr=subprocess.PIPE,
                               text=True) for n in (1, 2, 3, 4)]
        for p in ps:
            self.assertEqual(p.wait(timeout=60), 0, p.stderr.read())
        kept = json.loads((self.state() / "landed.json").read_text())
        self.assertEqual(sum(len(r) for r in kept.values()), 60)


if __name__ == "__main__":
    unittest.main()
