#!/usr/bin/env python3
"""`check.py --test config/hypr/scripts/daemon_test.py`: scripts/daemon (#5947) with a systemctl and a systemd-run that only write
down their calls, in a throwaway home and runtime dir. That systemd then does bring them back is `nightdrive sandbox
crash`'s to show."""
import os
import socket
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "daemon")
FAKES = {
    "systemctl": """#!/bin/sh
echo "systemctl $*" >> "$FAKE/calls"
case "$*" in *SubState*) cat "$FAKE/state" 2>/dev/null ;; *Environment*) cat "$FAKE/env" 2>/dev/null ;; esac
exit 0
""",
    "systemd-run": """#!/bin/sh
echo "systemd-run $*" >> "$FAKE/calls"
[ -s "$FAKE/fails" ] && { cat "$FAKE/fails"; exit 1; }
exit 0
""",
    "logger": '#!/bin/sh\necho "logger $*" >> "$FAKE/calls"\n',
}


class DaemonTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.bin, self.run_dir = os.path.join(self.dir, "bin"), os.path.join(self.dir, "run")
        os.makedirs(self.bin)
        os.makedirs(os.path.join(self.run_dir, "systemd"))
        for name, body in FAKES.items():
            with open(os.path.join(self.bin, name), "w") as f:
                f.write(body)
            os.chmod(os.path.join(self.bin, name), 0o755)
        self.env = {"HOME": self.dir, "PATH": self.bin + ":/usr/bin:/bin", "XDG_RUNTIME_DIR": self.run_dir,
                    "FAKE": self.dir, "HYPRLAND_INSTANCE_SIGNATURE": "sig", "QT_QPA_PLATFORM": "wayland;xcb",
                    "JOURNAL_STREAM": "1:2"}

    def manager(self):
        """A user's systemd: its private socket is there."""
        s = socket.socket(socket.AF_UNIX)
        self.addCleanup(s.close)
        s.bind(os.path.join(self.run_dir, "systemd/private"))

    def write(self, name, text):
        with open(os.path.join(self.dir, name), "w") as f:
            f.write(text)

    def daemon(self, *args):
        r = subprocess.run([SCRIPT, *args], env=self.env, capture_output=True, text=True, timeout=20)
        try:
            with open(os.path.join(self.dir, "calls")) as f:
                return r, f.read()
        except OSError:
            return r, ""

    def test_starts_a_unit_with_the_sessions_environment(self):
        self.manager()
        r, calls = self.daemon("start", "lid", "--", "echo", "ran here", "$HOME")
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)
        run = next(line for line in calls.splitlines() if line.startswith("systemd-run"))
        for part in ("--unit=nightdrive-daemon-lid.service", "Restart=always", "RestartPreventExitStatus=0", "ManagedOOMPreference=omit", "/daemon ended lid", "StartLimitIntervalSec=0",
                     "--setenv=QT_QPA_PLATFORM", "--setenv=HYPRLAND_INSTANCE_SIGNATURE", "--expand-environment=no",
                     "/daemon alive", "OnFailure=nightdrive-unit-failed@nightdrive-daemon-lid.service"):
            self.assertIn(part, run)
        self.assertTrue(run.endswith("-- echo ran here $HOME"), run)
        self.assertNotIn("--setenv=JOURNAL_STREAM", run)
        self.assertNotIn("KillMode=process", run)
        with open(os.path.join(self.run_dir, "nightdrive/daemons/lid")) as f:
            self.assertEqual(f.read(), "sig\n")

    def test_the_users_programs_are_left_alone(self):
        self.manager()
        self.assertIn("KillMode=process", self.daemon("start", "desktop-shell", "--apps", "--", "true")[1])

    def test_start_leaves_a_running_one_alone_but_not_an_earlier_sessions(self):
        self.manager()
        self.write("state", "running\n")
        self.write("env", "A=1 HYPRLAND_INSTANCE_SIGNATURE=sig B=2\n")
        self.assertNotIn("systemd-run", self.daemon("start", "lid", "--", "true")[1])
        self.assertIn("systemd-run", self.daemon("restart", "lid", "--", "true")[1])
        os.remove(os.path.join(self.dir, "calls"))
        self.write("env", "HYPRLAND_INSTANCE_SIGNATURE=old\n")
        calls = self.daemon("start", "lid", "--", "true")[1]
        self.assertLess(calls.index("systemctl --user stop"), calls.index("systemd-run"))

    def test_runs_it_anyway(self):
        """Without a systemd (the sandbox), or one that refuses: unsupervised rather than not at all."""
        self.assertEqual(self.daemon("start", "lid", "--", "echo", "here")[0].stdout, "here\n")
        self.manager()
        self.write("fails", "Failed to start transient service unit: no\n")
        r, calls = self.daemon("start", "lid", "--", "echo", "here")
        self.assertEqual(r.stdout, "here\n")
        self.assertIn("isn't supervised: Failed to start", calls)

    def test_a_program_that_isnt_installed_is_no_daemon(self):
        self.manager()
        r, calls = self.daemon("start", "nm-applet", "--", "no-such-program")
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("systemd-run", calls)
        self.assertFalse(os.path.exists(os.path.join(self.run_dir, "nightdrive/daemons/nm-applet")))

    def test_alive_until_its_hyprland_is_gone(self):
        self.assertEqual(self.daemon("alive")[0].returncode, 1)      # no such Hyprland
        folder = os.path.join(self.run_dir, "hypr/sig")
        os.makedirs(folder)
        self.write("run/hypr/sig/hyprland.lock", f"{os.getpid()}\nwayland-1\n")
        self.assertEqual(self.daemon("alive")[0].returncode, 1)      # its pid is another program's by now
        with open(os.path.join(self.dir, "Hyprland"), "wb") as f, open("/usr/bin/sleep", "rb") as sleep:
            f.write(sleep.read())
        os.chmod(os.path.join(self.dir, "Hyprland"), 0o755)
        p = subprocess.Popen([os.path.join(self.dir, "Hyprland"), "30"])
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.write("run/hypr/sig/hyprland.lock", f"{p.pid}\nwayland-1\n")
        self.assertEqual(self.daemon("alive")[0].returncode, 0)
        del self.env["HYPRLAND_INSTANCE_SIGNATURE"]
        self.assertEqual(self.daemon("alive")[0].returncode, 0)      # nothing to tell by

    def test_notes_only_one_that_ended_with_0(self):
        self.manager()
        self.daemon("start", "vm-display", "--", "true")
        path = os.path.join(self.run_dir, "nightdrive/daemons/vm-display")
        for code, status, text in (("killed", "TERM", "sig\n"), ("exited", "1", "sig\n"), ("exited", "0", "sig\nended\n")):
            self.env.update(EXIT_CODE=code, EXIT_STATUS=status)
            self.daemon("ended", "vm-display")
            with open(path) as f:
                self.assertEqual(f.read(), text)

    def test_a_bad_name_is_refused(self):
        self.assertEqual(self.daemon("start", "a b", "--", "true")[0].returncode, 2)


if __name__ == "__main__":
    unittest.main()
