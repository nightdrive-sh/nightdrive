#!/usr/bin/env python3
"""The open launcher stays where the user is, whatever happens behind it (#6380), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/quickshell/launcher_keeps_place_sandbox_test.py

Apps is scrolled to its middle, and meanwhile a file comes and goes in the home folder, an app is installed and removed,
a window opens and closes, and the shell's own QML changes: the selected row and the view stay. The reload that change
asks for comes once the launcher closes. The launcher's rows alone, in CI too: launcher_rows_test.py. It takes the
sandbox's shell over, on a copy of its own (shell_reload_sandbox_test.py's Desk), and puts it back at the end."""

import json
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)
from shell_reload_sandbox_test import IN_SANDBOX, Desk, read, save, with_version  # noqa: E402

APPS = os.path.expanduser("~/.local/share/applications")
ENTRY = "[Desktop Entry]\nType=Application\nName={}\nExec=true\n"
ENV = dict(os.environ, LANG="C.UTF-8")
WINDOW = 'import Quickshell\nShellRoot { FloatingWindow { title: "keeps6380"; implicitWidth: 300; implicitHeight: 200 } }\n'


def out(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, env=ENV).stdout


def launcher(*args):
    return out("qs", "ipc", "call", "launcher", *args)


def until(check, limit=15):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        got = check()
        if got:
            return got
        time.sleep(0.1)
    return check()


class Now:
    """What the launcher shows: its rows' names, the selected one's, and the row at the top of the view"""

    def __init__(self):
        r = json.loads(launcher("rows"))
        self.level, self.names = r["level"], [row["name"] for row in r["rows"]]
        self.sel = self.names[r["sel"]] if r["sel"] >= 0 else None
        self.place = (self.sel, r["view"].get("top"), r["view"].get("offset"))


@unittest.skipUnless(IN_SANDBOX, "restarts the desktop's shell: only in the sandbox (nightdrive sandbox exec)")
class KeepsPlace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(APPS, exist_ok=True)
        cls.files = [os.path.join(APPS, f"keeps{i}.desktop") for i in range(10, 50)]
        for i, f in enumerate(cls.files, 10):
            save(f, ENTRY.format(f"Keeps {i}"))
        # An app the system has too: Quickshell makes it a new entry on every reading
        system = next(f for f in sorted(os.listdir("/usr/share/applications")) if f.endswith(".desktop"))
        cls.twin = os.path.join(APPS, system)
        cls.had_twin = os.path.exists(cls.twin)
        if not cls.had_twin:
            save(cls.twin, read(os.path.join("/usr/share/applications", system)))
        cls.desk = Desk(True)

    @classmethod
    def tearDownClass(cls):
        launcher("close")
        for f in cls.files + ([] if cls.had_twin else [cls.twin]):
            if os.path.exists(f):
                os.unlink(f)
        cls.desk.close()

    def middle(self):
        """Apps, its middle row selected and the list scrolled there"""
        launcher("openLevel", "apps")
        self.assertTrue(until(lambda: "Keeps 49" in Now().names))
        time.sleep(1.5)                         # what the launcher reads as it opens
        for _ in range(Now().names.index("Keeps 30")):
            launcher("stepDown")
        for _ in range(3):
            launcher("stepUp")
        now = Now()
        self.assertEqual(now.sel, "Keeps 27")
        self.assertNotEqual(now.place[1], "app:" + now.names[0])
        return now

    def tearDown(self):
        launcher("close")

    def test_apps_and_windows_come_and_go(self):
        was = self.middle()
        mark = os.path.expanduser("~/.keeps6380")
        for _ in range(3):
            os.mkdir(mark)
            os.rmdir(mark)
            time.sleep(0.5)
            self.assertEqual(Now().place, was.place)
        new = os.path.join(APPS, "keeps-new.desktop")
        save(new, ENTRY.format("Keeps 11b"))
        self.assertTrue(until(lambda: "Keeps 11b" in Now().names))
        self.assertEqual(Now().place, was.place)
        os.unlink(new)
        self.assertTrue(until(lambda: "Keeps 11b" not in Now().names))
        self.assertEqual(Now().place, was.place)

        folder = os.path.join(self.desk.root, "window")
        os.makedirs(folder)
        save(os.path.join(folder, "shell.qml"), WINDOW)
        window = subprocess.Popen(["qs", "-p", folder], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.assertTrue(until(lambda: "keeps6380" in out("hyprctl", "clients")))
            time.sleep(2)                       # the launcher reads the windows every 1.5 s
            self.assertEqual(Now().place, was.place)
        finally:
            window.terminate()
            window.wait()
        self.assertTrue(until(lambda: "keeps6380" not in out("hyprctl", "clients")))
        time.sleep(2)
        self.assertEqual(Now().place, was.place)

    def test_a_value_read_again_leaves_the_users_row(self):
        """A setting's page puts the selection on its current value once read, which is read again on every visit"""
        launcher("openLevel", "themecolor")
        self.assertTrue(until(lambda: len(Now().names) > 5))
        time.sleep(1.5)
        current = Now().sel
        launcher("openLevel", "root")
        launcher("openLevel", "themecolor")         # its rows are there at once, and the reading comes after
        for _ in range(3):
            launcher("stepDown")
        was = Now()
        self.assertNotEqual(was.sel, current)
        time.sleep(1.5)
        self.assertEqual(Now().place, was.place)
        launcher("openLevel", "root")
        launcher("openLevel", "themecolor")
        self.assertTrue(until(lambda: Now().sel == current))        # and untouched it is on the current one, as before

    def test_the_shells_own_code_changes(self):
        was = self.middle()
        save(self.desk.path("Theme.qml"), with_version(read(self.desk.path("Theme.qml")), "waits"))
        time.sleep(5)                           # a reload would have come in 1 s and taken 1-2 s
        self.assertEqual(Now().place, was.place)
        self.assertNotIn("waits", self.desk.versions())
        launcher("close")
        self.assertTrue(self.desk.wait())       # and now it comes
        self.assertIn("waits", self.desk.versions())

    def test_typing_picks_the_best_and_esc_comes_back(self):
        self.middle()
        launcher("setQuery", "keeps 3")
        now = Now()
        self.assertEqual((now.sel, now.names[0]), ("Keeps 30", "Keeps 30"))
        launcher("setQuery", "keeps 31")
        self.assertEqual(Now().sel, "Keeps 31")
        launcher("setQuery", "")
        self.assertEqual(Now().sel, Now().names[0])
        # Down a level and back, with an app coming meanwhile
        launcher("openLevel", "root")
        launcher("openLevel", "settings")
        for _ in range(7):
            launcher("stepDown")
        was = Now()
        launcher("pick", str(was.names.index(was.sel)))
        self.assertNotEqual(Now().level, "settings")
        os.mkdir(os.path.expanduser("~/.keeps6380"))
        os.rmdir(os.path.expanduser("~/.keeps6380"))
        time.sleep(0.5)
        launcher("back")
        self.assertEqual((Now().level, Now().sel), ("settings", was.sel))


if __name__ == "__main__":
    unittest.main()
