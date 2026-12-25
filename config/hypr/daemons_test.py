#!/usr/bin/env python3
"""`check.py --test config/hypr/daemons_test.py`: a program that stays for the session can't go into the autostart without
a supervisor (#5947). What the session starts is either a daemon("NAME", …) or one of ONCE, which end by themselves; a
plugin's hyprland.lua the same way. That each comes back is `nightdrive sandbox crash`'s to show."""
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]

# exec_cmd lines of the session's start that do one thing and end: a word of each. A program that stays doesn't go here
ONCE = ["gnome-keyring-daemon --start",      # tells the one PAM started its parts, and ends
        "nightdrive-session.target", "wallpaper restore", "hyprpolkitagent",
        "playerctld daemon",                 # asks D-Bus for playerctld, which starts it again when it is needed
        "dbus-update-activation-environment",
        "places check", "scripts/autostart\"", "reopen session offer", "remind restore", "schedule restore",
        "followup restore", "welcome login",
        "lock --boot",                       # starts the lock again itself, until the password
        "LOCK_TIMEOUT"]                      # exits if the lock never came
# Plugins whose p.start is a command that ends
PLUGINS_ONCE = {"lan-mouse"}                 # `lanmouse autostart` starts its unit


def code(path):
    """The file without its comments, enough for these: ` -- ` and a line that begins with --."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return "\n".join(re.sub(r"\s--\s\s?[A-Za-z\"“].*$", "", line) for line in lines if not line.strip().startswith("--"))


class DaemonsTest(unittest.TestCase):
    def setUp(self):
        self.lua = code(HERE / "autostart.lua")
        self.names = re.findall(r'^daemon\("([^"]+)"', self.lua, re.M)

    def test_the_session_starts_only_daemons_and_commands_that_end(self):
        lines = [line.strip() for line in self.lua.splitlines() if "exec_cmd(" in line]
        self.assertGreaterEqual(len(lines), len(ONCE))
        for line in lines:
            if line == "for _, cmd in ipairs(session.starts) do hl.exec_cmd(cmd) end":
                continue
            with self.subTest(line):
                self.assertTrue(any(w in line for w in ONCE),
                                'stays for the session? daemon("NAME", …) in autostart.lua. Ends by itself? ONCE here')
        self.assertIn("daemons.start_all()", self.lua.split("function NightdriveLocked()", 1)[1].split("\nend", 1)[0])

    def test_every_daemon_has_a_name_the_script_takes(self):
        self.assertGreater(len(self.names), 15)
        self.assertEqual(len(self.names), len(set(self.names)))
        for name in self.names:
            self.assertRegex(name, r"^[a-z0-9-]+$")

    def test_the_ones_asked_for_by_name_exist(self):
        """Scripts start theirs again with `hyprctl eval 'NightdriveDaemon("NAME")'`, whose error nobody sees."""
        asked = set()
        for path in [*HERE.glob("scripts/*"), *REPO.glob("bin/nightdrive.d/*.sh")]:
            if path.is_file() and not path.name.endswith("_test.py"):
                asked |= set(re.findall(r'NightdriveDaemon\("([a-z0-9-]+)"', path.read_text(encoding="utf-8", errors="replace")))
        self.assertLessEqual({"desktop-shell", "idle", "dictate", "clipboard-keep"}, asked)
        self.assertEqual(asked - set(self.names), set())

    def test_a_plugins_daemon_too(self):
        taken = set(self.names)
        for path in sorted(REPO.glob("plugins/*/hyprland.lua")):
            lua, plugin = code(path), path.parent.name
            with self.subTest(plugin):
                if re.search(r"\bp\.start\(", lua):
                    self.assertIn(plugin, PLUGINS_ONCE, "a program that stays is p.daemon(name, cmd); one that ends goes in PLUGINS_ONCE")
                for name in re.findall(r'\bp\.daemon\("([^"]+)"', lua):
                    self.assertNotIn(name, taken, "taken: each would stop the other's")
                    taken.add(name)
                self.assertNotRegex(lua, r'p\.daemon\(.*keyd-application-mapper -d', "it has to stay in the foreground")


if __name__ == "__main__":
    unittest.main()
