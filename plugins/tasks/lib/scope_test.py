#!/usr/bin/env python3
"""A session's terminal starts outside its caller's unit (#5507, scope.py): run with `.github/ci/check.py --test
plugins/tasks/lib/scope_test.py`. The PM's tasks_run terminal:true opened a kitty inside the PM's turn unit, and
systemd killed it when the turn ended. With the user's systemd the command goes through `systemd-run --user --scope`
(the caller's environment kept); without it (a throwaway home) it runs as given. The real move into a scope needs the
user's manager, which no test reaches: checked by hand, the terminal's process sits in app.slice/run-….scope.
work.terminal starts its terminal this way (asserted on work.py's source, as handoff_test's fake terminal runs in CI
without a manager)."""

import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import scope  # noqa: E402


class Scope(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def manager(self):
        (self.run / "systemd").mkdir(exist_ok=True)
        (self.run / "systemd/private").touch()

    def apart(self, argv, which="/usr/bin/systemd-run"):
        with mock.patch.object(scope.shutil, "which", return_value=which), \
                mock.patch.dict(scope.os.environ, {"XDG_RUNTIME_DIR": str(self.run)}, clear=True):
            return scope.apart(argv)

    def test_a_scope_of_its_own(self):
        self.manager()
        out = self.apart(["terminal-or-claude", "--dir", "/x", "--", "Go"])
        self.assertEqual(out[:3], ["systemd-run", "--user", "--scope"])     # a scope keeps the caller's environment
        self.assertIn("--slice=app.slice", out)
        self.assertEqual(out[out.index("--") + 1:], ["terminal-or-claude", "--dir", "/x", "--", "Go"])

    def test_as_given_without_a_manager(self):
        self.assertEqual(self.apart(["t", "a"]), ["t", "a"])                # no socket: a test's home, a container
        self.manager()
        self.assertEqual(self.apart(["t"], which=None), ["t"])               # no systemd-run
        with mock.patch.dict(scope.os.environ, {}, clear=True):
            self.assertEqual(scope.apart(["t"]), ["t"])                     # no XDG_RUNTIME_DIR

    def test_start_returns_when_it_ends(self):
        # A systemd-run that fails (or ends) isn't waited for the whole MOVED_WAIT
        fake = self.run / "systemd-run"
        fake.write_text("#!/bin/sh\nexit 1\n")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        self.manager()
        with mock.patch.object(scope.shutil, "which", return_value=str(fake)), \
                mock.patch.dict(scope.os.environ, {"XDG_RUNTIME_DIR": str(self.run),
                                                   "PATH": f"{self.run}{os.pathsep}/usr/bin:/bin"}, clear=True):
            t = time.monotonic()
            p = scope.start(["true"])
            self.assertLess(time.monotonic() - t, scope.MOVED_WAIT)
            p.wait()

    def test_work_terminal_uses_it(self):
        src = (HERE / "work.py").read_text(encoding="utf-8")
        body = src[src.index("def _terminal("):src.index("\ndef say(")]
        self.assertIn("scope.start(argv", body)
        self.assertNotIn("subprocess.Popen(", body)


if __name__ == "__main__":
    unittest.main()
