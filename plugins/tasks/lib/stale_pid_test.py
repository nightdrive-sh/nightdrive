#!/usr/bin/env python3
"""A run's pid files after a power cut or a crash (#4704): `.github/ci/check.py --test plugins/tasks/lib/stale_pid_test.py`.
SID.pid and SID.hold outlive the turn.py that wrote them, and another process may have its number by now: that one
must not make the run read as running (Do task refused, a message queued for good, a hold's "the turn began"), nor
get Stop's SIGTERM. A turn whose turn.py was killed before its end shows failed, "Interrupted", at its own time: in
Needs you and in the sessions bar, the first turn's too. Claude Code is work_test.py's fake."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import lost_test  # noqa: E402
import needs_you_test  # noqa: E402
import pid_check  # noqa: E402
import work_test  # noqa: E402

OTHER = "0b4b88fe-0000-4000-8000-000000000000"


def process(*argv):
    """A process that lives until the test ends: python with argv after it, as turn.py's command line reads"""
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)", *argv],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return started(p)


def started(p):
    """p once its command line is its own. Popen uses posix_spawn, which may come back before the exec is through: /proc
    then shows the parent's command line for a moment, then an empty one (#6053). A run's own pid file can't be read
    that early: turn.py and the mirror write it themselves, once they run."""
    end = time.monotonic() + 20
    while " ".join(got := pid_check._argv(p.pid) or []) != " ".join(p.args):       # joined, as ps gives it
        if time.monotonic() > end or p.poll() is not None:
            p.kill()
            p.wait()
            raise AssertionError(f"{p.args} didn't start: its command line is {got}")
        time.sleep(0.005)
    return p


