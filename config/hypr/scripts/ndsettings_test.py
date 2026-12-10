#!/usr/bin/env python3
"""The shared settings (#3358): ndsettings.py's file format, its writes and the move of the theme's and the top bar's
files from before, and the theme and bar-style scripts reading and writing only the new folder. In a throwaway HOME;
the scripts' reloads (hyprctl, pkill, systemctl) are fakes on PATH, so nothing reaches the desktop.
Run through .github/ci/check.py --test config/hypr/scripts/ndsettings_test.py."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ndsettings   # noqa: E402

TOOL = os.path.join(HERE, "ndsettings.py")


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        old = os.environ.get("HOME")
        os.environ["HOME"] = self.home
        self.addCleanup(os.environ.__setitem__, "HOME", old)
        self.state = os.path.join(self.home, ".local/state")
        self.folder = os.path.join(self.home, ".config/nightdrive/settings")

    def put(self, rel, text):
        p = os.path.join(self.state, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def file(self, area):
        with open(os.path.join(self.folder, f"{area}.json")) as f:
            return f.read()

    def old(self, rel):
        return os.path.exists(os.path.join(self.state, rel))


class Format(Base):
    def test_sorted_two_space_newline(self):
        ndsettings.update("bar", {"order": ["b", "a"], "icons": "dark", "opacity": 80})
        self.assertEqual(self.file("bar"), '{\n  "icons": "dark",\n  "opacity": 80,\n  "order": [\n    "b",\n    "a"\n  ]\n}\n')

    def test_update_keeps_other_keys_and_none_unsets(self):
        ndsettings.update("bar", {"opacity": 80, "future": {"z": 1, "a": 2}})
        ndsettings.update("bar", {"opacity": None, "icons": "dark"})
        self.assertEqual(ndsettings.read("bar"), {"future": {"a": 2, "z": 1}, "icons": "dark"})

    def test_broken_file_reads_empty(self):
        os.makedirs(self.folder)
        with open(os.path.join(self.folder, "theme.json"), "w") as f:
            f.write("{oops")
        self.assertEqual(ndsettings.read("theme"), {})
        self.assertEqual(ndsettings.get("theme", "color", "violet"), "violet")

    def test_area_name_checked(self):
        for bad in ("../x", "Bar", "", "a/b"):
            with self.assertRaises(ndsettings.SettingsError):
                ndsettings.path(bad)


class Migrate(Base):
    def old_install(self):
        self.put("theme-color", "teal\n")
        self.put("nightdrive/theme-look.json", '{"background": "#101010"}\n')
        self.put("nightdrive/theme-name", "midnight\n")
        self.put("bar-opacity", "80\n")
        self.put("bar-icons", "dark\n")
        self.put("bar-highlight", "white\n")
        self.put("bar-icon-opacity", "70\n")
        self.put("nightdrive/bar-items.json", '{"hidden": ["logo"], "order": ["wifi", "volume"]}\n')

    def test_moves_everything_and_old_files_go(self):
        self.old_install()
        moved = ndsettings.migrate()
        self.assertEqual(len(moved), 8)
        self.assertEqual(ndsettings.read("theme"), {"color": "teal", "look": {"background": "#101010"}, "name": "midnight"})
        self.assertEqual(ndsettings.read("bar"), {"opacity": 80, "icons": "dark", "highlight": "white", "icon_opacity": 70,
                                                  "hidden": ["logo"], "order": ["wifi", "volume"]})
        for rel in ("theme-color", "bar-opacity", "nightdrive/bar-items.json", "nightdrive/theme-name"):
            self.assertFalse(self.old(rel), rel)

    def test_repeatable(self):
        self.old_install()
        ndsettings.migrate()
        before = self.file("theme"), self.file("bar")
        self.assertEqual(ndsettings.migrate(), [])
        self.assertEqual((self.file("theme"), self.file("bar")), before)

    def test_an_old_file_older_than_the_new_one_loses(self):
        ndsettings.update("theme", {"color": "teal"})
        ndsettings.update("bar", {"hidden": ["logo"], "opacity": 80})
        self.put("theme-color", "rose\n")
        self.put("nightdrive/bar-items.json", '{"hidden": [], "order": ["wifi"]}\n')
        for rel in ("theme-color", "nightdrive/bar-items.json"):
            os.utime(os.path.join(self.state, rel), (1, 1))
        self.assertEqual(len(ndsettings.migrate()), 2)
        self.assertEqual(ndsettings.read("theme"), {"color": "teal"})
        self.assertEqual(ndsettings.read("bar"), {"hidden": ["logo"], "opacity": 80, "order": ["wifi"]})
        self.assertFalse(self.old("theme-color"))

    def test_an_old_file_written_since_wins(self):
        # The stable channel's code before this one wrote it after the move (a switch there and back): the user's latest
        ndsettings.update("theme", {"color": "teal", "name": "midnight"})
        ndsettings.update("bar", {"hidden": ["logo"], "opacity": 80})
        for area in ("theme", "bar"):
            os.utime(os.path.join(self.folder, f"{area}.json"), (1, 1))
        self.put("theme-color", "rose\n")
        self.put("nightdrive/bar-items.json", '{"hidden": ["system"], "order": []}\n')
        ndsettings.migrate()
        self.assertEqual(ndsettings.read("theme"), {"color": "rose", "name": "midnight"})
        self.assertEqual(ndsettings.read("bar"), {"hidden": ["system"], "opacity": 80, "order": []})
        self.assertFalse(self.old("theme-color"))

    def test_update_with_a_function_reads_under_the_lock(self):
        ndsettings.update("theme", {"look": {"a": 1}})
        ndsettings.update("theme", lambda v: {"look": dict(v["look"], b=2)})
        self.assertEqual(ndsettings.read("theme"), {"look": {"a": 1, "b": 2}})
        # Changing the values handed over in place still counts as a change (they are a copy)
        ndsettings.update("theme", lambda v: (v["look"].pop("a"), {"look": v["look"]})[1])
        self.assertEqual(ndsettings.read("theme"), {"look": {"b": 2}})

    def test_broken_old_files_are_dropped(self):
        self.put("bar-opacity", "lots\n")
        self.put("nightdrive/bar-items.json", "{not json")
        self.put("bar-icons", "dark\n")
        ndsettings.migrate(["bar"])
        self.assertEqual(ndsettings.read("bar"), {"icons": "dark"})
        self.assertFalse(self.old("bar-opacity"))

    def test_read_moves_its_area_by_itself(self):
        self.put("bar-icons", "dark\n")
        self.put("theme-color", "teal\n")
        self.assertEqual(ndsettings.get("bar", "icons"), "dark")
        self.assertFalse(self.old("bar-icons"))
        self.assertTrue(self.old("theme-color"))          # only the area read

    def test_migrate_makes_the_folder(self):
        ndsettings.migrate()
        self.assertTrue(os.path.isdir(self.folder))       # for QML's FileView, which can't


class Commands(Base):
    def setUp(self):
        super().setUp()
        # The scripts as linked: theme and bar-style call ~/.config/hypr/scripts/bar-style
        os.makedirs(os.path.join(self.home, ".config"))
        os.symlink(os.path.dirname(HERE), os.path.join(self.home, ".config/hypr"))
        fakes = os.path.join(self.home, "fakes")
        os.makedirs(fakes)
        for name in ("hyprctl", "pkill", "systemctl"):
            with open(os.path.join(fakes, name), "w") as f:
                f.write("#!/bin/sh\nexit 0\n")
            os.chmod(os.path.join(fakes, name), 0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "HYPRLAND_", "WAYLAND_", "DBUS_"))}
        self.env = {**env, "HOME": self.home, "PATH": fakes + ":" + env.get("PATH", "/usr/bin")}

    def run_(self, *argv, ok=True):
        r = subprocess.run(argv, env=self.env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def test_cli_get_set(self):
        self.run_(TOOL, "set", "bar", "opacity=80", "icons=dark", "hidden=[\"logo\"]")
        self.assertEqual(self.run_(TOOL, "get", "bar", "icons").stdout, "dark\n")
        self.assertEqual(self.run_(TOOL, "get", "bar", "hidden").stdout, '["logo"]\n')
        self.run_(TOOL, "set", "bar", "icons=")
        self.assertEqual(self.run_(TOOL, "get", "bar", "icons", ok=False).returncode, 1)
        self.assertEqual(json.loads(self.run_(TOOL, "get", "bar").stdout), {"opacity": 80, "hidden": ["logo"]})
        self.assertNotEqual(self.run_(TOOL, "set", "bar", "nokey", ok=False).returncode, 0)

    def test_bar_style_reads_and_writes_the_folder(self):
        self.put("bar-opacity", "60\n")                  # from before: bar-style moves it on its first read
        script = os.path.join(HERE, "bar-style")
        self.assertEqual(json.loads(self.run_(script, "show").stdout),
                         {"opacity": 60, "icons": "light", "highlight": "theme", "icon_opacity": 85})
        self.run_(script, "set", "--icons", "dark", "--icon-opacity", "70", "--highlight", "black")
        self.assertEqual(ndsettings.read("bar"), {"opacity": 60, "icons": "dark", "icon_opacity": 70, "highlight": "black"})
        self.assertFalse(self.old("bar-opacity"))
        with open(os.path.join(self.home, ".cache/nightdrive/bar.json")) as f:
            self.assertEqual(json.load(f)["hlFg"], "#000000")   # applied from the new values
        self.assertNotEqual(self.run_(script, "set", "--icons", "grey", ok=False).returncode, 0)
        self.assertEqual(ndsettings.get("bar", "icons"), "dark")

    def test_theme_reads_and_writes_the_folder(self):
        self.put("theme-color", "teal\n")
        script = os.path.join(HERE, "theme")
        self.assertEqual(self.run_(script, "color").stdout, "teal\n")
        self.run_(script, "color", "rose")
        self.run_(script, "set", "shadow-size", "20")
        t = ndsettings.read("theme")
        self.assertEqual(t["color"], "rose")
        self.assertEqual(t["look"], {"shadow-size": 20})
        self.assertEqual(self.run_(script, "save", "Mine").stdout, "mine\n")
        self.assertEqual(json.loads(self.run_(script, "state").stdout)["theme"], "mine")
        self.run_(script, "delete", "mine")
        self.assertNotIn("name", ndsettings.read("theme"))
        self.run_(script, "reset")
        self.assertEqual(ndsettings.read("theme"), {"color": "violet", "look": {}, "name": "default"})
        self.assertFalse(os.path.exists(os.path.join(self.state, "theme-color")))


if __name__ == "__main__":
    unittest.main()
