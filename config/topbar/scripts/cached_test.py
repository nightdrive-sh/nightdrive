#!/usr/bin/env python3
"""cached (#3999): one scan shared by its callers while it is young enough, run again once it isn't, a failed run not
kept, callers at once waiting for the one running, and no keeping at all without XDG_RUNTIME_DIR. Run it with
`.github/ci/check.py --test config/topbar/scripts/cached_test.py`."""

import os
import subprocess
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CACHED = str(Path(__file__).resolve().parent / "cached")


class Cached(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run_dir = Path(self.tmp.name) / "run"
        self.run_dir.mkdir()
        self.counter = Path(self.tmp.name) / "count"
        # The scan: counts its runs, prints the count
        self.scan = ["bash", "-c", f'sleep "${{1:-0}}"; n=$(( $(cat {self.counter} 2>/dev/null || echo 0) + 1 )); '
                     f'echo $n > {self.counter}; echo "{{\\"n\\": $n}}"', "scan"]
        self.env = dict(os.environ, XDG_RUNTIME_DIR=str(self.run_dir))

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, max_ms, *extra, env=None, cmd=None):
        p = subprocess.run([CACHED, "s", str(max_ms), *(cmd or self.scan), *extra], capture_output=True, text=True,
                           env=env or self.env, timeout=10)
        return p.returncode, p.stdout.strip()

    def test_shared_while_young(self):
        self.assertEqual(self.call(0), (0, '{"n": 1}'))
        self.assertEqual(self.call(5000), (0, '{"n": 1}'))

    def test_runs_again_once_old(self):
        self.call(0)
        time.sleep(0.25)
        self.assertEqual(self.call(200), (0, '{"n": 2}'))

    def test_zero_always_runs(self):
        self.call(0)
        self.assertEqual(self.call(0), (0, '{"n": 2}'))

    def test_failure_not_kept(self):
        self.assertEqual(self.call(5000, cmd=["bash", "-c", "echo oops; exit 3"]), (3, "oops"))
        self.assertEqual(self.call(5000), (0, '{"n": 1}'))

    def test_callers_at_once_share_one_run(self):
        with ThreadPoolExecutor(4) as ex:
            outs = list(ex.map(lambda _: self.call(5000, "0.3"), range(4)))
        self.assertEqual(outs, [(0, '{"n": 1}')] * 4)

    def test_nothing_kept_without_runtime_dir(self):
        env = {k: v for k, v in self.env.items() if k != "XDG_RUNTIME_DIR"}
        self.call(5000, env=env)
        self.assertEqual(self.call(5000, env=env), (0, '{"n": 2}'))
        self.assertFalse(any(self.run_dir.iterdir()))

    def test_bad_name_refused(self):
        p = subprocess.run([CACHED, "../x", "1", "true"], capture_output=True, text=True, env=self.env)
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
