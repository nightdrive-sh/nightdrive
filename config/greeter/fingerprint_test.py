"""Tests for greeter/fingerprint.py, the finger beside the lock's password (#6149): what each end of a round of PAM's
leads to, with made-up rounds, and the same through the real libpam with a stack whose module is a script (pam_exec).
Its place in the lock (when a finger is let in at all) is in hypr/scripts/lock_test.py.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fingerprint as fp  # noqa: E402

UNAVAIL, AUTH_ERR = 9, 7
PLACE = ("Place your right index finger on the fingerprint reader", False)
MISS = ("Failed to match fingerprint", True)
TIMEOUT = ("Verification timed out", False)


class Stopped(Exception):
    """The program's end in the middle of a round (os._exit)"""


class RunTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.path = os.path.join(self.dir, "tries")

    def play(self, *rounds):
        """Runs these rounds, (result, messages…) each; what it said, and its waits. Past the last one it is stopped"""
        said, slept, left = [], [], list(rounds)

        def ask(heard):
            if not left:
                raise Stopped
            result, *messages = left.pop(0)
            for text, is_error in messages:
                heard(text, is_error)
            return result

        def stop():
            raise Stopped
        try:
            fp.run(ask, fp.Tries(self.path), said.append, stop, slept.append)
        except Stopped:
            said.append("…")
        self.left = left
        return said, slept

    def test_the_users_finger_opens(self):
        self.assertEqual(self.play((fp.PAM_SUCCESS, PLACE)), (["wait", "match"], []))

    def test_a_miss_then_the_right_one(self):
        self.assertEqual(self.play((fp.PAM_SUCCESS, PLACE, MISS)), (["wait", "miss", "match"], []))

    def test_too_many_misses_leave_the_password(self):
        # Three in a round (pam_fprintd's own limit), then two of the next: it ends there, not at that round's end
        said, slept = self.play((fp.PAM_MAXTRIES, PLACE, MISS, MISS, MISS), (fp.PAM_SUCCESS, PLACE, MISS, MISS))
        self.assertEqual(said, ["wait", "miss", "miss", "miss", "wait", "miss", "locked", "…"])
        self.assertEqual(slept, [])
        # A lock started again (after sleep, ⌃⌥F3) gives no new tries
        self.assertEqual(self.play((fp.PAM_SUCCESS, PLACE)), (["rest"], []))
        self.assertEqual(len(self.left), 1)

    def test_misses_in_other_words_count(self):
        self.play((fp.PAM_MAXTRIES, PLACE, ("Sormi ei kelpaa", True)))
        self.assertEqual(fp.Tries(self.path).count, 3)

    def test_an_unreadable_count_leaves_the_password(self):
        with open(self.path, "w") as f:
            f.write("?")
        self.assertEqual(self.play((fp.PAM_SUCCESS, PLACE)), (["rest"], []))

    def test_nobody_there_waits_on_and_counts_nothing(self):
        said, slept = self.play(*[(UNAVAIL, PLACE, TIMEOUT)] * 20)
        self.assertEqual(said, ["wait"] * 20 + ["…"])
        self.assertEqual(slept, [])
        self.assertFalse(os.path.exists(self.path))

    def test_no_reader_or_no_finger_enrolled_ends_silently(self):
        said, slept = self.play(*[(UNAVAIL,)] * 20)
        self.assertNotIn("wait", said)
        self.assertNotIn("…", said)            # it ended by itself
        self.assertEqual(slept, list(fp.RETRIES))

    def test_a_reader_held_by_the_lock_it_replaces(self):
        self.assertEqual(self.play((UNAVAIL,), (fp.PAM_SUCCESS, PLACE)), (["off", "wait", "match"], [1]))

    def test_a_reader_that_goes_away_is_asked_again(self):
        # Every round fails at once: never a tight loop, and never given up, as it has waited before
        said, slept = self.play(*[(UNAVAIL, PLACE)] * 8)
        self.assertEqual(slept, [*fp.RETRIES, fp.REST, fp.REST, fp.REST])
        self.assertEqual(said[-2:], ["off", "…"])

    def test_aurora_wants_the_password_first(self):
        for text in ("Your password is required to enable Touch ID.",
                     "Too many failed fingerprint attempts. Use your password."):
            self.assertEqual(self.play((UNAVAIL, (text, True)), (fp.PAM_SUCCESS, PLACE)), (["rest"], []))

    def test_place_it_again_is_no_miss(self):
        self.play((UNAVAIL, PLACE, ("Place your finger on the reader again", True), TIMEOUT))
        self.assertFalse(os.path.exists(self.path))


