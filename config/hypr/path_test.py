#!/usr/bin/env python3
"""`check.py --test config/hypr/path_test.py`: the session's PATH has the user's own commands, once (#5984). path.lua with
a stand-in hl, and environment.d's file against it, as the two must agree."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONF = HERE.parent / "environment.d/50-nightdrive-path.conf"
GENERATOR = "/usr/lib/systemd/user-environment-generators/30-systemd-environment-d-generator"
HOME = "/home/someone"
OWN = f"{HOME}/.local/bin:{HOME}/bin"
STAND_IN = 'hl = { env = function(k, v) print(k .. "=" .. v) end }; dofile("path.lua")'


@unittest.skipUnless(shutil.which("lua"), "needs lua")
class PathTest(unittest.TestCase):
    def path(self, given):
        env = {"HOME": HOME, **({} if given is None else {"PATH": given})}
        p = subprocess.run([shutil.which("lua"), "-e", STAND_IN], cwd=HERE, env=env, capture_output=True, text=True)
        self.assertEqual(p.stderr, "")
        return p.stdout.strip()

    def test_added_first_and_the_rest_kept(self):
        self.assertEqual(self.path("/usr/local/bin:/usr/bin:/opt/x"), f"PATH={OWN}:/usr/local/bin:/usr/bin:/opt/x")

    def test_never_twice(self):
        for given in (f"{OWN}:/usr/bin", f"/usr/bin:{HOME}/.local/bin", f"{HOME}/bin:/usr/bin:{OWN}"):
            self.assertEqual(self.path(given), f"PATH={OWN}:/usr/bin", given)

    def test_no_path_at_all(self):
        self.assertEqual(self.path(None), f"PATH={OWN}:/usr/local/bin:/usr/bin")

    @unittest.skipUnless(os.access(GENERATOR, os.X_OK), "needs systemd's environment.d generator")
    def test_the_users_systemd_gets_the_same_at_every_reload(self):
        with tempfile.TemporaryDirectory() as home:
            conf = Path(home, ".config/environment.d")
            conf.mkdir(parents=True)
            shutil.copy(CONF, conf)
            env = {"HOME": home, "PATH": "/usr/bin"}
            for _ in range(3):      # systemd gives a daemon-reload's run what the last one made
                out = subprocess.run([GENERATOR], env=env, capture_output=True, text=True, check=True).stdout
                env.update(line.split("=", 1) for line in out.splitlines() if "=" in line)
                self.assertEqual(env["PATH"].replace(home, HOME), self.path("/usr/bin")[5:])

    def test_fedoras_bashrc_adds_nothing_to_it(self):
        rc = 'if ! [[ "$PATH" =~ "$HOME/.local/bin:$HOME/bin:" ]]; then PATH="$HOME/.local/bin:$HOME/bin:$PATH"; fi; echo "PATH=$PATH"'
        path = self.path("/usr/bin")
        p = subprocess.run([shutil.which("bash"), "-c", rc], env={"HOME": HOME, "PATH": path[5:]}, capture_output=True, text=True)
        self.assertEqual(p.stdout.strip(), path)


if __name__ == "__main__":
    unittest.main()
