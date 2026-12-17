#!/usr/bin/env python3
"""The games command (#4452): `.github/ci/check.py --test config/hypr/scripts/games_test.py`. In a throwaway home with
a stand-in steam, notify-send and hyprctl: `list --all` marks the games not installed, `launch` of one opens Steam's
install dialog (steam://install/<id>, installing: true) and of an installed one starts it (steam://rungameid/<id>)."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from steam_appinfo_test import build  # noqa: E402

GAMES = os.path.join(HERE, "games")
# How long a detached stand-in may take to write what it was given
WAIT = 5


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if isinstance(text, bytes) else "w") as f:
        f.write(text)
    os.chmod(path, mode)


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        self.bin = os.path.join(self.home, "bin")
        self.log = os.path.join(self.home, "log")
        # Each stand-in writes its name and arguments, one line per call
        for name in ("steam", "notify-send"):
            write(f"{self.bin}/{name}", f'#!/bin/sh\necho "{name} $*" >> "{self.log}"\n', 0o755)
        write(f"{self.bin}/hyprctl", "#!/bin/sh\necho '[]'\n", 0o755)
        root = os.path.join(self.home, ".local/share/Steam")
        write(f"{root}/steamapps/appmanifest_620.acf",
              '"AppState"\n{\n\t"appid"\t\t"620"\n\t"name"\t\t"Portal 2"\n\t"StateFlags"\t\t"4"\n}\n')
        for appid in ("620", "400"):
            write(f"{root}/appcache/librarycache/{appid}/abc/library_capsule.jpg", "x")
        write(f"{root}/appcache/appinfo.vdf", build({"620": {"common": {"name": "Portal 2", "type": "Game"}},
                                                     "400": {"common": {"name": "Portal", "type": "Game"}}}))
        self.env = {"HOME": self.home, "PATH": self.bin, "XDG_RUNTIME_DIR": self.home, "LANG": "C.UTF-8",
                    "XDG_DATA_HOME": os.path.join(self.home, ".local/share"),
                    "XDG_DATA_DIRS": os.path.join(self.home, "none"), "XDG_CACHE_HOME": os.path.join(self.home, "cache")}

    def tearDown(self):
        self.tmp.cleanup()

    def games(self, *args):
        return subprocess.run([sys.executable, "-I", GAMES, *args], env=self.env, capture_output=True, text=True,
                              timeout=30)

    def calls(self, n):
        """The stand-ins' calls, once n of them have come (they run detached)."""
        end = time.monotonic() + WAIT
        while time.monotonic() < end:
            if os.path.exists(self.log):
                with open(self.log) as f:
                    lines = f.read().splitlines()
                if len(lines) >= n:
                    return sorted(lines)
            time.sleep(0.05)
        self.fail(f"fewer than {n} calls came")

    def test_list_all(self):
        out = self.games("list", "--all").stdout
        self.assertIn("steam:400", out)
        self.assertRegex(out, r"steam:400 +Portal  \(not installed\)")
        self.assertNotIn("steam:400", self.games("list").stdout)
        games = json.loads(self.games("list", "--all", "--json").stdout)["games"]
        self.assertEqual([(g["id"], g["state"], g["running"]) for g in games],
                         [("steam:400", "library", False), ("steam:620", "installed", False)])

    def test_launch_installs_a_library_game(self):
        r = self.games("launch", "steam:400", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {"started": "steam:400", "name": "Portal", "running": False,
                                                "installing": True})
        calls = self.calls(2)
        self.assertEqual(calls[1], "steam steam://install/400")
        self.assertTrue(calls[0].startswith("notify-send ") and "Installing Portal" in calls[0], calls[0])

    def test_launch_starts_an_installed_game(self):
        r = self.games("launch", "steam:620", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("installing", json.loads(r.stdout))
        self.assertIn("steam steam://rungameid/620", self.calls(2))

    def test_install_without_steam(self):
        os.remove(f"{self.bin}/steam")
        r = self.games("launch", "steam:400")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Steam isn't installed", r.stderr)


if __name__ == "__main__":
    unittest.main()
