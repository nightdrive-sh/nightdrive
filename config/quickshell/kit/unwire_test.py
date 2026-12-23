#!/usr/bin/env python3
"""unwire.py runs a command with arguments whose names aren't UTF-8 (#4900):
`.github/ci/check.py --test config/quickshell/kit/unwire_test.py`."""

import os
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import quote_from_bytes

UNWIRE = [sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "unwire.py")]


class Unwire(unittest.TestCase):
    def test_runs_the_command_with_the_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            odd = os.fsencode(tmp) + b"/100%\xe9"
            os.mkdir(odd)
            script = b'[ -d "$1" ] && printf %s "$1"'
            out = subprocess.run([*UNWIRE, "sh", "-c", quote_from_bytes(script), "-", quote_from_bytes(odd)],
                                 capture_output=True)
            self.assertEqual((out.returncode, out.stdout), (0, odd))

    def test_the_command_gets_sigpipe_back(self):
        """Python ignores SIGPIPE, and exec would pass that on to the terminal's shell (found in review)"""
        out = subprocess.run([*UNWIRE, "grep", "SigIgn", "/proc/self/status"], capture_output=True, text=True)
        ignored = int(out.stdout.split()[1], 16)
        self.assertFalse(ignored & (1 << 12), "SIGPIPE ignored")      # bit signal-1


if __name__ == "__main__":
    unittest.main()
