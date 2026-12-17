#!/usr/bin/python3 -I
"""Stopping a search stops fd and rg too (#4723): Search.qml sends the helper SIGTERM at every letter typed, and the
default handler ended Python before its finally, so fd or rg went on alone through the whole home. A fake fd and rg
(sleeping) stand in for them; the helper is stopped with SIGTERM, and with SIGKILL, which no handler sees."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SLEEP = shutil.which("sleep")


def alive(pid):
    """Running, not a zombie waiting for whoever adopted it"""
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


@unittest.skipUnless(SLEEP and sys.platform.startswith("linux"), "needs sleep and Linux's /proc")
class Stop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = Path(self.tmp.name)
        self.pidfile = self.bin / "pid"
        for name in ("fd", "rg"):
            p = self.bin / name
            p.write_text(f"#!/bin/sh\necho $$ > {self.pidfile}\nexec {SLEEP} 47\n")
            p.chmod(0o755)

    def tearDown(self):
        if self.pidfile.exists():
            try:
                os.kill(int(self.pidfile.read_text()), signal.SIGKILL)
            except (OSError, ValueError):
                pass
        self.tmp.cleanup()

    def stopped(self, script, sig):
        env = dict(os.environ, PATH=str(self.bin))
        helper = subprocess.Popen([sys.executable, "-I", str(HERE / script), self.tmp.name, "x"], env=env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                if self.pidfile.exists() and self.pidfile.read_text().strip():
                    break
                time.sleep(0.05)
            child = int(self.pidfile.read_text())
            self.assertTrue(alive(child))
            helper.send_signal(sig)
            helper.wait(5)
        finally:
            if helper.poll() is None:
                helper.kill()
                helper.wait()
        for _ in range(40):
            if not alive(child):
                return True
            time.sleep(0.05)
        return False

    def test_fd_stops_with_search_on_sigterm(self):
        self.assertTrue(self.stopped("search.py", signal.SIGTERM))

    def test_fd_stops_with_search_on_sigkill(self):
        self.assertTrue(self.stopped("search.py", signal.SIGKILL))

    def test_rg_stops_with_grep_on_sigterm(self):
        self.assertTrue(self.stopped("grep.py", signal.SIGTERM))

    def test_rg_stops_with_grep_on_sigkill(self):
        self.assertTrue(self.stopped("grep.py", signal.SIGKILL))


if __name__ == "__main__":
    unittest.main()
