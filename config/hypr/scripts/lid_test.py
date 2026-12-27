"""Tests for hypr/scripts/lid's guard: a lid change waits while the lock is being replaced or a relock is due (#2342,
#3363), and a note relock left behind holds it back only once.

The script is sourced in bash for its functions (it returns before its commands when sourced), with fakes on PATH:
pgrep lists the lock pids from a file, logger writes down its message and sleep returns at once.
"""
import os
import shutil
import subprocess
import tempfile
import time
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lid")

FAKES = {
    "pgrep": '#!/bin/sh\n[ -s "$FAKE/locks" ] || exit 1\ncat "$FAKE/locks"\n',
    "logger": '#!/bin/sh\nshift 2\necho "$*" >> "$FAKE/log"\n',
    "sleep": "#!/bin/sh\n",
}



def fake_environ(fake, pid, preview=False):
    """The lock's environment as hypr/scripts/lock starts it (locks.sh tells a lock from a preview by it)"""
    d = os.path.join(fake, "proc", str(pid))
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "environ"), "wb") as f:
        f.write(b"NIGHTDRIVE_LOCK_PREVIEW=1\0" if preview else b"NIGHTDRIVE_LOCK_PAM=login\0NIGHTDRIVE_LOCK_QUICK=1\0")
    with open(os.path.join(d, "status"), "w") as f:
        f.write(f"Pid:\t{pid}\nPPid:\t1\n")


class LidGuardTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.fake = os.path.join(self.dir, "fake")
        self.run_dir = os.path.join(self.dir, "run")
        bindir = os.path.join(self.dir, "bin")
        for d in (self.fake, self.run_dir, bindir):
            os.mkdir(d)
        for name, body in FAKES.items():
            path = os.path.join(bindir, name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o755)
        self.env = dict(os.environ, PATH=bindir + ":" + os.environ.get("PATH", "/usr/bin:/bin"), FAKE=self.fake,
                        XDG_RUNTIME_DIR=self.run_dir, NIGHTDRIVE_LOCK_PROC=os.path.join(self.fake, "proc"))
        self.note = os.path.join(self.run_dir, "nightdrive-relock")

    def lock(self, pid, secure=True):
        with open(os.path.join(self.fake, "locks"), "a") as f:
            f.write(f"{pid}\n")
        d = os.path.join(self.run_dir, "quickshell", "by-pid", str(pid))
        os.makedirs(d)
        with open(os.path.join(d, "log.log"), "w") as f:
            f.write("INFO qml: nightdrive-lock: secure\n" if secure else "INFO: Configuration Loaded\n")
        fake_environ(self.fake, pid)

    def relock_due(self):
        with open(self.note, "w") as f:
            f.write("0xaaab45df3240 apple-mtp-keyboard\n")

    def call(self, fn):
        """fn's exit status, with the script sourced"""
        return subprocess.run(["bash", "-c", f'source "{SCRIPT}" && {fn}'], env=self.env, timeout=30).returncode

    def log(self):
        try:
            with open(os.path.join(self.fake, "log")) as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def test_sourcing_runs_nothing(self):
        self.assertEqual(self.call("true"), 0)
        self.assertEqual(self.log(), "")

    def test_no_lock_is_settled(self):
        self.assertEqual(self.call("settled"), 0)

    def test_one_secure_lock_is_settled(self):
        self.lock(100)
        self.assertEqual(self.call("settled"), 0)

    def test_a_lock_not_yet_secure_is_not(self):
        self.lock(100, secure=False)
        self.assertNotEqual(self.call("settled"), 0)

    def test_two_locks_are_not(self):
        self.lock(100)
        self.lock(200)
        self.assertNotEqual(self.call("settled"), 0)

    def test_a_preview_beside_a_secure_lock_is_no_second_lock(self):
        # nightdrive preview login: the same argv as a lock, never secure (#4743)
        self.lock(100)
        self.lock(200, secure=False)
        fake_environ(self.fake, 200, preview=True)
        self.assertEqual(self.call("settled"), 0)
        self.assertEqual(self.call('[[ $(locks_up) == 100 ]]'), 0)

    def test_a_process_whose_environment_cant_be_read_is_no_lock(self):
        self.lock(100, secure=False)
        os.remove(os.path.join(self.fake, "proc", "100", "environ"))
        self.assertEqual(self.call("settled"), 0)

    def test_a_lock_that_has_unlocked_is_none(self):
        self.lock(100)
        with open(os.path.join(self.run_dir, "quickshell", "by-pid", "100", "log.log"), "a") as f:
            f.write("INFO qml: nightdrive-lock: unlocked\n")
        self.assertEqual(self.call('[[ -z $(locks_up) ]]'), 0)

    def test_reload_waits_for_the_lock_then_reloads(self):
        hyprctl = os.path.join(self.dir, "bin", "hyprctl")
        with open(hyprctl, "w") as f:
            f.write('#!/bin/sh\necho "$*" >> "$FAKE/hyprctl"\n')
        os.chmod(hyprctl, 0o755)
        self.lock(100)
        self.relock_due()
        subprocess.run([SCRIPT, "reload"], env=self.env, check=True, timeout=30)
        with open(os.path.join(self.fake, "hyprctl")) as f:
            self.assertEqual(f.read(), "reload\n")
        self.assertIn("waiting for it", self.log())

    def test_redraw_captures_each_real_output_alone(self):
        # Plain `grim -` with testwin's far-off test screens made an image too big for grim 1.5: SIGSEGV (#5051)
        for name, body in {
            "hyprctl": '#!/bin/sh\necho \'[{"name": "eDP-1"}, {"name": "HEADLESS-AGENT-X100"}, {"name": "DP-1"}]\'\n',
            "grim": '#!/bin/sh\necho "$*" >> "$FAKE/grim"\n',
        }.items():
            path = os.path.join(self.dir, "bin", name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o755)
        self.assertEqual(self.call("redraw"), 0)
        with open(os.path.join(self.fake, "grim")) as f:
            self.assertEqual(f.read(), "-t ppm -o eDP-1 -\n-t ppm -o DP-1 -\n")

    def test_closing_brings_the_focus_back_to_the_desk(self):
        # The built-in screen off gave the focus to testwin's screen, and the lock's prompt and keyboard went with it
        # (#5393): right after the reload, display.lua's NightdriveFocusDesk
        for name, body in {
            "hyprctl": '#!/bin/sh\necho "$*" >> "$FAKE/hyprctl"\necho "[]"\n',
            "grim": "#!/bin/sh\n",
        }.items():
            path = os.path.join(self.dir, "bin", name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o755)
        self.assertEqual(self.call("apply closed"), 0)
        with open(os.path.join(self.fake, "hyprctl")) as f:
            calls = f.read().splitlines()
        self.assertIn("eval NightdriveFocusDesk()", calls)
        self.assertEqual(calls.index("eval NightdriveFocusDesk()"), calls.index("reload") + 1)

    def test_a_relock_due_is_not_even_with_a_secure_lock(self):
        # The case of #3363: after a resume the old lock is the only one and secure, but relock may replace it
        self.lock(100)
        self.relock_due()
        self.assertNotEqual(self.call("settled"), 0)

    def test_waiting_ends_when_relock_is_done(self):
        self.lock(100)
        self.assertEqual(self.call("wait_settled"), 0)
        self.assertEqual(self.log(), "")

    def test_a_stale_note_holds_it_back_once(self):
        self.lock(100)
        self.relock_due()
        self.call("wait_settled")
        self.assertIn("didn't settle in 15 s", self.log())
        self.assertIn("removed relock's stale note", self.log())
        self.assertFalse(os.path.exists(self.note))
        self.assertEqual(self.call("settled"), 0)

    def test_watch_listens_again_when_gdbus_ends(self):
        # Killed, gdbus took the watcher with it, and the lid went unheard until the next login (#5926)
        starts = os.path.join(self.fake, "gdbus")
        bindir = os.path.join(self.dir, "bin")
        for name, body in (("gdbus", '#!/bin/sh\necho "$*" >> "$FAKE/gdbus"\n'), ("hyprctl", "#!/bin/sh\n"),
                           ("busctl", "#!/bin/sh\necho b false\n"), ("sleep", "#!/bin/sh\nexec /usr/bin/sleep 0.05\n")):
            with open(os.path.join(bindir, name), "w") as f:
                f.write(body)
            os.chmod(os.path.join(bindir, name), 0o755)
        p = subprocess.Popen([SCRIPT, "watch"], env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        end = time.monotonic() + 10
        while time.monotonic() < end:
            if os.path.exists(starts):
                with open(starts) as f:
                    if sum("monitor" in line for line in f) >= 2:
                        return
            time.sleep(0.05)
        self.fail("gdbus monitor wasn't started again")


if __name__ == "__main__":
    unittest.main()
