#!/usr/bin/env python3
"""NdSettings.qml with this machine's own values (#3360): its values are the shared file's with
machines/<machine>/<area>.json over them, set() writes a key that file has there and the rest to the shared file, and
when sync join gives the machine its name (and moves the folder) the values follow without a restart.

NdSettings.qml runs in Quickshell (offscreen) in a throwaway HOME, with ndsettings.py linked where it looks for it."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
import Quickshell.Io
ShellRoot {
    NdSettings { id: bar; area: "bar" }
    function say(what) { console.warn("STEP " + what + " " + JSON.stringify(bar.values)) }
    Timer {
        running: true; interval: 1500
        onTriggered: {
            say("start")
            bar.set({ opacity: 50, icons: "dark" })
            say("set")
            renamed.running = true
        }
    }
    // sync join: the machine's name, and its folder moved to it
    Process {
        id: renamed
        command: ["sh", "-c", 'mkdir -p "$1/.local/state/nightdrive/sync" && mv "$1/.config/nightdrive/settings/machines/box" '
                  + '"$1/.config/nightdrive/settings/machines/laptop" && echo laptop > "$1/.local/state/nightdrive/sync/machine"',
                  "_", Quickshell.env("HOME")]
    }
    Timer { running: true; interval: 9000; onTriggered: { say("joined"); Qt.quit() } }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Overlay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        home = Path(cls.tmp.name) / "home"
        shell = Path(cls.tmp.name) / "shell"
        scripts = home / ".config/hypr/scripts"
        for d in (scripts, shell, home / ".config/nightdrive/settings/machines/box"):
            d.mkdir(parents=True)
        for f in ("ndsettings.py", "ndsettings_legacy.py", "ndsettings_region.py", "ndsettings_apply.py"):
            (scripts / f).symlink_to(HERE.parent / "hypr/scripts" / f)
        cls.settings = home / ".config/nightdrive/settings"
        (cls.settings / "bar.json").write_text('{\n  "icons": "light",\n  "opacity": 100\n}\n')
        (cls.settings / "machines/box/bar.json").write_text('{\n  "highlight": null,\n  "opacity": 70\n}\n')
        shutil.copy(HERE / "NdSettings.qml", shell / "NdSettings.qml")
        (shell / "shell.qml").write_text(RUNNER)
        env = {k: v for k, v in os.environ.items()
               if k == "XDG_RUNTIME_DIR" or not k.startswith(("XDG_", "WAYLAND_", "HYPRLAND_", "DBUS_"))}
        env.update(HOME=str(home), QT_QPA_PLATFORM="offscreen", NIGHTDRIVE_HOST="box", NO_COLOR="1")
        run = subprocess.run(["qs", "-p", str(shell / "shell.qml")], env=env, capture_output=True, text=True, timeout=60)
        cls.steps = {}
        for line in (run.stdout + run.stderr).splitlines():
            if "STEP " in line:
                what, _, values = line.split("STEP ", 1)[1].partition(" ")
                cls.steps[what] = json.loads(values)
        if len(cls.steps) < 3:
            raise AssertionError("NdSettings didn't run:\n" + run.stdout + run.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_own_values_over_the_shared_ones(self):
        self.assertEqual(self.steps["start"], {"icons": "light", "opacity": 70})

    def test_set_writes_each_key_where_it_is(self):
        self.assertEqual(self.steps["set"], {"icons": "dark", "opacity": 50})
        self.assertEqual(json.loads((self.settings / "bar.json").read_text()), {"icons": "dark", "opacity": 100})
        self.assertEqual(json.loads((self.settings / "machines/laptop/bar.json").read_text()),
                         {"highlight": None, "opacity": 50})

    def test_a_join_moving_the_folder_is_followed(self):
        self.assertEqual(self.steps["joined"], {"icons": "dark", "opacity": 50})


if __name__ == "__main__":
    unittest.main()