class SleepTest(unittest.TestCase):
    def test_after_a_sleep_it_starts_itself_again(self):
        slept = [0, 0, 0, 40]    # BOOTTIME's lead over MONOTONIC, a look each
        looks, waits, ran = iter(slept), [], []
        real = fp.time.clock_gettime, fp.time.sleep, fp.os.execv
        fp.time.clock_gettime = lambda c: 100 + (next(looks) if c == time.CLOCK_BOOTTIME else 0)
        fp.time.sleep = waits.append
        fp.os.execv = lambda *a: ran.append(a)
        try:
            fp.watch_sleep()
        finally:
            fp.time.clock_gettime, fp.time.sleep, fp.os.execv = real
        self.assertEqual(waits, [fp.SLEEP_POLL] * 2)
        self.assertEqual(ran, [(sys.executable, [sys.executable, "-I", os.path.join(HERE, "fingerprint.py"), *sys.argv[1:]])])


def pam_works():
    try:
        fp.ctypes.CDLL("libpam.so.0")
    except OSError:
        return False
    return any(os.path.exists(f"{d}/pam_exec.so") for d in ("/usr/lib64/security", "/usr/lib/security",
                                                            *__import__("glob").glob("/usr/lib/*/security")))


@unittest.skipUnless(pam_works(), "no libpam with pam_exec")
class PamTest(unittest.TestCase):
    """The real libpam, its stack in a folder of the test's; a script stands in for pam_fprintd"""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.script = os.path.join(self.dir, "finger")

    def stack(self, body, line="auth [success=done default=bad] pam_exec.so quiet stdout {script}"):
        with open(self.script, "w") as f:
            f.write("#!/bin/sh\n" + body)
        os.chmod(self.script, 0o755)
        with open(os.path.join(self.dir, "finger-test"), "w") as f:
            f.write(line.format(script=self.script) + "\nauth required pam_deny.so\n")

    def ask(self):
        heard = []
        return fp.authenticate(lambda *a: heard.append(a), "finger-test", self.dir), heard

    def test_success_and_its_message(self):
        self.stack("echo Place your finger\n")
        self.assertEqual(self.ask(), (fp.PAM_SUCCESS, [("Place your finger", False)]))

    def test_refused(self):
        self.stack("exit 1\n")
        self.assertNotEqual(self.ask()[0], fp.PAM_SUCCESS)

    def test_no_such_service_is_refused(self):
        self.assertNotEqual(self.ask()[0], fp.PAM_SUCCESS)

    def test_a_stack_that_wants_typing_is_refused(self):
        self.stack("", "auth required pam_unix.so")
        self.assertNotEqual(self.ask()[0], fp.PAM_SUCCESS)

    def test_it_ends_with_the_lock(self):
        # The lock killed (--replace) or crashed: a wait left behind would keep the reader from the next lock
        self.stack("exec sleep 30\n")
        child = (f"import sys; sys.path.insert(0, {HERE!r}); import fingerprint as f, functools; "
                 f"f.authenticate = functools.partial(f.authenticate, service='finger-test', confdir={self.dir!r}); f.main()")
        gone = subprocess.run([sys.executable, "-c", child, "1"], timeout=5, env=dict(os.environ, XDG_RUNTIME_DIR=self.dir))
        self.assertEqual(gone.returncode, 0)    # the lock had gone before it got to start
        lock = subprocess.Popen([sys.executable, "-c",
                                 "import os, subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', sys.argv[1], str(os.getpid())]); "
                                 "print(p.pid, flush=True); time.sleep(60)", child],
                                stdout=subprocess.PIPE, text=True, env=dict(os.environ, XDG_RUNTIME_DIR=self.dir))
        with lock.stdout:
            pid = int(lock.stdout.readline())
        time.sleep(1)
        self.assertTrue(self.alive(pid))
        lock.kill()
        lock.wait()
        end = time.time() + 5
        while self.alive(pid) and time.time() < end:
            time.sleep(0.05)
        self.assertFalse(self.alive(pid))

    @staticmethod
    def alive(pid):
        try:
            with open(f"/proc/{pid}/stat") as f:
                return f.read().rsplit(")", 1)[1].split()[0] != "Z"
        except (FileNotFoundError, ProcessLookupError):     # the latter: it ended between the open and the read
            return False


if __name__ == "__main__":
    unittest.main()
