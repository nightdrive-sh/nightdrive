"""nightdrive bench from a shell outside the desktop (#6052), in a runtime folder of its own with a stubbed hyprctl,
pgrep and systemctl: it finds the desktop or says in one line why not. Nothing is measured."""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import bench_session as session  # noqa: E402

SIG = session.session_env.SIGNATURE
ON = '[{"name": "DP-1", "dpmsStatus": true}]'
OFF = '[{"name": "DP-1", "dpmsStatus": false}, {"name": "HEADLESS-test", "dpmsStatus": true}]'


class Session(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.bin = os.path.join(self.dir, "bin")
        os.makedirs(self.bin)
        self.stub("systemctl", "exit 1")
        self.pgrep()
        self.stub("qs", "exit 1")
        self.screens(ON)
        # An ssh shell's: the runtime folder, and none of the desktop's variables
        self.env = {"XDG_RUNTIME_DIR": self.dir, "HOME": self.dir, "PATH": self.bin + ":/usr/bin:/bin"}

    def stub(self, name, text):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write("#!/bin/sh\n" + text + "\n")
        os.chmod(path, 0o755)

    def pgrep(self, match=None):
        """The desks' shells run (those started by instance()), and what has match in its command."""
        shells = " ".join(str(p.pid) for p in getattr(self, "shells", []))
        also = f'*{match}*) echo 1;; ' if match else ""
        self.stub("pgrep", f'case "$*" in *"-x -f qs") echo {shells};; {also}*) exit 1;; esac')

    def screens(self, said):
        self.stub("hyprctl", f"[ \"${SIG}\" = desk ] || exit 1\ncat <<'E'\n{said}\nE")

    def instance(self, sig, pid=None):
        d = os.path.join(self.dir, "hypr", sig)
        os.makedirs(d)
        open(os.path.join(d, ".socket.sock"), "w").close()
        with open(os.path.join(d, "hyprland.lock"), "w") as f:
            f.write(f"{pid or os.getpid()}\nwayland-{sig}\n")
        if not pid:
            self.shell(sig)

    def shell(self, sig):
        p = subprocess.Popen(["sleep", "60"], env={"PATH": "/usr/bin:/bin", SIG: sig, "QV4_FORCE_INTERPRETER": "1",
                                                   "QT_QPA_PLATFORMTHEME": f"theme-{sig}", "SECRET": "no"})
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.shells = [*getattr(self, "shells", []), p]
        self.pgrep()

    def enter(self, **env):
        """The desktop's variables as bench has them then."""
        with mock.patch.dict(os.environ, {**self.env, **env}, clear=True):
            session.enter()
            self.entered = dict(os.environ)
            return os.environ.get(SIG), os.environ.get("WAYLAND_DISPLAY")

    def refused(self, words, **env):
        with self.assertRaisesRegex(session.NoDesktop, words) as e:
            self.enter(**env)
        self.assertNotIn("\n", str(e.exception))

    def test_the_only_running_desktop_is_found(self):
        self.instance("desk")
        self.instance("crashed", pid=2 ** 30)       # its folder stays
        self.assertEqual(self.enter(), ("desk", "wayland-desk"))
        self.assertEqual(self.enter(**{SIG: "crashed"}), ("desk", "wayland-desk"))      # a tmux from before a login

    def test_none_and_several(self):
        self.refused("no Nightdrive desktop")
        self.instance("desk")
        self.instance("other")
        self.refused(r"2 desktops run here.*desk, other")
        self.assertEqual(self.enter(**{SIG: "desk"}), ("desk", "wayland-desk"))         # chosen by hand

    def test_the_apps_start_as_that_desktop_starts_them(self):
        """Qt's interpreter in place of its JIT, or the numbers over ssh aren't those of the desk."""
        self.instance("other")
        self.instance("desk")
        self.enter(**{SIG: "desk", "QT_QPA_PLATFORMTHEME": "mine"})
        self.assertEqual((self.entered["QV4_FORCE_INTERPRETER"], self.entered["QT_QPA_PLATFORMTHEME"]), ("1", "theme-desk"))
        self.assertNotIn("SECRET", self.entered)
        self.shells = []
        self.pgrep()
        self.refused("shell doesn't run", **{SIG: "desk"})

    def test_no_runtime_folder(self):
        self.refused("XDG_RUNTIME_DIR", XDG_RUNTIME_DIR="")

    def test_what_would_spoil_the_numbers(self):
        self.instance("desk")
        self.screens(OFF)
        self.refused("screen is off")
        self.screens("")
        self.refused("doesn't answer")
        self.screens(ON)
        self.pgrep("greeter")
        self.refused("locked")
        self.pgrep("screensaver")
        self.refused("screensaver")

    def test_one_screen_on_is_enough(self):
        self.instance("desk")
        self.screens('[{"name": "DP-1", "dpmsStatus": false}, {"name": "DP-2", "dpmsStatus": true}]')
        self.assertEqual(self.enter()[0], "desk")

    def test_the_command_says_it_in_one_line(self):
        r = subprocess.run([sys.executable, os.path.join(HERE, "bench"), "notes"], env=self.env, cwd=self.dir,
                           capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual((r.returncode, r.stdout, len(r.stderr.splitlines())), (1, "", 1), r.stderr)
        self.assertTrue(r.stderr.startswith("bench: no Nightdrive desktop"), r.stderr)


if __name__ == "__main__":
    unittest.main()
