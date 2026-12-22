#!/usr/bin/env python3
"""A test window's program is known, and ends, whatever it does to its environment and its parents (#5747)."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import testwin_proc as tp  # noqa: E402

NAME = "TESTWIN-5747"
LUA_MODULE = os.path.join(HERE, "..", "test-process.lua")
SOON = 10       # s for a process to start or go
# Writes over its environment as Chromium's process title does (env_start and env_end of proc(5)'s stat), then waits
CLOBBER = """
import ctypes, sys, time
f = open("/proc/self/stat").read().rpartition(")")[2].split()
start, end = int(f[47]), int(f[48])
ctypes.memset(start, 0, end - start)
open(sys.argv[1], "w").write(str(__import__("os").getpid()))
time.sleep(60)
"""
# A daemon with nothing in its environment: a session of its own, its parent gone
DAEMON = 'env -i setsid sh -c \'echo $$ >"$1.new"; mv "$1.new" "$1"; %s exec sleep 60\' sh "$1" & %s'


def wait_for(what):
    end = time.monotonic() + SOON
    while time.monotonic() < end:
        got = what()
        if got:
            return got
        time.sleep(0.02)
    raise AssertionError("it didn't come in time")


def gone(pid):
    st = tp.stat(pid)
    return st is None or st[0] in "ZX"


class FakeProc(unittest.TestCase):
    def setUp(self):
        self.proc = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.proc)

    def add(self, pid, parent, env=b"", name="sh", state="S"):
        os.makedirs(f"{self.proc}/{pid}")
        with open(f"{self.proc}/{pid}/environ", "wb") as f:
            f.write(env)
        with open(f"{self.proc}/{pid}/stat", "w") as f:
            f.write(f"{pid} ({name}) {state} {parent} 1 1 0\n")

    def test_the_nearest_ancestor_with_the_variable(self):
        self.add(10, 1, b"A=1\0NIGHTDRIVE_TESTWIN=TESTWIN-1\0")
        self.add(11, 10, b"\0" * 40, name="a) S 1 (b")
        self.add(12, 11, b"B=2\0")
        self.add(13, 12, b"NIGHTDRIVE_TESTWIN=TESTWIN-2\0")
        self.add(20, 1, b"NOT_NIGHTDRIVE_TESTWIN=x\0")
        names = {p: tp.test_name(p, self.proc) for p in (10, 11, 12, 13, 20, 99, 0, -1)}
        self.assertEqual(names, {10: "TESTWIN-1", 11: "TESTWIN-1", 12: "TESTWIN-1", 13: "TESTWIN-2",
                                 20: None, 99: None, 0: None, -1: None})

    def test_descendants(self):
        for pid, parent, state in ((10, 1, "S"), (11, 10, "S"), (12, 11, "R"), (13, 10, "Z"), (20, 1, "S")):
            self.add(pid, parent, state=state)
        self.assertEqual(tp.descendants(10, self.proc), [11, 12])


class Keeper(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.file = os.path.join(self.tmp, "pid")

    def keep(self, *cmd):
        """cmd as testwin starts it."""
        p = subprocess.Popen([sys.executable, "-I", tp.__file__, *cmd], env={**os.environ, tp.VARIABLE: NAME},
                             start_new_session=True, stderr=subprocess.PIPE, text=True)
        self.addCleanup(p.stderr.close)
        self.addCleanup(p.wait)
        self.addCleanup(lambda: p.poll() is None and tp.send(signal.SIGKILL, [*tp.descendants(p.pid), p.pid]))
        return p

    def pid(self):
        def read():
            try:
                with open(self.file) as f:
                    return int(f.read() or 0)
            except OSError:
                return 0
        return wait_for(read)

    def daemon(self, ignore="", after="sleep 60"):
        p = self.keep("sh", "-c", DAEMON % (ignore, after), "sh", self.file)
        return p, self.pid()

    def assertKnown(self, pid):
        self.assertIsNone(tp.variable(pid))
        self.assertEqual(tp.test_name(pid), NAME)
        if shutil.which("lua"):
            said = subprocess.run(["lua", "-e", f'print(dofile("{LUA_MODULE}").name({pid}))'], capture_output=True,
                                  text=True, timeout=SOON)
            self.assertEqual(said.stdout.strip(), NAME, said.stderr)

    def test_an_environment_written_over(self):
        self.keep(sys.executable, "-I", "-c", CLOBBER, self.file)
        self.assertKnown(self.pid())

    def test_a_daemon(self):
        p, pid = self.daemon()
        self.assertKnown(pid)
        self.assertNotEqual(os.getsid(pid), p.pid)

    def test_an_orphan_is_adopted(self):
        # The daemon's parent (a shell in the background) ends, and the program itself goes on
        p = self.keep("sh", "-c", f"sh -c '{DAEMON.replace(chr(39), chr(39) + chr(92) + chr(39) * 2) % ('', 'exit')}'"
                      ' sh "$1"; exec sleep 60', "sh", self.file)
        pid = self.pid()
        wait_for(lambda: tp.stat(pid)[1] == p.pid)
        self.assertKnown(pid)

    def test_not_others(self):
        self.assertIsNone(tp.test_name(os.getpid()))

    def test_close_ends_a_daemon_too(self):
        for ignore in ("", 'trap "" TERM;'):
            with self.subTest(ignore=ignore):
                p, pid = self.daemon(ignore)
                os.killpg(p.pid, signal.SIGTERM)
                p.wait(tp.KILL_AFTER + tp.REST_GRACE + SOON)
                self.assertTrue(gone(pid))
                os.unlink(self.file)

    def test_sigterm_once_to_the_program(self):
        # To the keeper alone or to its group: once to the program, in time to save, in a session of its own or not
        count = 'trap "echo x >>$1.term" TERM; echo $$ >"$1"; for i in 1 2 3 4 5; do sleep 0.1; done; ' \
                'until [ -e "$1.term" ]; do sleep 0.1; done; sleep 0.3; exit 7'
        for end in (os.kill, os.killpg):
            for own in ((), ("setsid", "-w")):
                with self.subTest(end=end.__name__, own=own):
                    p = self.keep(*own, "sh", "-c", count, "sh", self.file)
                    self.pid()
                    end(p.pid, signal.SIGTERM)
                    p.wait(tp.KILL_AFTER + SOON)
                    with open(self.file + ".term") as f:
                        self.assertEqual(f.read(), "x\n")
                    os.unlink(self.file)
                    os.unlink(self.file + ".term")

    def test_the_program_goes_with_a_killed_keeper(self):
        p = self.keep("sh", "-c", 'echo $$ >"$1"; exec sleep 60', "sh", self.file)
        pid = self.pid()
        p.kill()
        wait_for(lambda: gone(pid))

    def test_a_program_that_ignores_sigterm(self):
        p = self.keep("sh", "-c", 'trap "" TERM; echo $$ >"$1"; while :; do sleep 0.1; done', "sh", self.file)
        pid = self.pid()
        os.killpg(p.pid, signal.SIGTERM)
        self.assertEqual(p.wait(tp.KILL_AFTER + SOON), 128 + signal.SIGKILL)
        self.assertTrue(gone(pid))

    def test_nothing_stays_after_the_program(self):
        p, pid = self.daemon(after="sleep 0.5; exit 3")
        self.assertEqual(p.wait(SOON), 3)
        self.assertTrue(gone(pid))

    def test_exit_codes(self):
        self.assertEqual(self.keep("true").wait(SOON), 0)
        self.assertEqual(self.keep("sh", "-c", "kill -9 $$").wait(SOON), 128 + 9)
        p = self.keep("/nonexistent/program")
        self.assertEqual(p.wait(SOON), 127)
        self.assertIn("/nonexistent/program: No such file", p.stderr.read())


if __name__ == "__main__":
    unittest.main()
