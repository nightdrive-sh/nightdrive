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


def another_guard():
    """Whether a guard can be made in this one: it needs a /proc of its own, which root's (CI's) doesn't allow in here, as
    bwrap covers parts of /proc there."""
    return subprocess.run(["unshare", "--user", "--map-root-user", "--mount", "--pid", "--fork", "mount", "-t", "proc", "none", "/proc"],
                          capture_output=True).returncode == 0


class Inside(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """None of these outside the guard: one unmounts what it can, which as root would be the machine's own /tmp and /usr."""
        if not guard.inside():
            raise RuntimeError("not in the guard: run it with .github/ci/check.py --test")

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

    def test_no_namespace_of_its_own_opens_the_guard(self):
        """With every right in namespaces it makes, as any user can have: bwrap's mounts stay as they are, and nothing
        under them comes to light."""
        undo = (f"umount -l '{tests.ROOT}'; umount -l /tmp; umount -l /usr; umount -l /; mount -o remount,bind,rw '{tests.ROOT}'; "
                f"mount -o remount,bind,rw /usr; mount -o remount,bind,rw /; touch '{tests.ROOT}/.nd-out' /usr/.nd-out /.nd-out; ls -A /mnt /run/media")
        for start in ["unshare", "--user", "--map-root-user", "--mount"], ["unshare", "--mount"], []:
            with self.subTest(start):
                r = subprocess.run([*start, "sh", "-c", undo], capture_output=True, text=True)
                self.assertNotIn("nd-out", r.stdout)
                self.assertFalse([p for p in (tests.ROOT, "/usr", "/") if os.path.exists(os.path.join(p, ".nd-out"))], r.stderr)

    @unittest.skipUnless(shutil.which("bwrap") and os.geteuid() == 0, "only where the tests run as root (CI)")
    def test_root_is_one_in_name_only(self):
        """In a user namespace with nobody else in it; and a program's own sandbox (glycin's, for every picture) starts there."""
        with open("/proc/self/uid_map") as f:
            self.assertEqual(f.read().split(), ["0", "0", "1"])
        r = subprocess.run(["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_no_bus_and_no_session(self):
        for path in f"/run/user/{os.getuid()}", "/run/dbus", "/run/udisks2", "/run/systemd/private", "/dev/snd", "/dev/input", "/dev/dri":
            self.assertFalse(os.path.exists(path), path)

    def test_no_process_but_the_tests_own(self):
        """A list of processes of its own begins with the guard's: any other's number means nothing here."""
        with open("/proc/1/cmdline", "rb") as f:
            first = f.read().split(b"\0")[0]
        self.assertEqual(first, b"bwrap")


class Holds(unittest.TestCase):
    @unittest.skipUnless(another_guard(), "no guard can be made in this one (check.py runs guard_try.py by itself)")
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

    def test_root_keeps_no_right_for_want_of_a_program(self):
        for missing in "unshare", "setpriv":
            with self.subTest(missing), mock.patch.object(guard.os, "geteuid", return_value=0), \
                    mock.patch.object(guard.shutil, "which", lambda p, missing=missing: None if p == missing else p), \
                    self.assertRaises(guard.Refused):
                guard.as_a_user()

    def test_the_checkouts_modules_are_compiled(self):
        """Before the tests, which can't write in it: only what git tracks, and one that doesn't compile stops nothing."""
        with tempfile.TemporaryDirectory() as root:
            for name, text in {"good.py": "x = 1\n", "bad.py": "x = (\n", "other.py": "x = 1\n"}.items():
                with open(os.path.join(root, name), "w") as f:
                    f.write(text)
            guard.keep_compiled(root)       # no repo: nothing to do
            self.assertFalse(os.path.exists(os.path.join(root, "__pycache__")))
            subprocess.run(["git", "init", "-q", root], check=True)
            subprocess.run(["git", "add", "good.py", "bad.py"], cwd=root, check=True)
            guard.keep_compiled(root)
            self.assertEqual([n.split(".")[0] for n in os.listdir(os.path.join(root, "__pycache__"))], ["good"])

    def test_the_fuse_tests_are_there(self):
        """A renamed one would lose its right to mount, and skip itself or fail."""
        for f in guard.FUSE:
            self.assertTrue(os.path.exists(os.path.join(tests.ROOT, f)), f)


if __name__ == "__main__":
    unittest.main()
