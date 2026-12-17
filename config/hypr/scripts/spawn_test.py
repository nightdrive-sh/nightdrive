#!/usr/bin/env python3
"""spawn() reaps its child (#3657): `.github/ci/check.py --test config/hypr/scripts/spawn_test.py`.

Nothing here races the reap thread or depends on how fast a loaded machine runs (#3784): each test waits for a state
(gone, a zombie, the thread done) with a generous ceiling instead of sleeping a fixed time or timing the call.
"""
import os
import subprocess
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from spawn import spawn  # noqa: E402

CEILING = 30  # seconds: only a failing test waits this long, so it can be generous for a loaded CI runner


def state(pid):
    """The child's state letter from /proc (Z for a zombie), or None once it is gone."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0]
    except (FileNotFoundError, ProcessLookupError):
        # ProcessLookupError (ESRCH): the reap thread took the child between our open() and read().
        return None


def wait_for(cond):
    end = time.monotonic() + CEILING
    while not cond() and time.monotonic() < end:
        time.sleep(0.01)
    return cond()


def reaper(pid):
    """spawn()'s reap thread for pid (by the name it gives it), or None once it has finished."""
    return next((t for t in threading.enumerate() if t.name == f"reap-{pid}"), None)


@unittest.skipUnless(os.path.isdir("/proc/self"), "needs /proc")
class SpawnTest(unittest.TestCase):
    def test_child_is_reaped_without_wait(self):
        p = spawn(["true"], stdout=subprocess.DEVNULL)
        self.assertTrue(wait_for(lambda: state(p.pid) is None), "the exited child stayed as a zombie")
        # The child leaves /proc inside waitpid(); Popen sets returncode just after, so wait for the thread too.
        t = reaper(p.pid)
        if t:
            t.join(CEILING)
        self.assertEqual(p.returncode, 0)

    def test_bare_popen_leaves_a_zombie(self):
        # The control: what spawn() fixes. Popen's own reaping only runs at the next Popen, so none follows here.
        p = subprocess.Popen(["true"])
        self.assertTrue(wait_for(lambda: state(p.pid) == "Z"), f"state {state(p.pid)!r}, not a zombie")
        p.wait()

    def test_returns_at_once(self):
        # A child that would run for a minute is still running when spawn() returns: it didn't wait for it.
        p = spawn(["sleep", "60"])
        self.assertIsNone(p.returncode)
        self.assertNotIn(state(p.pid), (None, "Z"))
        p.kill()
        self.assertTrue(wait_for(lambda: state(p.pid) is None), "the killed child stayed as a zombie")


if __name__ == "__main__":
    unittest.main()
