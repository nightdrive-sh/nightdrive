"""Companion's server restarted by link.sh only when its code is newer than its start and nothing else runs under it
(stale_server.py, #6197). systemctl is a stand-in.

    .github/ci/check.py --test config/companion/lib/stale_server_test.py
"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stale_server  # noqa: E402


class StaleServer(unittest.TestCase):
    def run_it(self, changed, procs="10\n", state="active"):
        """What it printed and whether it restarted, with the server started at 2000"""
        with tempfile.TemporaryDirectory() as d:
            for name, at in (("server.py", 1000), ("sharedjs.py", changed), ("sharedjs_test.py", 9000)):
                open(os.path.join(d, name), "w").close()
                os.utime(os.path.join(d, name), (at, at))
            os.mkdir(os.path.join(d, "unit"))
            with open(os.path.join(d, "unit/cgroup.procs"), "w") as f:
                f.write(procs)
            calls = []

            def systemctl(argv, **kw):
                calls.append(argv[2])
                return mock.Mock(returncode=0, stdout=f"ActiveState={state}\nExecMainStartTimestamp=@2000\nControlGroup=/unit\n")
            out, newest = io.StringIO(), stale_server.newest
            with mock.patch.object(stale_server.subprocess, "run", systemctl), mock.patch.object(stale_server, "CGROUPS", d), \
                    mock.patch.object(stale_server, "newest", lambda: newest(d)), contextlib.redirect_stdout(out):
                stale_server.main()
            return out.getvalue(), "try-restart" in calls

    def test_new_code_restarts(self):
        said, restarted = self.run_it(3000)
        self.assertTrue(restarted)
        self.assertIn("restarted", said)

    def test_the_same_code_or_no_server_is_left_alone(self):
        self.assertEqual(self.run_it(1000), ("", False))
        self.assertEqual(self.run_it(3000, state="inactive"), ("", False))

    def test_what_was_started_from_it_is_not_ended(self):
        said, restarted = self.run_it(3000, procs="10\n11\n")
        self.assertFalse(restarted)
        self.assertIn("systemctl --user restart", said)


if __name__ == "__main__":
    unittest.main()
