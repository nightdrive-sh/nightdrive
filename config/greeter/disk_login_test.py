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
from unittest import mock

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
        # In CI the tests are root in name only (.github/ci/guard.py), and the kernel refuses such a root setgroups. The
        # helper is right to stop there, so only the call is made up here; AsUserTest holds what it is called with (#6245)
        groups = mock.patch.object(os, "setgroups")
        groups.start()
        self.addCleanup(groups.stop)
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
            said = dl.run(entry, keys, self.fail, lambda: told.append(os.path.exists(self.pending)))[1]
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
        self.assertIn("isn't the login password", dl.run(self.me, keys, lambda *_: False, lambda: None)[1])
        self.assertFalse(os.path.exists(self.open) or os.path.exists(self.pending))

    def test_an_error_in_pam_ends_pending(self):
        self.touch(self.ask)
        with self.assertRaises(OSError):
            dl.run(self.me, Keys(1), lambda *_: os.stat("/nonexistent"), lambda: None)
        self.assertFalse(os.path.exists(self.open) or os.path.exists(self.pending))

    def test_an_answer_nobody_takes_stops_counting(self):
        self.touch(self.ask)
        self.assertIn("didn't take", dl.run(self.me, Keys(1), lambda *_: True, lambda: None)[1])
        self.assertFalse(os.path.exists(self.pending))

    def test_a_link_in_the_answers_place_isnt_followed(self):
        self.touch(self.ask)
        elsewhere = os.path.join(self.dir, "elsewhere")
        os.symlink(elsewhere, self.open)
        with self.assertRaises(OSError):
            dl.run(self.me, Keys(1), lambda *_: True, lambda: None)
        self.assertFalse(os.path.exists(elsewhere) or os.path.exists(self.pending))


    def test_touch_id_is_armed_after_its_boot_step(self):
        """A password given before Aurora's boot step is lost to Touch ID; the session doesn't wait for it"""
        self.touch(self.ask)
        keys, seen, waits = Keys(1), [], [True, True, False]

        def check(_user, _runtime, service=dl.SERVICE):
            seen.append((service, os.path.exists(self.pending), len(waits), keys.forgotten))
            return True
        dl.boot(self.me, keys, check, lambda: None, lambda: waits.pop(0))
        self.assertEqual(seen, [(dl.SERVICE, True, 3, False), (dl.TOUCHID_SERVICE, False, 0, False)])
        self.assertTrue(keys.forgotten)

    def test_no_touch_id_without_the_step_or_the_password(self):
        for answer, waits in ((True, lambda: None), (False, self.fail)):
            self.touch(self.ask)
            keys, seen = Keys(1), []
            dl.boot(self.me, keys, lambda *a: seen.append(a) or answer, lambda: None, waits)
            self.assertEqual(len(seen), 1)
            self.assertTrue(keys.forgotten)
            if os.path.exists(self.open):
                os.remove(self.open)

    def test_the_password_is_forgotten_after_an_error(self):
        self.touch(self.ask)
        keys = Keys(1)
        with self.assertRaises(OSError):
            dl.boot(self.me, keys, lambda *_: os.stat("/nonexistent"), lambda: None)
        self.assertTrue(keys.forgotten)

    @unittest.skipUnless(shutil.which("keyctl"), "no keyctl")
    def test_a_forgotten_key_is_gone_not_revoked(self):
        """In a session keyring of its own, never the user's"""
        code = ("import importlib.util, subprocess, sys\n"
                "s = importlib.util.spec_from_file_location('d', sys.argv[1]); d = importlib.util.module_from_spec(s)\n"
                "s.loader.exec_module(d); d.KEYS = (b'nd-test-6178',); k = d.Keys()\n"
                "subprocess.run(['keyctl', 'add', 'user', 'nd-test-6178', 'x', '@s'], check=True, stdout=2)\n"
                "a = len(k.find()); k.forget()\n"
                # The kernel takes it out in the background, a moment later; a revoked one would stay for minutes
                "import ctypes\n"
                "gone = lambda: not k.find() and ctypes.get_errno() == 126\n"
                "print(a, d.until(gone, 10))\n")
        r = subprocess.run(["keyctl", "session", "-", "python3", "-I", "-c", code, os.path.join(HERE, "disk-login.py")],
                           capture_output=True, text=True, timeout=20)
        if "Joined" not in r.stderr:
            self.skipTest("no kernel keyring here")
        self.assertEqual(r.stdout.split(), ["1", "True"], r.stderr)   # 126: ENOKEY, not EKEYREVOKED


