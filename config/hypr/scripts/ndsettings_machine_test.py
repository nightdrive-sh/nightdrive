#!/usr/bin/env python3
"""The shared settings' second part (#3360): this machine's own values (machines/<machine>/<area>.json) over the shared
ones, the commands that make and take back one, the files from before of the areas that moved in now (app keys, the
launcher's apps, sounds, the screensaver, Home's favorites, your themes, Claude's instructions, the plugins turned
off), and which command applies a changed file. In a throwaway HOME; nothing reaches the desktop (the applies are only
recorded, NIGHTDRIVE_SYNC_APPLY_LOG).

    .github/ci/check.py --test config/hypr/scripts/ndsettings_machine_test.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ndsettings   # noqa: E402
import ndsettings_apply   # noqa: E402

TOOL = os.path.join(HERE, "ndsettings.py")


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        saved = {k: os.environ.get(k) for k in ("HOME", "XDG_STATE_HOME", "NIGHTDRIVE_HOST")}
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
                                 for k, v in saved.items()])
        os.environ.update(HOME=self.home, NIGHTDRIVE_HOST="desk")
        os.environ.pop("XDG_STATE_HOME", None)
        self.folder = os.path.join(self.home, ".config/nightdrive/settings")

    def put(self, rel, text):
        p = os.path.join(self.home, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def json(self, rel):
        with open(os.path.join(self.folder, rel)) as f:
            return json.load(f)

    def exists(self, rel):
        return os.path.lexists(os.path.join(self.home, rel))


class Machine(Base):
    def test_its_name_is_syncs_else_the_hostname(self):
        self.assertEqual(ndsettings.machine(), "desk")
        self.put(".local/state/nightdrive/sync/machine", "studio\n")
        self.assertEqual(ndsettings.machine(), "studio")
        self.put(".local/state/nightdrive/sync/machine", "../x\n")     # not a name: the hostname
        self.assertEqual(ndsettings.machine(), "desk")

    def test_own_value_wins_key_by_key_and_null_unsets_here(self):
        ndsettings.update("bar", {"opacity": 100, "icons": "light", "highlight": "theme"})
        ndsettings.override("bar", {"opacity": 70, "icons": None})
        self.assertEqual(ndsettings.read("bar"), {"opacity": 70, "highlight": "theme"})
        self.assertEqual(self.json("bar.json")["opacity"], 100)          # the other machines' stays
        self.assertEqual(self.json("machines/desk/bar.json"), {"icons": None, "opacity": 70})

    def test_a_write_goes_where_the_key_is(self):
        ndsettings.update("bar", {"opacity": 100})
        ndsettings.override("bar", {"opacity": ndsettings.KEEP})
        self.assertEqual(self.json("machines/desk/bar.json"), {"opacity": 100})
        ndsettings.update("bar", {"opacity": 60, "icons": "dark"})
        self.assertEqual(self.json("bar.json"), {"icons": "dark", "opacity": 100})
        self.assertEqual(self.json("machines/desk/bar.json"), {"opacity": 60})
        ndsettings.update("bar", {"opacity": None})                     # unset here only
        self.assertEqual(ndsettings.read("bar"), {"icons": "dark"})
        self.assertEqual(self.json("bar.json")["opacity"], 100)

    def test_share_takes_it_back(self):
        ndsettings.update("idle", {"off": 30})
        ndsettings.override("idle", {"off": 60, "saver": 5})
        self.assertEqual(ndsettings.share("idle", ["off", "style"]), ["off"])
        self.assertEqual(ndsettings.read("idle"), {"off": 30, "saver": 5})
        self.assertEqual(ndsettings.overrides(), {"idle": {"saver": 5}})
        ndsettings.share("idle", ["saver"])
        self.assertFalse(self.exists(".config/nightdrive/settings/machines/desk/idle.json"))
        self.assertEqual(ndsettings.overrides(), {})

    def test_cli_override_share_and_apply(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "HYPRLAND_", "WAYLAND_", "DBUS_"))}
        env["NIGHTDRIVE_SYNC_APPLY_LOG"] = log = os.path.join(self.home, "applied")

        def run(*args):
            r = subprocess.run([sys.executable, "-I", TOOL, *args], env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout

        run("set", "bar", "opacity=100")
        self.assertIn("bar › opacity: 60 on desk only", run("override", "bar", "opacity=60"))
        self.assertEqual(run("get", "bar", "opacity"), "60\n")
        self.assertEqual(json.loads(run("overrides", "--json")), {"machine": "desk", "overrides": {"bar": {"opacity": 60}}})
        self.assertIn("shared again, 100", run("share", "bar", "opacity"))
        self.assertEqual(run("get", "bar", "opacity"), "100\n")
        run("override", "--no-apply", "plugins", "keyd=off")
        with open(log) as f:
            self.assertEqual(f.read().split(), ["bar.json", "bar.json"])     # the plugins' apply left to its caller
        self.assertEqual(run("path", "bar", "--here"), os.path.join(self.folder, "machines/desk/bar.json") + "\n")


class Legacy(Base):
    def test_areas_from_before(self):
        nd = ".local/state/nightdrive/"
        self.put(nd + "app-keys", "M\tmail.desktop\nq\t-\nbad line\n")
        self.put(nd + "apps.json", '{"shown": ["a.desktop"], "hidden": ["b.desktop", 3]}')
        self.put(nd + "notifications.json", '{"seconds": 7}\n')
        self.put(nd + "sounds", "regular none\nlevel 40\nsystem off\nlevel 60\n")
        self.put(nd + "idle", "saver 0\noff 45\nstyle rain\nnoise\n")
        self.put(nd + "home-favorites", "light.desk\n\nswitch.fan\n")
        ndsettings.migrate()
        self.assertEqual(ndsettings.read("app-keys"), {"M": "mail.desktop", "Q": "-"})
        self.assertEqual(ndsettings.read("apps"), {"a.desktop": "shown", "b.desktop": "hidden"})
        self.assertEqual(ndsettings.read("notifications"), {"seconds": 7, "sound_level": 60, "sound_regular": "none",
                                                            "sound_system": "off"})
        self.assertEqual(ndsettings.read("idle"), {"saver": 0, "off": 45, "style": "rain"})
        self.assertEqual(ndsettings.read("home"), {"favorites": ["light.desk", "switch.fan"]})
        for f in ("app-keys", "apps.json", "notifications.json", "sounds", "idle", "home-favorites"):
            self.assertFalse(self.exists(nd + f), f)
        self.assertEqual(ndsettings.migrate(), [])          # repeatable

    def test_files_moved_whole(self):
        self.put(".config/nightdrive/themes/mine.json", '{"name": "Mine"}\n')
        self.put(".config/nightdrive/claude-write.txt", "Be brief\n")
        self.assertEqual(ndsettings.file("themes"), os.path.join(self.folder, "themes"))
        self.assertEqual(self.json("themes/mine.json"), {"name": "Mine"})
        self.assertFalse(self.exists(".config/nightdrive/themes"))
        self.assertTrue(self.exists(".config/nightdrive/claude-write.txt"))     # only the one asked for
        ndsettings.migrate()
        with open(os.path.join(self.folder, "claude/write.txt")) as f:
            self.assertEqual(f.read(), "Be brief\n")
        # One from before older than the folder's loses, and goes
        self.put(".config/nightdrive/claude-write.txt", "Old\n")
        os.utime(os.path.join(self.home, ".config/nightdrive/claude-write.txt"), (1, 1))
        ndsettings.file("claude/write.txt")
        with open(os.path.join(self.folder, "claude/write.txt")) as f:
            self.assertEqual(f.read(), "Be brief\n")
        self.assertFalse(self.exists(".config/nightdrive/claude-write.txt"))
        with self.assertRaises(ndsettings.SettingsError):
            ndsettings.file("../x")

    def test_app_keys_under_xdg_state_home(self):
        self.put("state/nightdrive/app-keys", "M\tmail.desktop\n")
        os.environ["XDG_STATE_HOME"] = os.path.join(self.home, "state")
        self.assertEqual(ndsettings.read("app-keys"), {"M": "mail.desktop"})
        self.assertFalse(self.exists("state/nightdrive/app-keys"))

    def test_every_plugin_id_and_a_shared_file_already_there(self):
        # A sync brought another machine's plugins.json before this machine's first read: its own still go in
        self.put(".config/nightdrive/settings/plugins.json", '{"localsend": "off"}\n')
        for p in ("1password", "my_ext", "disk", ".hidden"):
            self.put(".local/state/nightdrive/plugins-off/" + p, "")
        self.assertEqual(ndsettings.read("plugins"), {"1password": "off", "disk": "off", "localsend": "off",
                                                      "my_ext": "off"})
        # Once: taken back to the shared value, a marker doesn't make it this machine's own again
        ndsettings.share("plugins", ["disk"])
        self.assertEqual(ndsettings.read("plugins"), {"1password": "off", "localsend": "off", "my_ext": "off"})

    def test_plugins_off_become_this_machines_own(self):
        for p in ("keyd", "airplay-receiver"):
            self.put(".local/state/nightdrive/plugins-off/" + p, "")
        self.assertEqual(ndsettings.read("plugins"), {"airplay-receiver": "off", "keyd": "off"})
        self.assertEqual(self.json("machines/desk/plugins.json"), {"airplay-receiver": "off", "keyd": "off"})
        self.assertTrue(self.exists(".local/state/nightdrive/plugins-off/keyd"))   # the desktop's state stays
        self.assertFalse(self.exists(".config/nightdrive/settings/plugins.json"))
        # Once there is a setting the markers are only its state: never read again
        ndsettings.update("plugins", {"keyd": None})
        self.assertEqual(ndsettings.read("plugins"), {"airplay-receiver": "off"})


class Apply(unittest.TestCase):
    def test_a_machines_own_file_applies_only_there(self):
        bar = ndsettings_apply.APPLY["bar.json"]
        self.assertEqual(ndsettings_apply.command("bar.json", "desk"), bar)
        self.assertEqual(ndsettings_apply.command("machines/desk/bar.json", "desk"), bar)
        self.assertIsNone(ndsettings_apply.command("machines/studio/bar.json", "desk"))
        self.assertIsNone(ndsettings_apply.command("themes/bar.json", "desk"))
        self.assertIsNone(ndsettings_apply.command("home.json", "desk"))
        self.assertTrue(all(os.path.exists(c[0]) for c in ndsettings_apply.APPLY.values() if c[0].startswith("/")))


if __name__ == "__main__":
    unittest.main()
