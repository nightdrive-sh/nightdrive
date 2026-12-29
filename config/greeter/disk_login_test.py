"""Tests for greeter/disk-login.py and hypr/scripts/boot-lock (#6178): the first lock is left out only for a yes from root
that is fresh, and everything else locks. PAM and the kernel's keyring are made up here.
"""
import importlib.util
import os
import pwd
import shutil
import subprocess
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BOOT_LOCK = os.path.join(HERE, "../hypr/scripts/boot-lock")
spec = importlib.util.spec_from_file_location("disk_login", os.path.join(HERE, "disk-login.py"))
dl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dl)


class Keys:
    def __init__(self, *found):
        self.found, self.forgotten = list(found), False

    def find(self):
        return self.found

    def forget(self):
        self.forgotten = True


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.me = pwd.getpwuid(os.getuid())
        self.runtime = os.path.join(self.dir, str(self.me.pw_uid))
        os.mkdir(self.runtime)
        self.pending = os.path.join(self.dir, "pending")
        for name, value in (("PENDING", self.pending), ("RUNTIME", self.dir), ("SESSION_S", 5), ("TAKEN_S", 0.3)):
            self.addCleanup(setattr, dl, name, getattr(dl, name))
            setattr(dl, name, value)
        self.ask, self.open = (os.path.join(self.runtime, n) for n in (dl.ASK, dl.OPEN))

    def touch(self, path):
        with open(path, "w", encoding="utf-8"):
            pass


class HelperTest(Base):
    def test_the_user_is_the_autologins(self):
        path = os.path.join(self.dir, "config.toml")

        def user(text):
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            return dl.autologin_user(path)
        greeter = '[default_session]\ncommand = "x"\nuser = "greetd"\n'
        self.assertEqual(user(greeter + '[initial_session]\ncommand = "y"\nuser = "me"\n'), "me")
        self.assertIsNone(user(greeter))
        self.assertIsNone(user(greeter + '# user = "me"\n#[initial_session]\n'))
        self.assertIsNone(dl.autologin_user(os.path.join(self.dir, "none")))

    def test_no_password_or_no_user_leaves_nothing_pending(self):
        for entry, keys in ((self.me, Keys()), (None, Keys(1))):
            told = []
            said = dl.run(entry, keys, self.fail, lambda: told.append(os.path.exists(self.pending)))
            self.assertIn("starts locked", said)
            self.assertEqual(told, [False])

    def test_pending_is_there_before_greetd_starts(self):
        told = []
        self.touch(self.ask)
        dl.run(self.me, Keys(1), lambda *_: False, lambda: told.append(os.path.exists(self.pending)))
        self.assertEqual(told, [True])

    def test_a_wrong_password(self):
        keys = Keys(1)
        self.touch(self.ask)
        self.assertIn("isn't the login password", dl.run(self.me, keys, lambda *_: False, lambda: None))
        self.assertFalse(os.path.exists(self.open) or os.path.exists(self.pending))
        self.assertTrue(keys.forgotten)

    def test_an_error_in_pam_ends_pending(self):
        self.touch(self.ask)
        with self.assertRaises(OSError):
            dl.run(self.me, Keys(1), lambda *_: os.stat("/nonexistent"), lambda: None)
        self.assertFalse(os.path.exists(self.open) or os.path.exists(self.pending))

    def test_an_answer_nobody_takes_stops_counting(self):
        self.touch(self.ask)
        self.assertIn("didn't take", dl.run(self.me, Keys(1), lambda *_: True, lambda: None))
        self.assertFalse(os.path.exists(self.pending))

    def test_a_link_in_the_answers_place_isnt_followed(self):
        self.touch(self.ask)
        elsewhere = os.path.join(self.dir, "elsewhere")
        os.symlink(elsewhere, self.open)
        with self.assertRaises(OSError):
            dl.run(self.me, Keys(1), lambda *_: True, lambda: None)
        self.assertFalse(os.path.exists(elsewhere) or os.path.exists(self.pending))


class BootLockTest(Base):
    def setUp(self):
        super().setUp()
        self.log = os.path.join(self.dir, "log")
        scripts, tools = os.path.join(self.dir, "scripts"), os.path.join(self.dir, "bin")
        os.mkdir(scripts)
        os.mkdir(tools)
        shutil.copy(BOOT_LOCK, scripts)
        self.script = os.path.join(scripts, "boot-lock")
        self.tool(os.path.join(scripts, "lock"), f'echo "lock $*" >> {self.log}')
        self.tools = tools
        self.hyprctl(f"touch {self.runtime}/nightdrive-apps-started")
        for name in ("gnome-keyring-daemon", "logger"):
            self.tool(os.path.join(tools, name), "exit 0")

    def tool(self, path, body):
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"#!/bin/bash\n{body}\n")
        os.chmod(path, 0o755)

    def hyprctl(self, body):
        self.tool(os.path.join(self.tools, "hyprctl"), f'echo "hyprctl $*" >> {self.log}; {body}')

    def boot(self):
        open(self.log, "w", encoding="utf-8").close()
        subprocess.run([self.script], check=True, timeout=30, env={
            "PATH": self.tools + ":/usr/bin:/bin", "XDG_RUNTIME_DIR": self.runtime,
            "NIGHTDRIVE_DISK_PENDING": self.pending})
        with open(self.log, encoding="utf-8") as f:
            return f.read().splitlines()

    OPENED = ["hyprctl eval NightdriveLocked(); NightdriveUnlocked()"]
    LOCKED = ["lock --boot"]

    def helper(self, answer):
        dl.TAKEN_S = 5
        t = threading.Thread(target=dl.run, args=(self.me, Keys(1), lambda *_: answer, lambda: None))
        t.start()
        self.addCleanup(t.join)
        self.assertTrue(dl.until(lambda: os.path.exists(self.pending), 5))
        return t

    def test_a_yes_opens_once(self):
        helper = self.helper(True)
        self.assertEqual(self.boot(), self.OPENED)
        helper.join()
        os.remove(self.runtime + "/nightdrive-apps-started")
        self.assertEqual(self.boot(), self.LOCKED)     # Hyprland crashed and started again

    def test_a_no_locks(self):
        self.helper(False)
        self.assertEqual(self.boot(), self.LOCKED)

    def test_without_roots_word_a_left_over_yes_locks(self):
        self.touch(self.open)
        self.assertEqual(self.boot(), self.LOCKED)

    def test_no_answer_locks(self):
        self.touch(self.pending)
        self.assertEqual(self.boot(), self.LOCKED)

    def test_a_session_that_didnt_start_locks(self):
        self.hyprctl("exit 1")
        self.helper(True)
        self.assertEqual(self.boot(), self.OPENED + self.LOCKED)


if __name__ == "__main__":
    unittest.main()