class AsUserTest(Base):
    """Root's rights are given up whole before the user's folder is written, whoever runs the tests (#6245)"""
    def setUp(self):
        super().setUp()
        self.calls = mock.Mock()
        for name, value in (("geteuid", 0), ("getegid", 0), ("getgroups", [0, 7])):
            self.replace(name, mock.Mock(return_value=value))
        for name in ("setgroups", "setegid", "seteuid"):
            self.replace(name, getattr(self.calls, name))
        self.user = mock.Mock(pw_uid=1234, pw_gid=5678)

    def replace(self, name, by):
        patch = mock.patch.object(os, name, by)
        patch.start()
        self.addCleanup(patch.stop)

    def test_groups_go_first_and_all_comes_back(self):
        with self.assertRaises(KeyError), dl.as_user(self.user):
            self.assertEqual(self.calls.mock_calls,
                             [mock.call.setgroups([]), mock.call.setegid(5678), mock.call.seteuid(1234)])
            self.calls.reset_mock()
            raise KeyError      # an error in there gives root its rights back too
        self.assertEqual(self.calls.mock_calls,
                         [mock.call.seteuid(0), mock.call.setegid(0), mock.call.setgroups([0, 7])])

    def test_no_answer_when_a_right_cant_be_given_up(self):
        for name in ("setgroups", "setegid", "seteuid"):
            with self.subTest(name):
                self.touch(self.ask)
                getattr(self.calls, name).side_effect = PermissionError
                with self.assertRaises(PermissionError):
                    dl.run(self.me, Keys(1), lambda *_: True, lambda: None)
                self.assertFalse(os.path.exists(self.open) or os.path.exists(self.pending))
                getattr(self.calls, name).side_effect = None


class BootLockTest(Base):
    def setUp(self):
        super().setUp()
        self.log = os.path.join(self.dir, "log")
        scripts, tools = os.path.join(self.dir, "scripts"), os.path.join(self.dir, "bin")
        os.mkdir(scripts)
        os.mkdir(tools)
        shutil.copy(BOOT_LOCK, scripts)
        self.script = os.path.join(scripts, "boot-lock")
        self.tool(os.path.join(scripts, "lock"), f'echo "lock $*${{NIGHTDRIVE_LOCK_DISK:+ after $NIGHTDRIVE_LOCK_DISK}}" >> {self.log}')
        self.tools = tools
        self.hyprctl(f"touch {self.runtime}/nightdrive-apps-started")
        for name in ("gnome-keyring-daemon", "logger"):
            self.tool(os.path.join(tools, name), "exit 0")
        self.tool(os.path.join(tools, "wpctl"), "echo '  * node.name = \"audio_effect.x\"'")
        self.played = os.path.join(self.dir, "played")
        self.tool(os.path.join(tools, "pw-play"), f'echo "${{@: -1}}" >> {self.played}')
        os.makedirs(self.dir + "/.config/greeter")
        shutil.copy(os.path.join(HERE, "startup-sound.sh"), self.dir + "/.config/greeter")
        self.splash, self.conf = os.path.join(self.dir, "splash"), os.path.join(self.dir, "plymouthd.conf")
        os.mkdir(self.splash)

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
            "NIGHTDRIVE_DISK_PENDING": self.pending, "HOME": self.dir,
            "NIGHTDRIVE_SPLASH": self.splash, "NIGHTDRIVE_SPLASH_CONF": self.conf})
        with open(self.log, encoding="utf-8") as f:
            return f.read().splitlines()

    OPENED = ["hyprctl eval NightdriveLocked(); NightdriveUnlocked()"]
    LOCKED = ["lock --boot"]
    AFTER_DISK = ["lock --boot after asked"]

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
        self.assertTrue(dl.until(lambda: os.path.exists(self.played), 10), "no startup sound")
        with open(self.played, encoding="utf-8") as f:
            self.assertEqual(f.read(), self.dir + "/.config/greeter/sounds/startup.wav\n")
        helper.join()
        os.remove(self.runtime + "/nightdrive-apps-started")
        self.assertEqual(self.boot(), self.LOCKED)     # Hyprland crashed and started again

    def test_a_no_locks(self):
        self.helper(False)
        self.assertEqual(self.boot(), self.AFTER_DISK)
        self.assertFalse(os.path.exists(self.played))      # the login screen plays it

    def test_the_logo_is_ready_only_after_our_splash_with_it(self):
        logo, ours = self.splash + "/logo-10.png", "[Daemon]\nDeviceScale=1\nTheme=nightdrive\n"
        for conf, drawn, said in ((ours, True, "logo"), (ours, False, "asked"),
                                  ("[Daemon]\nTheme=bgrt\n#Theme=nightdrive\n", True, "asked")):
            with self.subTest(conf=conf, drawn=drawn):
                with open(self.conf, "w", encoding="utf-8") as f:
                    f.write(conf)
                if drawn:
                    self.touch(logo)
                elif os.path.exists(logo):
                    os.remove(logo)
                helper = self.helper(False)
                self.assertEqual(self.boot(), ["lock --boot after " + said])
                helper.join()
                os.remove(self.ask)     # one left over would have the next helper answer before the session is up
        self.assertEqual(self.boot(), self.LOCKED)         # the disk's password wasn't asked

    def test_without_roots_word_a_left_over_yes_locks(self):
        self.touch(self.open)
        self.assertEqual(self.boot(), self.LOCKED)

    def test_no_answer_locks(self):
        self.touch(self.pending)
        self.assertEqual(self.boot(), self.AFTER_DISK)

    def test_a_session_that_didnt_start_locks(self):
        self.hyprctl("exit 1")
        self.helper(True)
        self.assertEqual(self.boot(), self.OPENED + self.LOCKED)


if __name__ == "__main__":
    unittest.main()
