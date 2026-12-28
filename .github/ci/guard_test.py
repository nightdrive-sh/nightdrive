"""What a test sees in guard.py's file system: nothing of the user's to read, write, delete, unmount or stop (#6177).

This file runs in the guard itself, as every test does, so most of it only looks around. guard_try.py has the made-up
disk a test tries to empty; it needs to make mounts, which CI's tests may not, so check.py runs it there."""
import contextlib
import io
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check  # noqa: E402
import guard  # noqa: E402
import tests  # noqa: E402

HOME = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)


def namespaces():
    return subprocess.run(["unshare", "--user", "--map-root-user", "--mount", "mount", "-t", "tmpfs", "none", "/mnt"],
                          capture_output=True).returncode == 0


class Inside(unittest.TestCase):
    def test_this_runs_in_the_guard(self):
        self.assertTrue(guard.inside(), "run it with .github/ci/check.py --test")

    def test_no_disk_is_mounted(self):
        with open("/proc/self/mounts") as f:
            places = [line.split()[1] for line in f]
        self.assertEqual([p for p in places if p.startswith(("/run/media", "/media", "/mnt", "/run/user"))], [])
        for folder in "/run/media", "/media", "/mnt":
            self.assertEqual(os.listdir(folder), [], folder)

    def test_the_users_home_holds_only_the_checkout(self):
        """Down to the checkout and its git folder there is nothing else in any folder on the way."""
        python = shutil.which(guard.OLD_PYTHON) or tests.ROOT
        kept = [tests.ROOT, python, os.path.dirname(os.path.dirname(os.path.realpath(python))), guard.git_folder(tests.ROOT) or tests.ROOT,
                *(os.path.abspath(os.environ[n]) for n in guard.GIVEN if os.environ.get(n))]
        for folder, folders, files in os.walk(HOME):
            folders[:] = [d for d in folders if os.path.join(folder, d) not in kept]
            self.assertEqual([f for f in files if os.path.join(folder, f) not in kept], [], folder)
            for d in folders:
                self.assertTrue(any(k.startswith(os.path.join(folder, d, "")) for k in kept), os.path.join(folder, d))

    def test_the_checkout_and_the_system_are_read_only(self):
        for folder in tests.ROOT, "/usr", "/etc", "/var", "/":
            with self.subTest(folder), self.assertRaises(OSError):
                tempfile.TemporaryFile(dir=folder)

    def test_no_bus_and_no_session(self):
        for path in f"/run/user/{os.getuid()}", "/run/dbus", "/run/udisks2", "/run/systemd/private", "/dev/snd", "/dev/input":
            self.assertFalse(os.path.exists(path), path)

    def test_no_process_but_the_tests_own(self):
        """A list of processes of its own begins with the guard's: any other's number means nothing here."""
        with open("/proc/1/cmdline", "rb") as f:
            first = f.read().split(b"\0")[0]
        self.assertEqual(first, b"bwrap")


class Holds(unittest.TestCase):
    @unittest.skipUnless(namespaces(), "needs user namespaces (check.py runs guard_try.py by itself)")
    def test_a_made_up_disk_is_out_of_reach(self):
        for args, code, said in ([], 0, "could not (no such disk there)"), (["--bare"], 1, "DELETED its file (it saw the disk)"):
            r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "guard_try.py"), *args], capture_output=True, text=True)
            self.assertEqual((r.returncode, said in r.stdout), (code, True), r.stdout + r.stderr)

    def test_no_test_runs_without_one(self):
        with (tempfile.TemporaryDirectory() as root, mock.patch.object(guard, "inside", return_value=False),
              mock.patch.object(guard.shutil, "which", return_value=None)):
            guard.check.cache_clear()
            self.addCleanup(guard.check.cache_clear)
            with self.assertRaises(guard.Refused):
                tests.run_one(root, "a_test.py")
            with mock.patch.object(tests, "say") as say:
                self.assertEqual(tests.run(root), 1)
            self.assertIn("no test was run: bwrap is not installed", say.call_args[0][0])
            with contextlib.redirect_stdout(io.StringIO()) as said:
                self.assertEqual(check.plugin_check(), 1)
            self.assertIn("bwrap is not installed", said.getvalue())

    def test_root_keeps_no_right_to_mount_for_want_of_setpriv(self):
        with mock.patch.object(guard.os, "geteuid", return_value=0), mock.patch.object(guard.shutil, "which", return_value=None), \
                self.assertRaises(guard.Refused):
            guard.as_a_user()

    def test_the_fuse_tests_are_there(self):
        """A renamed one would lose its right to mount, and skip itself or fail."""
        for f in guard.FUSE:
            self.assertTrue(os.path.exists(os.path.join(tests.ROOT, f)), f)


if __name__ == "__main__":
    unittest.main()
