#!/usr/bin/env python3
"""keep.py's watcher (#4733): `.github/ci/check.py --test config/mcp/keep_test.py`. Whatever ends the question, a
change not kept goes back: the user's No, the watcher stopped (SIGTERM, as its unit stopping), the card failing in a
way nobody foresaw, the caller killed (as Ask Claude's or a Tasks run's unit, KillMode=mixed), and the watcher killed
outright, when the caller puts it back itself. A Keep runs the kept command and nothing goes back. The card is a
stand-in (KEEP_TEST_ASK: yes, no, late, hang, boom) and the watcher a process of its own session, no unit."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# keep.py run with the card a stand-in, no unit and no wait before asking; it is the watcher's command too
STAND_IN = textwrap.dedent(f"""
    import os, sys, time
    sys.path.insert(0, {str(HERE)!r})
    import confirm, keep
    def ask(question, arguments, timeout):
        how = os.environ["KEEP_TEST_ASK"]
        if how == "hang":
            time.sleep(60)
        if how == "late":   # a No that comes after the caller has gone
            time.sleep(1.5)
        if how == "boom":
            raise RuntimeError("the card broke")
        return how == "yes"
    confirm.ask = ask
    keep.SETTLE, keep.START_WAIT = 0, 5
    keep.in_unit = lambda cmd: False
    keep.SELF = [sys.executable, __file__]
    keep.main()
""")


class Keep(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.runtime = self.dir / "run"
        self.runtime.mkdir(mode=0o700)
        self.script = self.dir / "stand_in.py"
        self.script.write_text(STAND_IN)
        self.reverted, self.kept = self.dir / "reverted", self.dir / "kept"

    def start(self, how):
        mark = "import sys; open(sys.argv[1], 'a').write('x')"
        argv = [sys.executable, str(self.script), "--title", "Keep this display scale?", "--field", "Display", "eDP-1",
                "--with", '{"scale": 2}', "--kept", json.dumps([sys.executable, "-c", mark, str(self.kept)]),
                "--", sys.executable, "-c", mark, str(self.reverted)]
        env = dict(os.environ, KEEP_TEST_ASK=how, XDG_RUNTIME_DIR=str(self.runtime))
        caller = subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(lambda: caller.poll() is None and caller.kill())
        return caller

    def watcher(self):
        """The watcher's pid, once it holds its lock."""
        for _ in range(100):
            for lock in self.runtime.glob("nightdrive-keep-*/watching"):
                pid = lock.read_text().strip()
                if pid:
                    self.addCleanup(self.kill, int(pid))
                    return int(pid)
            time.sleep(0.05)
        self.fail("no watcher took its lock")

    @staticmethod
    def kill(pid):
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def answer(self, caller):
        out, err = caller.communicate(timeout=30)
        self.assertEqual(caller.returncode, 0, err)
        return json.loads(out)

    def wait_for(self, path):
        for _ in range(200):
            if path.exists():
                return
            time.sleep(0.05)
        self.fail(f"{path.name} never came")

    def test_no_goes_back(self):
        answer = self.answer(self.start("no"))
        self.assertEqual(answer, {"scale": 2, "kept": False, "reason": "the user chose not to keep it"})
        self.assertEqual(self.reverted.read_text(), "x")
        self.assertFalse(self.kept.exists())
        self.assertEqual(list(self.runtime.iterdir()), [], "the caller tidies its folder away")

    def test_keep_runs_the_kept_command(self):
        self.assertEqual(self.answer(self.start("yes")), {"scale": 2, "kept": True})
        self.assertEqual(self.kept.read_text(), "x")
        self.assertFalse(self.reverted.exists())

    def test_stopped_watcher_goes_back(self):
        caller = self.start("hang")
        os.kill(self.watcher(), signal.SIGTERM)
        answer = self.answer(caller)
        self.assertFalse(answer["kept"])
        self.assertIn("stopped", answer["reason"])
        self.assertEqual(self.reverted.read_text(), "x", "reverted once, by the watcher")

    def test_failing_card_goes_back(self):
        answer = self.answer(self.start("boom"))
        self.assertFalse(answer["kept"])
        self.assertIn("the card broke", answer["reason"])
        self.assertEqual(self.reverted.read_text(), "x")

    def test_killed_watcher_goes_back_by_the_caller(self):
        caller = self.start("hang")
        os.kill(self.watcher(), signal.SIGKILL)
        answer = self.answer(caller)
        self.assertEqual(answer["reason"], "the keep question ended without an answer")
        self.assertEqual(self.reverted.read_text(), "x")

    def test_killed_caller_still_goes_back(self):
        caller = self.start("late")
        self.watcher()
        caller.kill()
        caller.wait()
        self.assertFalse(self.reverted.exists())
        self.wait_for(self.reverted)
        for _ in range(100):   # with nobody to read it, the watcher tidies its folder away
            if not list(self.runtime.iterdir()):
                break
            time.sleep(0.05)
        self.assertEqual(list(self.runtime.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
