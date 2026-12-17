#!/usr/bin/env python3
"""Notifications name an app as its desktop entry does, not by its window class (#5041): "Steam is still running", not
"steam". quit-app (⌘Q) and reopen (⌘⇧U) run whole, with a throwaway home and stand-ins for hyprctl, notify-send, qs
and sleep: no window, app or notification of the user's is touched."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))

STUBS = {
    # The app's window is the active one; once asked to close, no window is left (it went to the tray)
    "hyprctl": """#!/bin/bash
case "$*" in
  *activewindow*) printf '%s' "$ACTIVE" ;;
  *clients*) echo '[]' ;;
esac""",
    "notify-send": "#!/bin/bash\nprintf '%s\\n' \"$@\" >> \"$HOME/notices\"",
    "qs": "#!/bin/bash",
    "sleep": "#!/bin/bash",
}
# file: (Name, StartupWMClass)
ENTRIES = {"steam": ("Steam", "steam"), "org.gnome.Nautilus": ("Files", ""),
           "webapp-teams": ("Teams", "chrome-teams.example__-Default")}


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class AppNameInNotices(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        for d in ("bin", "run/nightdrive", "data/applications"):
            os.makedirs(os.path.join(self.home, d))
        for name, text in STUBS.items():
            with open(os.path.join(self.home, "bin", name), "w") as f:
                f.write(text + "\n")
            os.chmod(f.name, 0o755)
        for eid, (name, wmclass) in ENTRIES.items():
            with open(os.path.join(self.home, "data/applications", eid + ".desktop"), "w") as f:
                f.write(f"[Desktop Entry]\nType=Application\nName={name}\nExec=true\n")
                if wmclass:
                    f.write(f"StartupWMClass={wmclass}\n")

    def run_script(self, *cmd, **env):
        env = {"HOME": self.home, "PATH": self.home + "/bin:" + os.environ["PATH"], "LANG": "C.UTF-8",
               "XDG_DATA_HOME": self.home + "/data", "XDG_DATA_DIRS": self.home + "/none",
               "XDG_RUNTIME_DIR": self.home + "/run", **env}
        subprocess.run([os.path.join(HERE, cmd[0]), *cmd[1:]], env=env, check=True, timeout=30)
        with open(self.home + "/notices") as f:
            return f.read().splitlines()

    def quit(self, cls):
        app = subprocess.Popen(["/usr/bin/sleep", "60"])     # the app that stays running without a window
        self.addCleanup(app.wait)
        self.addCleanup(app.kill)
        said = self.run_script("quit-app", ACTIVE=json.dumps(
            {"address": "0x1", "class": cls, "pid": app.pid, "xwayland": True, "title": "A window"}))
        self.assertIsNone(app.poll())
        return said[2]          # after -a Nightdrive

    def test_quit_uses_the_entrys_name(self):
        self.assertEqual(self.quit("steam"), "Steam is still running")

    def test_quit_finds_an_entry_by_its_file_name(self):
        self.assertEqual(self.quit("org.gnome.Nautilus"), "Files is still running")

    def test_quit_finds_a_webapp_by_startupwmclass(self):
        self.assertEqual(self.quit("chrome-teams.example__-Default"), "Teams is still running")

    def test_quit_says_the_class_without_an_entry(self):
        self.assertEqual(self.quit("Cold Start '74"), "Cold Start '74 is still running")

    def reopen(self, cls, title=""):
        with open(self.home + "/run/nightdrive/closed-windows.json", "w") as f:
            json.dump([{"class": cls, "title": title, "skip": True, "closed": 0}], f)
        return self.run_script("reopen")[3]

    def test_reopen_names_a_window_without_a_title(self):
        self.assertEqual(self.reopen("steam"), "Steam")

    def test_reopen_says_the_class_without_an_entry(self):
        self.assertEqual(self.reopen("unknown"), "unknown")

    def test_reopen_says_the_title_first(self):
        self.assertEqual(self.reopen("steam", "Library"), "Library")


if __name__ == "__main__":
    unittest.main()
