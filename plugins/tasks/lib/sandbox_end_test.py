#!/usr/bin/env python3
"""A run's sandbox goes down with its work (#5849, sandbox_end.py): run with `.github/ci/check.py --test
plugins/tasks/lib/sandbox_end_test.py`. As the run's turn ends, landed in it or not, and as Land is pressed later;
not while the task waits for the user, while Try's terminal shows it, or while another turn starts. The sandbox is a
fake bin/nightdrive that writes down what it was asked; Claude is work_test.py's."""

import shutil
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import work_test  # noqa: E402
import worktree_test  # noqa: E402


@unittest.skipUnless(shutil.which("git"), "needs git")
class SandboxEnd(unittest.TestCase):
    setUp_, tearDown, tasks, fake_claude, calls, until, git, write, commit, started = (
        getattr(worktree_test.Worktree, n) for n in ("setUp_", "tearDown", "tasks", "fake_claude", "calls", "until",
                                                     "git", "write", "commit", "started"))

    def setUp(self):
        worktree_test.Worktree.setUp(self)
        self.log = self.home / "sandbox.log"
        (self.repo / "config/sandbox").mkdir(parents=True)
        self.write(self.repo / "config/sandbox/sandbox", "#!/bin/sh\n")
        (self.repo / "bin").mkdir()
        nd = self.repo / "bin/nightdrive"
        self.write(nd, f'#!/bin/sh\necho "$(cd "$(dirname "$0")/.." && pwd) $*" >> {self.log}\n')
        nd.chmod(0o755)
        self.commit(self.repo, "Sandbox")
        self.down = f"{self.wt} sandbox down --all"

    def downs(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def running(self):
        """The run's turn is held open until work_test.turns_end lets it end"""
        work_test.turns_end(self.home, 0)
        self.started()

    def end(self, turns=1):
        """That turn ends, and its turn.py after it: with it, whatever it does about the sandbox is done"""
        work_test.turns_end(self.home, turns)
        self.until(lambda: not any(r["running"] for r in self.tasks("runs", "--json").values()))
        self.until(lambda: not self.turn_py())

    def turn_py(self):
        home = f"HOME={self.home}".encode()
        for d in Path("/proc").glob("[0-9]*"):
            try:
                if (b"turn.py" in (d / "cmdline").read_bytes()
                        and home in (d / "environ").read_bytes().split(b"\0")):
                    return True
            except OSError:
                pass
        return False

    def sandbox_end(self):
        return subprocess.run([sys.executable, str(HERE / "sandbox_end.py"), "1"], env=self.env, timeout=60,
                              capture_output=True, text=True)

    def test_it_goes_as_the_turn_ends(self):
        self.running()
        self.assertEqual(self.downs(), [])
        self.end()
        self.assertEqual(self.downs(), [self.down])
        self.assertTrue(self.wt.is_dir())       # the task isn't done: only its sandbox goes

    def test_a_run_that_lands_leaves_none_up(self):
        self.running()
        self.write(self.wt / "a.txt", "two\n")
        self.commit(self.wt, "Second (#1)")
        self.assertTrue(self.tasks("land", "--json", "1")["landed"])
        self.assertEqual(self.downs(), [self.down])
        self.end()                              # one it started again after landing goes too
        self.assertEqual(self.downs(), [self.down] * 2)

    def test_it_stays_while_the_task_waits_and_goes_with_land(self):
        self.running()
        self.write(self.wt / "a.txt", "two\n")
        self.commit(self.wt, "Second (#1)")
        self.tasks("edit", "1", "--waiting", "Is the bar right?")
        self.end()
        self.assertEqual(self.downs(), [])
        self.tasks("land", "1")
        self.assertEqual(self.downs(), [self.down])
        self.tasks("land", "1")                 # nothing to land: nothing closed
        self.assertEqual(self.downs(), [self.down])

    def test_it_stays_while_try_shows_it_or_a_turn_starts(self):
        self.running()
        self.end()
        self.log.unlink()
        viewer = self.home / "try-sandbox"
        viewer.write_text("#!/bin/bash\nread -r _\n")
        other = self.home / "terminal"
        other.write_text("#!/bin/bash\nread -r _\n")
        # The script, and the terminal held open after it (its command line ends in the script's)
        for argv in ([str(viewer), str(self.wt)], [str(other), "--hold", "--", str(viewer), str(self.wt)]):
            p = subprocess.Popen(["bash", *argv], stdin=subprocess.PIPE)
            try:
                self.assertEqual(self.sandbox_end().returncode, 0)
                self.assertEqual(self.downs(), [], argv)
            finally:
                p.communicate(b"\n")
        code = f"""import sys; sys.path.insert(0, {str(HERE)!r})
import one_run, store
with one_run.starting(store.find("1")[2]):
    print("held", flush=True)
    sys.stdin.read()
"""
        p = subprocess.Popen([sys.executable, "-c", code], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            p.stdout.readline()
            self.assertEqual(self.sandbox_end().returncode, 0)
            self.assertEqual(self.downs(), [])
        finally:
            p.communicate()
        self.sandbox_end()
        self.assertEqual(self.downs(), [self.down])


if __name__ == "__main__":
    unittest.main()