class Check(unittest.TestCase):
    """pid_check alone: whose a pid is, and a file that names another's removed"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.ps = []

    def tearDown(self):
        for p in self.ps:
            p.kill()
            p.wait()
        self.tmp.cleanup()

    def start(self, *argv):
        self.ps.append(process(*argv))
        return self.ps[-1].pid

    def test_only_the_sessions_own_script(self):
        sid = "s1"
        self.assertTrue(pid_check.ours(self.start("/x/lib/turn.py", sid), sid))
        self.assertTrue(pid_check.ours(self.start("mirror.py", sid), sid))
        self.assertFalse(pid_check.ours(self.start("mirror.py", sid), sid, ("turn.py",)))
        self.assertFalse(pid_check.ours(self.start("/x/lib/turn.py", OTHER), sid), "another session's")
        self.assertFalse(pid_check.ours(self.start("/x/lib/myturn.py", sid), sid))
        self.assertFalse(pid_check.ours(self.start("turn.py", sid + "x"), sid))
        self.assertFalse(pid_check.ours(self.start(), sid), "any process")
        self.assertFalse(pid_check.ours(os.getpid(), sid))
        dead = self.start()
        self.ps[-1].kill()
        self.ps[-1].wait()
        self.assertFalse(pid_check.ours(dead, sid))
        self.assertFalse(pid_check.ours(1, sid), "another user's")

    def test_a_process_is_waited_for_until_it_reads_as_its_own(self):
        # What /proc says of one just started, in this order on a busy machine: the parent's, nothing, its own
        real, seen = pid_check._argv, []
        early = [[sys.executable, "-I", "stale_pid_test.py"], []]

        def argv(pid):
            seen.append(early[len(seen)] if len(seen) < len(early) else real(pid))
            return seen[-1]
        with mock.patch.object(pid_check, "_argv", argv):
            pid = self.start("mirror.py", "s1")
        self.assertEqual(seen[:2], early)
        self.assertEqual(seen[-1][-2:], ["mirror.py", "s1"])
        self.assertTrue(pid_check.ours(pid, "s1"))

    def test_without_proc(self):
        # A macOS host has no /proc: ps tells the command line instead
        self.addCleanup(setattr, pid_check, "PROC", pid_check.PROC)
        pid_check.PROC = str(self.dir / "none")
        self.assertTrue(pid_check.ours(self.start("/a b/turn.py", "s1"), "s1"))
        self.assertFalse(pid_check.ours(self.start("/a b/turn.py", OTHER), "s1"))
        self.assertFalse(pid_check.ours(self.start(), "s1"))

    def test_file_of_another_process_goes(self):
        pid, hold = self.dir / "s1.pid", self.dir / "s1.hold"
        foreign = self.start()
        pid.write_text(f"{foreign}\n")
        hold.write_text(json.dumps({"pid": foreign, "tasks": []}))
        self.assertEqual(pid_check.pid(pid, "s1"), 0)
        self.assertIsNone(pid_check.read(hold, "s1"))
        self.assertEqual((pid.exists(), hold.exists()), (False, False))
        mine = self.start("turn.py", "s1")
        pid.write_text(f"{mine}\n")
        hold.write_text(json.dumps({"pid": mine, "tasks": [{"description": "server"}]}))
        self.assertEqual(pid_check.pid(pid, "s1"), mine)
        self.assertEqual(pid_check.read(hold, "s1")["tasks"], [{"description": "server"}])
        pid.write_text("")                      # half written: not judged
        self.assertEqual(pid_check.pid(pid, "s1"), 0)
        self.assertTrue(pid.exists())
        pid.write_text(f"{foreign}\n")          # kept when asked to (a run on another computer's mirror file)
        self.assertEqual(pid_check.pid(pid, "s1", clean=False), 0)
        self.assertTrue(pid.exists())


class Stale(lost_test.Base):
    def foreign(self):
        """Another program's process with the number the files name: not in the test's home, so settle leaves it"""
        p = subprocess.Popen(["sleep", "120"], stdin=subprocess.DEVNULL)
        self.addCleanup(lambda: (p.kill(), p.wait()))
        return p

    def leave(self, sid, pid):
        """The files a turn.py killed by a power cut left behind, its spec's start long past (one_run.alive)"""
        self.file(sid, ".pid").write_text(f"{pid}\n")
        self.file(sid, ".hold").write_text(json.dumps({"pid": pid, "tasks": [{"description": "dev server"}]}) + "\n")
        os.utime(self.file(sid, ".json"), (time.time() - 60,) * 2)

    def started(self):
        self.project()
        log = self.fakes()
        sid = self.tasks("start", "--json", "1")["session"]
        self.ended(sid, 1)
        return sid, log

    def test_do_task_and_a_message_start_a_turn(self):
        sid, log = self.started()
        other = self.foreign()
        self.leave(sid, other.pid)
        run = self.tasks("runs", "--json")[sid]
        self.assertEqual((run["running"], run["background"]), (False, []))
        self.assertEqual((self.file(sid, ".pid").exists(), self.file(sid, ".hold").exists()), (False, False))
        self.leave(sid, other.pid)
        self.tasks("start", "--json", "1")              # Do task / Continue: it used to say a turn runs
        self.assertEqual(len(self.calls(log, 2)), 2)
        self.ended(sid, 2)
        self.leave(sid, other.pid)
        out = self.tasks("say", "1", "NEXT")      # it used to wait in the queue, told "the turn began"
        self.assertEqual(self.calls(log, 3)[2]["argv"][-1], "NEXT", out)
        self.ended(sid, 3)
        self.assertEqual(self.waits(sid), [])
        self.assertIsNone(other.poll())

    def test_stop_leaves_another_process(self):
        sid, _ = self.started()
        for systemd in (False, True):
            with self.subTest(systemd=systemd):
                if systemd:
                    self.systemd()
                other = self.foreign()
                self.leave(sid, other.pid)
                self.assertIn("no turn running", self.tasks("stop", "1", ok=False).stderr)
                self.leave(sid, other.pid)
                # As the window's Stop calls it, whatever the page last showed
                subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(HERE)!r}); "
                                f"import runs; runs.stop({sid!r})"], env=self.env, check=True, timeout=30)
                time.sleep(0.3)
                self.assertIsNone(other.poll(), "Stop sent it SIGTERM")

    def test_a_killed_turn_shows_failed(self):
        self.project()
        self.fakes()
        self.env["FAKE_SLEEP"] = "30"
        sid = self.tasks("start", "--json", "1")["session"]          # its first turn: nothing before it
        self.until(self.file(sid, ".live").exists)
        began = next(e["at"] for e in self.events(sid) if e.get("type") == "nightdrive_turn")
        os.kill(int(self.file(sid, ".pid").read_text()), signal.SIGKILL)
        work_test.settle(self.home, 0)                                  # and its Claude: the power went
        run = self.until(lambda: (r := self.tasks("runs", "--json")[sid]) and not r["running"] and r)
        self.assertEqual((run["status"], run["message"], run["at"]), ("error", "Interrupted", began))
        rows = self.tasks("runs", "--sessions", "--json")
        self.assertIn(sid, [r["id"] for r in rows], rows)
        if needs_you_test.NODE:
            t = needs_you_test.task(session=sid, last="", seen={"last": "", "at": began + 1})
            st, needs = needs_you_test.status([["sessionState", t, [], {sid: run}],
                                               ["needsYou", t, {"kind": "failed", "last": "Interrupted"},
                                                needs_you_test.NOW]])
            self.assertEqual((st["kind"], st["last"]), ("failed", "Interrupted"))
            self.assertTrue(needs)

    def test_an_ended_turn_stays_as_it_ended(self):
        sid, _ = self.started()
        run = self.tasks("runs", "--json")[sid]
        self.assertEqual(run["status"], "done")


if __name__ == "__main__":
    unittest.main()
