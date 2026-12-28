#!/usr/bin/env python3
"""Lan Mouse's install.sh and pin with a fake curl (#6181): a build that is gone from GitHub is said in words, also to
sync's summary, and nothing is installed; a missing icon stops nothing; only a release is pinned.
`.github/ci/check.py --test plugins/lan-mouse/install_test.py`."""
import hashlib
import os
import platform
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CURL = """#!/bin/bash
while (( $# )); do case $1 in -o) out=$2; shift ;; https://*) url=$1 ;; esac; shift; done
[[ -z ${OFFLINE:-} ]] || { echo "curl: (6) Could not resolve host: github.com" >&2; exit 6; }
[[ -f $ASSETS/${url##*/} ]] || { echo "curl: (22) The requested URL returned error: 404" >&2; exit 22; }
cp "$ASSETS/${url##*/}" "$out"
"""


@unittest.skipUnless(platform.machine() in ("x86_64", "aarch64"), "Lan Mouse has no build for this machine")
class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home, self.assets, self.plugin, bin_ = (os.path.join(tmp.name, d) for d in ("home", "assets", "plugin", "bin"))
        for d in (self.home, self.assets, bin_):
            os.makedirs(d)
        shutil.copytree(HERE, self.plugin, ignore=shutil.ignore_patterns("__pycache__"))
        # Nothing here may reach the real services, bar, packages or sudo
        for name, text in {"curl": CURL, "rpm": "#!/bin/bash\n",
                           **dict.fromkeys(("systemctl", "qs", "sudo", "dnf"), "#!/bin/bash\nexit 1\n")}.items():
            with open(f"{bin_}/{name}", "w") as f:
                f.write(text)
            os.chmod(f"{bin_}/{name}", 0o755)
        self.why = os.path.join(tmp.name, "why")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
        self.env.update(HOME=self.home, ASSETS=self.assets, PATH=bin_ + ":" + os.environ["PATH"],
                        NIGHTDRIVE_INSTALL_WHY=self.why)
        self.asset = "lan-mouse-linux-" + {"aarch64": "arm64"}.get(platform.machine(), platform.machine())
        self.lib = os.path.join(self.home, ".local/lib/nightdrive/lan-mouse")
        self.put(self.asset, "a build")
        self.put("de.feschber.LanMouse.svg", "<svg/>")
        sums = {n: hashlib.sha256(t.encode()).hexdigest() for n, t in (("build", "a build"), ("icon", "<svg/>"))}
        with open(self.plugin + "/release.conf", "w") as f:
            f.write(f"tag=v9.9.9\ncommit={'a' * 40}\nx86_64_sha256={sums['build']}\naarch64_sha256={sums['build']}\n"
                    f"icon_sha256={sums['icon']}\n")
        os.makedirs(self.home + "/.local/bin")

    def put(self, name, text):
        with open(os.path.join(self.assets, name), "w") as f:
            f.write(text)

    def run_(self, *cmd, **env):
        return subprocess.run(["bash", f"{self.plugin}/{cmd[0]}", *cmd[1:]], env={**self.env, **env},
                              capture_output=True, text=True)

    def refused(self, why, **env):
        r = self.run_("install.sh", **env)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("Lan Mouse v9.9.9 not installed: ", r.stderr)
        self.assertIn(why, r.stderr)
        with open(self.why) as f:
            self.assertEqual(f.read(), r.stderr)
        self.assertFalse(os.path.exists(self.lib))

    def test_installs(self):
        r = self.run_("install.sh")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.access(self.lib + "/lan-mouse", os.X_OK))
        self.assertFalse(os.path.exists(self.why))
        self.assertEqual(self.run_("install.sh", "--current").returncode, 0)

    def test_gone_from_github(self):
        os.remove(os.path.join(self.assets, self.asset))
        self.refused("no longer there (404: https://github.com/")

    def test_offline(self):
        self.refused("Could not resolve host", OFFLINE="1")

    def test_another_file(self):
        self.put(self.asset, "something else")
        self.refused("doesn't match the sha256")

    def test_a_missing_icon_stops_nothing(self):
        os.remove(os.path.join(self.assets, "de.feschber.LanMouse.svg"))
        r = self.run_("install.sh")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("icon left out", r.stderr)
        self.assertTrue(os.path.exists(self.home + "/.local/share/applications/nightdrive-lan-mouse.desktop"))

    def test_old_key_names_are_respelled(self):
        """0.12.0 drops the whole config for one name it doesn't know"""
        d = self.home + "/.config/lan-mouse"
        os.makedirs(d)
        os.makedirs(self.home + "/dots")
        old = 'port = 4242\nrelease_bind = ["KeyRightalt", \'KeyPageup\', "KeyLeftCtrl"]\n[[clients]]\nhostname = "a"\n'
        with open(self.home + "/dots/config.toml", "w") as f:
            f.write(old)
        os.symlink(self.home + "/dots/config.toml", d + "/config.toml")
        for _ in range(2):
            self.assertEqual(self.run_("install.sh").returncode, 0)
        with open(d + "/config.toml") as f:
            self.assertEqual(f.read(), old.replace("Rightalt", "RightAlt").replace("Pageup", "PageUp"))
        self.assertTrue(os.path.islink(d + "/config.toml"))
        with open(d + "/config.toml.before-0.12.0") as f:
            self.assertEqual(f.read(), old)

    def test_a_config_without_old_names_is_left_alone(self):
        d = self.home + "/.config/lan-mouse"
        os.makedirs(d)
        with open(d + "/config.toml", "w") as f:
            f.write('release_bind = ["KeyLeftCtrl", "KeyRightAlt"]\n')
        self.assertEqual(self.run_("install.sh").returncode, 0)
        self.assertEqual(os.listdir(d), ["config.toml"])

    def test_a_failed_copy_isnt_installed(self):
        os.makedirs(self.lib + "/lan-mouse.new")      # install can't write a file over a folder's name
        os.makedirs(self.lib + "/lan-mouse.new/lan-mouse")
        r = self.run_("install.sh")
        self.assertEqual(r.returncode, 1)
        self.assertIn("couldn't write", r.stderr)
        self.assertFalse(os.path.exists(self.lib + "/tag"))

    def test_pin_takes_only_a_release(self):
        with open(self.plugin + "/release.conf") as f:
            before = f.read()
        r = self.run_("pin", "main-69958c6")
        self.assertEqual(r.returncode, 1)
        self.assertIn("isn't a release", r.stderr)
        with open(self.plugin + "/release.conf") as f:
            self.assertEqual(f.read(), before)


if __name__ == "__main__":
    unittest.main()
