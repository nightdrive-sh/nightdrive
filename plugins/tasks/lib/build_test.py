#!/usr/bin/env python3
"""A repo's Build button (#4393): `.github/ci/check.py --test plugins/tasks/lib/build_test.py`. Without builds.json
there is none; with one, the tasks landed in its repo since the last good build are new (not another repo's, not one
taken back); a good build notes them, ticks their build steps and starts the count again, a failing one keeps the
count and the log's tail; one running refuses a second, and a dead one's pid doesn't (#4699)."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_run  # noqa: E402


class Number(unittest.TestCase):
    def test_the_last_number_printed(self):
        self.assertEqual(build_run.number_in("==> build number: 141\n...\n==> build number: 142\n"), "142")
        self.assertEqual(build_run.number_in("Build 77 uploaded"), "77")
        self.assertEqual(build_run.number_in("archived, uploaded"), "")

    def test_a_step_that_sends_the_build(self):
        self.assertTrue(build_run.sends({"text": "Send a TestFlight build", "cmd": ""}, "TestFlight", "x"))
        self.assertTrue(build_run.sends({"text": "Build it", "cmd": "tools/mac.sh ./build.sh"}, "TestFlight",
                                        "tools/mac.sh ./build.sh"))
        self.assertFalse(build_run.sends({"text": "Update the Hub", "cmd": "ssh hub"}, "TestFlight", "x"))


class Lock(unittest.TestCase):
    """build.alive's probe against the runner's lock (#4699's review)"""

    def setUp(self):
        import file_lock
        self.fl = file_lock
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "x.lock"
        self.path.touch()

    def tearDown(self):
        self.tmp.cleanup()

    def held(self, kind):
        import fcntl
        fd = os.open(self.path, os.O_RDWR)
        fcntl.flock(fd, kind | fcntl.LOCK_NB)
        return fd

    def test_a_probe_isnt_taken_for_a_build(self):
        import fcntl
        fd = self.held(fcntl.LOCK_SH)       # another status's probe, that instant
        self.assertFalse(self.fl.held_elsewhere(self.path))
        os.close(fd)
        fd = self.held(fcntl.LOCK_EX)       # a runner
        self.assertTrue(self.fl.held_elsewhere(self.path))
        os.close(fd)

    def test_the_runner_waits_out_a_probe(self):
        import fcntl
        import threading
        import build
        fd = self.held(fcntl.LOCK_SH)
        threading.Timer(0.3, os.close, [fd]).start()
        build.lock_path, real = (lambda top: self.path), build.lock_path
        try:
            os.close(build_run.hold("/x"))
        finally:
            build.lock_path = real


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("XDG_", "NIGHTDRIVE_")) and k != "CLAUDECODE"}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1", NIGHTDRIVE_BUILD_NO_NOTIFY="1", NIGHTDRIVE_BUILD_NO_UNIT="1",
                        GIT_CONFIG_GLOBAL="/dev/null", GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.invalid",
                        GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@example.invalid")
        self.repo = self.home / "companion"
        self.other = self.home / "ferry"
        for r in (self.repo, self.other):
            subprocess.run(["git", "init", "-q", str(r)], check=True, env=self.env)
            subprocess.run(["git", "-C", str(r), "commit", "-q", "--allow-empty", "-m", "one"], check=True, env=self.env)
        self.state = self.home / "state/nightdrive/tasks"
        for title in ("Share sheet", "Scroll to today", "Ferry fix", "Taken back"):
            self.ok("add", "--list", "Nightdrive", title)
        self.ok("edit", "1", "--step", "Send a TestFlight build", "--cmd", "tools/mac.sh ./build.sh")
        self.ok("edit", "1", "--step", "Update the Hub")
        self.landed({1: (self.repo, "2020-12-03T21:49:23", ""), 2: (self.repo, "2020-12-03T22:24:47", ""),
                     3: (self.other, "2020-12-03T22:30:00", ""), 4: (self.repo, "2020-12-03T22:40:00", "abc")})

    def tearDown(self):
        self.tmp.cleanup()

    def landed(self, rows):
        path = self.state / "landed.json"
        kept = json.loads(path.read_text()) if path.exists() else {}
        for n, (repo, at, unlanded) in rows.items():
            kept.setdefault(str(n), []).append({"checkout": str(repo), "base": "main", "before": "a", "head": "b",
                                                "commits": [], "at": at, "unlanded": unlanded})
        self.state.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(kept))

    def run_cli(self, *argv):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env=self.env, timeout=30, stdin=subprocess.DEVNULL)

    def ok(self, *argv):
        p = self.run_cli(argv[0], "--json", *argv[1:])
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def set_build(self, command):
        return self.ok("build", "--set", "--name", "TestFlight", "--cmd", command, str(self.repo))

    def finished(self):
        """The build started in the background, once it has ended"""
        for _ in range(100):
            s = self.ok("build", "companion")
            if not s["running"]:
                return s
            time.sleep(0.1)
        self.fail("the build didn't end")

    def note(self, n):
        return self.ok("show", str(n))["note"]

    def test_no_config_no_build(self):
        self.assertEqual(self.ok("build"), {"builds": []})
        self.assertNotEqual(self.run_cli("build", "companion").returncode, 0)

    def test_new_since_no_build(self):
        s = self.set_build("true")
        self.assertEqual([t["number"] for t in s["new"]], [1, 2])     # not Ferry's, not one taken back
        self.assertEqual(s["new"][0]["title"], "Share sheet")
        self.assertEqual(s["lists"], [self.ok("lists")[0]["id"]])
        self.assertEqual([b["repo"] for b in self.ok("build")["builds"]], ["companion"])

    def test_a_good_build(self):
        self.set_build('echo "==> build number: 142"')
        self.ok("build", "--start", "companion")
        s = self.finished()
        self.assertEqual(s["new"], [])
        self.assertEqual(s["last"]["number"], "142")
        self.assertEqual(s["last"]["tasks"], [1, 2])
        head = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], capture_output=True,
                              text=True).stdout.strip()
        self.assertIn(f"TestFlight build 142, {head[:9]}", self.note(1))
        self.assertIn("TestFlight build 142", self.note(2))
        self.assertNotIn("TestFlight", self.note(3))
        steps = self.ok("show", "1")["steps"]
        self.assertTrue(steps[0]["done"])           # its build step
        self.assertFalse(steps[1]["done"])          # not another
        # A landing after the build's start is new again
        self.landed({3: (self.repo, "2999-01-01T00:00:00", "")})
        self.assertEqual([t["number"] for t in self.ok("build", "companion")["new"]], [3])

    def test_a_failing_build(self):
        self.set_build('echo archiving; echo "ERROR: no signing identity" >&2; exit 3')
        self.ok("build", "--start", "companion")
        s = self.finished()
        self.assertEqual(s["failed"]["code"], 3)
        self.assertIn("ERROR: no signing identity", s["failed"]["tail"])
        self.assertIn("ERROR: no signing identity", Path(s["log"]).read_text())
        self.assertEqual([t["number"] for t in s["new"]], [1, 2])   # still to build
        self.assertIsNone(s["last"])
        self.assertNotIn("TestFlight", self.note(1))

    def running(self, pid):
        """builds.json saying a build of companion runs as pid"""
        top = self.ok("build", "companion")["checkout"]
        (self.state / "builds.json").write_text(json.dumps(
            {top: {"running": {"at": "2026-12-03T22:00:00", "pid": pid, "commit": "", "tasks": []}}}))

    def test_one_running_refuses_another(self):
        self.set_build("sleep 30")
        self.ok("build", "--start", "companion")
        for _ in range(100):       # its runner writes its pid once it holds its lock
            s = self.ok("build", "companion")
            if s["running"] and s["running"]["pid"]:
                break
            time.sleep(0.1)
        self.assertTrue(s["running"]["pid"])
        p = self.run_cli("build", "--start", "companion")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("already running", p.stderr)
        os.kill(s["running"]["pid"], 15)
        self.assertIsNone(self.finished()["running"])

    def test_a_dead_builds_pid_doesnt_stop_another(self):
        # Review #4655 (#4699): a pid alone was another process's after a restart: "already running" for good
        self.set_build("true")
        for pid in (1, os.getpid()):
            self.running(pid)
            self.assertIsNone(self.ok("build", "companion")["running"])
        self.ok("build", "--start", "companion")
        self.assertEqual(self.finished()["last"]["tasks"], [1, 2])

    def test_the_hour_that_repeats_when_the_clocks_go_back(self):
        # Helsinki's 03:00–04:00 on 25.10.2026 comes twice: a landing in the first (00:40 UTC) is before a build in
        # the second (01:10 UTC), though its local time, compared as text, read later (#4709)
        self.env["TZ"] = "Europe/Helsinki"
        top = self.set_build("true")["checkout"]
        (self.state / "builds.json").write_text(json.dumps({top: {"since": "2026-10-25T01:10:00+00:00"}}))
        (self.state / "landed.json").unlink()
        self.landed({1: (self.repo, "2026-10-25T00:40:00+00:00", ""), 2: (self.repo, "2026-10-25T01:20:00+00:00", ""),
                     4: (self.repo, "2026-10-25T05:00:00", "")})    # one written before, local: 03:00 UTC
        self.assertEqual([t["number"] for t in self.ok("build", "companion")["new"]], [2, 4])
        self.assertIn("new since the last build: #2, #4", self.run_cli("build", "companion").stdout)

    def test_mark_built_counts_from_now(self):
        self.set_build("true")
        self.assertEqual(self.ok("build", "--mark-built", "companion")["new"], [])

    def test_the_runs_prompt(self):
        env = {**os.environ, **self.env}
        line = subprocess.run([sys.executable, "-c", "import build; print(build.prompt_line())"], cwd=HERE, env=env,
                              capture_output=True, text=True).stdout
        self.assertEqual(line.strip(), "")
        self.set_build("true")
        line = subprocess.run([sys.executable, "-c", "import build; print(build.prompt_line())"], cwd=HERE, env=env,
                              capture_output=True, text=True).stdout
        self.assertIn("companion (TestFlight)", line)
        self.assertIn("next build", line)


if __name__ == "__main__":
    unittest.main()
