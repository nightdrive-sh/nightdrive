#!/usr/bin/env python3
"""What follows a log ends with `logs show -f` (cli.py end_together, #5906): stopped as the window opens another source,
and with a window that crashed. A quiet file's tail was left running for good."""
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parent / "cli.py"


def tails(path):
    """The tails on the file, by their command lines"""
    found = []
    for p in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            argv = p.read_bytes().split(b"\0")
        except OSError:
            continue
        if os.path.basename(argv[0]) == b"tail" and str(path).encode() in argv:
            found.append(int(p.parent.name))
    return found


class FollowEnds(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "quiet.log"
        self.log.write_text("one line\n")
        self.addCleanup(lambda: [os.kill(p, signal.SIGKILL) for p in tails(self.log)])

    def until(self, check):
        end = time.time() + 15
        while time.time() < end and not check():
            time.sleep(0.05)
        return check()

    def argv(self):
        return [sys.executable, str(CLI), "show", f"file:{self.log}", "-f", "--json"]

    def test_stopped(self):
        run = subprocess.Popen(self.argv(), stdout=subprocess.DEVNULL)
        self.addCleanup(run.kill)
        self.assertTrue(self.until(lambda: tails(self.log)))
        run.terminate()
        run.wait(10)
        self.assertTrue(self.until(lambda: not tails(self.log)))

    def test_its_window_crashed(self):
        window = subprocess.Popen([sys.executable, "-c", "import subprocess, sys; subprocess.run(sys.argv[1:])", *self.argv()],
                                  stdout=subprocess.DEVNULL, env=dict(os.environ, LOGS_WINDOW="1"))
        self.addCleanup(window.kill)
        self.assertTrue(self.until(lambda: tails(self.log)))
        window.kill()
        window.wait(10)
        self.assertTrue(self.until(lambda: not tails(self.log)))


if __name__ == "__main__":
    unittest.main()
