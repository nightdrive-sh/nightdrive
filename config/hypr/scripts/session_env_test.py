#!/usr/bin/env python3
"""A command outside the desktop's session finds it (session_env.py, #5019), in a runtime folder of its own with a
stubbed systemctl. Run through .github/ci/check.py --test config/hypr/scripts/session_env_test.py."""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "../../.."))
sys.path.insert(0, HERE)
import ndsettings_apply  # noqa: E402
import session_env  # noqa: E402

SIG = session_env.SIGNATURE
GONE = 2 ** 30      # a pid above any pid_max


class SessionEnv(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.bin = os.path.join(self.dir, "bin")
        os.makedirs(self.bin)
        self.manager("")
        self.env = {"XDG_RUNTIME_DIR": self.dir, "HOME": self.dir, "PATH": self.bin + ":/usr/bin:/bin",
                    "NIGHTDRIVE_SIGNALS": "true"}

    def stub(self, name, text):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o755)

    def manager(self, lines):
        self.stub("systemctl", "#!/bin/sh\n[ \"$2\" = show-environment ] || exit 1\ncat <<'E'\n%s\nE\n" % lines)

    def instance(self, sig, pid=None, wayland="wayland-1", at=1000):
        d = os.path.join(self.dir, "hypr", sig)
        os.makedirs(d)
        open(os.path.join(d, ".socket.sock"), "w").close()
        with open(os.path.join(d, "hyprland.lock"), "w") as f:
            f.write("%d\n%s\n" % (pid or os.getpid(), wayland))
        os.utime(d, (at, at))

    def missing(self, **env):
        with mock.patch.dict(os.environ, PATH=self.env["PATH"]):     # where subprocess looks for systemctl
            return session_env.missing({**self.env, **env})

    def test_the_session_of_the_users_systemd(self):
        self.instance("desk")
        self.manager("%s=desk\nDISPLAY=:0\nXDG_SESSION_TYPE=wayland\nDBUS_SESSION_BUS_ADDRESS=unix:path=/x\nSECRET=no" % SIG)
        self.assertEqual(self.missing(XDG_SESSION_TYPE="tty", DISPLAY="localhost:10.0", DBUS_SESSION_BUS_ADDRESS="mine"),
                         {SIG: "desk", "WAYLAND_DISPLAY": "wayland-1", "DISPLAY": ":0", "XDG_SESSION_TYPE": "wayland"})
        self.assertEqual(self.missing()["DBUS_SESSION_BUS_ADDRESS"], "unix:path=/x")

    def test_the_newest_running_one_without_it(self):
        self.instance("old")
        self.instance("new", wayland="wayland-2", at=2000)
        self.instance("crashed", pid=GONE, at=3000)
        self.manager("%s=crashed\nDISPLAY=:9" % SIG)
        self.assertEqual(self.missing(), {SIG: "new", "WAYLAND_DISPLAY": "wayland-2"})

    def test_nothing_in_the_session_itself(self):
        self.instance("mine")
        self.instance("other", at=2000)
        self.assertEqual(self.missing(**{SIG: "mine"}), {})

    def test_a_signature_of_a_session_gone(self):
        self.instance("now")
        self.assertEqual(self.missing(**{SIG: "before"})[SIG], "now")

    def test_nothing_without_a_desktop(self):
        self.manager("%s=desk" % SIG)
        self.assertEqual(self.missing(), {})                        # logged out; systemd still has its variables
        self.instance("desk", pid=GONE)
        self.assertEqual(self.missing(), {})

    def test_no_runtime_dir_no_search(self):
        self.instance("desk")
        self.assertEqual(self.missing(XDG_RUNTIME_DIR=""), {})

    def test_a_settings_apply_gets_it(self):
        self.instance("desk")
        log = os.path.join(self.dir, "log")
        self.stub("hyprctl", "#!/bin/sh\n[ -n \"$%s\" ] || exit 1\necho \"$%s $WAYLAND_DISPLAY $*\" >> '%s'\n" % (SIG, SIG, log))
        out = []
        with mock.patch.dict(os.environ, self.env, clear=True):
            ndsettings_apply.run(["app-keys.json"], out, "desk")
        self.assertEqual(out, [])
        with open(log) as f:
            self.assertEqual(f.read(), "desk wayland-1 reload\n")

    def test_plugins_off_here_gets_it(self):
        self.instance("desk")
        log = os.path.join(self.dir, "log")
        for name in ("hyprctl", "qs"):
            self.stub(name, "#!/bin/sh\necho \"%s $%s $WAYLAND_DISPLAY $*\" >> '%s'\n" % (name, SIG, log))
        os.makedirs(os.path.join(self.dir, ".cache/nightdrive"))
        with open(os.path.join(self.dir, ".cache/nightdrive/plugins"), "w") as f:
            f.write("another\n")        # the list changes, so Hyprland reloads
        r = subprocess.run([os.path.join(ROOT, "bin/nightdrive"), "plugins", "off", "keep-awake", "--here"],
                           env={**self.env, "NIGHTDRIVE_HOST": "desk"}, stdin=subprocess.DEVNULL, capture_output=True,
                           text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(log) as f:
            calls = f.read().splitlines()
        self.assertIn("hyprctl desk wayland-1 reload", calls)
        self.assertIn("qs desk wayland-1 ipc call bar refresh", calls)


if __name__ == "__main__":
    unittest.main()
