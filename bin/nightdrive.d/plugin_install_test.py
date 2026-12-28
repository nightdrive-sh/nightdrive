#!/usr/bin/env python3
"""nightdrive plugins install NAME… (#6186): several in the order given, a failure not stopping the rest, an unknown name
said before anything is installed, the summary and the exit status; and off, on and remove refuse a second name instead
of passing over it. The plugins are external ones made here, in a throwaway HOME, with sudo and systemctl as stubs.
Run through .github/ci/check.py --test bin/nightdrive.d/plugin_install_test.py."""
import json, os, signal, subprocess, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ND = os.path.join(os.path.dirname(os.path.dirname(HERE)), "bin/nightdrive")
STUB = '#!/bin/bash\necho "${0##*/} $*" >> "$LOG"\n'
PLUGINS = {"one": "echo one >> $LOG", "two": "echo two >> $LOG; echo 'no disk' > $NIGHTDRIVE_INSTALL_WHY; exit 3",
           "three": "echo three >> $LOG", "four": "echo four >> $LOG; exit 4"}


class PluginInstall(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.home = os.path.join(tmp.name, "home")
        self.log = os.path.join(tmp.name, "log")
        self.external = os.path.join(self.home, ".local/share/nightdrive/plugins")
        for id, install in PLUGINS.items():
            os.makedirs(os.path.join(self.external, id))
            with open(os.path.join(self.external, id, "plugin.conf"), "w") as f:
                f.write(f"name={id.title()} Plugin\ninstall={install}\ninstalled=false\n")
        stubs = os.path.join(tmp.name, "stubs"); os.makedirs(stubs)
        for n in ("sudo", "systemctl", "qs", "hyprctl"):
            p = os.path.join(stubs, n)
            with open(p, "w") as f: f.write(STUB)
            os.chmod(p, 0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "HYPRLAND_", "WAYLAND_", "DBUS_"))}
        self.env = {**env, "HOME": self.home, "LOG": self.log, "NIGHTDRIVE_SIGNALS": "true", "NIGHTDRIVE_HOST": "desk",
                    "PATH": f"{stubs}:/usr/bin:/bin"}

    def nd(self, *args, code=0):
        r = subprocess.run([ND, *args], env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r

    def logged(self):
        try:
            with open(self.log) as f: return f.read().splitlines()
        except FileNotFoundError: return []

    def ran(self):
        return [l for l in self.logged() if l in PLUGINS]

    def test_all_in_order(self):
        r = self.nd("plugins", "install", "three", "one")
        self.assertEqual(self.ran(), ["three", "one"])
        self.assertIn("Installed: Three Plugin, One Plugin.\n", r.stdout)
        self.assertNotIn("Failed", r.stderr)

    def test_a_failure_doesnt_stop_the_rest(self):
        r = self.nd("plugins", "install", "two", "one", "four", "three", code=1)
        self.assertEqual(self.ran(), ["two", "one", "four", "three"])
        self.assertIn("Installed: One Plugin, Three Plugin.\n", r.stdout)
        self.assertIn("Failed: Two Plugin: no disk", r.stderr)
        self.assertIn("Failed: Four Plugin: its installer failed (exit 4)\n", r.stderr)
        self.assertIn("Run again: nightdrive plugins install two four\n", r.stderr)

    def test_an_unknown_name_installs_nothing(self):
        r = self.nd("plugins", "install", "one", "nope", "three", "nada", code=1)
        self.assertEqual(self.ran(), [])
        self.assertIn("Unknown plugin: nope\nUnknown plugin: nada\nNothing installed", r.stderr)

    def test_twice_is_once(self):
        self.nd("plugins", "install", "one", "One Plugin", "three")
        self.assertEqual(self.ran(), ["one", "three"])

    def test_one_and_none(self):
        self.nd("plugins", "install", "one")
        self.nd("plugins", "install", "four", code=4)       # one alone: its installer's own exit status
        self.assertEqual(self.ran(), ["one", "four"])
        self.assertIn("usage:", self.nd("plugins", "install", code=2).stderr)

    def test_ctrl_c_ends_a_flatpak_whole_and_the_rest(self):
        # remote-add is interrupted: the install after it doesn't start, nor the next plugin
        with open(os.path.join(self.external, "one", "plugin.conf"), "w") as f:
            f.write("name=One Plugin\ninstall=flatpak org.example.One\ninstalled=false\n")
        stub = os.path.join(self.env["PATH"].split(":")[0], "flatpak")
        with open(stub, "w") as f: f.write(STUB + "exec sleep 20\n")
        os.chmod(stub, 0o755)
        p = subprocess.Popen([ND, "plugins", "install", "one", "three"], env=self.env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        end = time.time() + 20
        while not any(l.startswith("flatpak remote-add") for l in self.logged()) and time.time() < end: time.sleep(0.05)
        time.sleep(0.3)
        os.killpg(p.pid, signal.SIGINT)
        _, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 130, err)
        self.assertFalse(any(l.startswith("flatpak install") for l in self.logged()))
        self.assertEqual(self.ran(), [])
        self.assertIn("Three Plugin: not tried", err)

    def test_no_cached_root_for_an_external_one(self):
        self.nd("plugins", "install", "one", "three")
        log = self.logged()
        for n in ("one", "three"):
            self.assertEqual(log[log.index(n) - 1], "sudo -k")

    def test_apps_names_every_unknown_one(self):
        r = self.nd("apps", "install", "notes", "one", "nope", code=1)
        self.assertIn("Unknown app: one ", r.stderr)
        self.assertIn("Unknown app: nope ", r.stderr)

    def test_off_on_and_remove_take_one(self):
        for args in (("off", "one", "three"), ("off", "one", "--here", "three"), ("on", "one", "three"),
                     ("remove", "one", "three", "--force"), ("remove", "--force", "one", "three"),
                     ("remove", "one", "--force", "three")):
            with self.subTest(args):
                self.assertIn("one at a time", self.nd("plugins", *args, code=2).stderr)
        self.assertTrue(os.path.isdir(os.path.join(self.external, "one")))
        self.assertFalse(os.path.exists(os.path.join(self.home, ".local/state/nightdrive/plugins-off/one")))
        self.nd("plugins", "remove", "one", "--force")
        self.assertFalse(os.path.exists(os.path.join(self.external, "one")))

    def listed(self):
        """sync's list of programs"""
        try:
            with open(os.path.join(self.home, ".config/nightdrive/settings/programs.json")) as f: return json.load(f)
        except FileNotFoundError: return {}

    def story(self, cmd):
        tool = os.path.join(os.path.dirname(os.path.dirname(HERE)), "plugins/story/bin/story")
        r = subprocess.run([tool, cmd], env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_an_apps_own_install_and_uninstall_keep_syncs_list(self):
        # #6196: one of Nightdrive's own, which `plugins remove` refuses, so its `uninstall` is what takes it off
        self.story("install")
        self.assertEqual(self.listed(), {"plugin:story": {}})
        self.story("uninstall")
        self.assertEqual(self.listed(), {"removed:plugin:story": {}})
        self.nd("plugins", "install", "story")
        self.assertEqual(self.listed(), {"plugin:story": {}})
        self.story("uninstall")
        self.env["NIGHTDRIVE_INSTALL"] = "1"       # as install.sh and update
        self.nd("plugins", "install", "story")
        self.assertEqual(self.listed(), {"removed:plugin:story": {}})

    def test_an_uninstall_of_one_skipped_here_leaves_it_to_the_others(self):
        self.story("install")
        self.nd("sync", "programs", "skip", "plugin", "story")
        self.story("uninstall")
        self.assertEqual(self.listed(), {"plugin:story": {}})
        with open(os.path.join(self.home, ".config/nightdrive/settings/machines/desk/programs.json")) as f:
            self.assertEqual(json.load(f), {"plugin:story": None})

    def test_the_installers_word_reaches_an_app(self):
        # A failed installer's app isn't listed: NIGHTDRIVE_INSTALLING leaves it to plugin_run
        with open(os.path.join(self.external, "one", "plugin.conf"), "w") as f:
            f.write("name=One Plugin\ninstall=echo $NIGHTDRIVE_INSTALLING >> $LOG; exit 3\ninstalled=false\n")
        self.nd("plugins", "install", "one", code=3)
        self.assertEqual(self.ran(), ["one"])
        self.assertEqual(self.listed(), {})


if __name__ == "__main__":
    unittest.main()
