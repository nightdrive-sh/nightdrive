#!/usr/bin/env python3
"""An app's place kept over a restart, an update and a crash (AppPlace.qml, #5904): `.github/ci/check.py --test
config/quickshell/kit/appplace_test.py`. Which apps have it, and what the kit's part does with the file: the example app,
offscreen. That each app comes back to its own place is its place_test.py's (placeapp.py)."""

# verify-scans: plugins/*/app/**/*.qml config/quickshell/kit-example/*.qml config/settings/**/*.qml
import importlib.util
import re
import subprocess
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
_spec = importlib.util.spec_from_file_location("example_place", HERE.parent / "kit-example/place_test.py")
example = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(example)
until = example.placeapp.until

# The apps that keep their place: name → its folder. Each has a place_test.py there
APPS = {
    "example": "config/quickshell/kit-example",
    "maps": "plugins/maps/app",
    "reader": "plugins/reader/app",
    "mail": "plugins/mail/app",
    "notes": "plugins/notes/app",
    "files": "plugins/files/app",
    "deck": "plugins/deck/app",
    "settings": "config/settings",
    "calendar": "plugins/calendar/app",
    "chat": "plugins/chat/app",
    "contacts": "plugins/contacts/app",
    "controllers": "plugins/controllers/app",
    "disk-usage": "plugins/disk-usage/app",
    "forge": "plugins/forge/app",
    "games": "plugins/games/app",
    "garage": "plugins/garage/app",
    "home": "plugins/home/app",
    "inbox": "plugins/inbox/app",
    "logs": "plugins/logs/app",
    "photos": "plugins/photos/app",
    "podcasts": "plugins/podcasts/app",
    "recorder": "plugins/recorder/app",
    "story": "plugins/story/app",
    "studio": "plugins/studio/app",
    "text": "plugins/text/app",
    "today": "plugins/today/app",
    "viewer": "plugins/viewer/app",
}
# Those that have none, and why
WITHOUT = {
    "tasks": "its window is hidden, not closed, and keeps its own place (ViewKeep, #4011)",
    "welcome": "a first start's steps, gone through once",
}


class Apps(unittest.TestCase):
    def test_every_app_is_listed(self):
        found = {p.parent.parent.name for p in ROOT.glob("plugins/*/app/shell.qml")} | {"settings", "welcome", "example"}
        self.assertEqual(found, set(APPS) | set(WITHOUT))
        self.assertEqual(len(found), len(APPS) + len(WITHOUT), "an app is in two lists")

    def folder(self, name):
        return ROOT / (APPS.get(name) or ("config/welcome" if name == "welcome" else f"plugins/{name}/app"))

    def qml(self, name):
        folder = self.folder(name)
        return "\n".join(p.read_text() for p in sorted(folder.rglob("*.qml")) if "kit" not in p.relative_to(folder).parts[:-1])

    def test_an_app_with_a_place_has_all_of_it(self):
        for name in APPS:
            with self.subTest(name):
                text = self.qml(name)
                self.assertEqual(len(re.findall(r"\bAppPlace \{", text)), 1)
                self.assertRegex(text, r'AppPlace \{[^}]*?\bname: "%s"' % name, "its folder in ~/.local/state is its name")
                # Whose exit it is: the user's close, and the one kit/app.sh asks for
                self.assertIn("place.close()", text)
                self.assertIn("place.leave()", text)
                self.assertRegex(text, r'target: "leave"|AppDraft \{', "AppDraft has the handler too")
                self.assertIn("placeapp", (self.folder(name) / "place_test.py").read_text())

    def test_the_others_have_none(self):
        for name in WITHOUT:
            self.assertNotRegex(self.qml(name), r"\bAppPlace \{", f"{name} has one: move it to APPS")


class File(example.Example):
    """The file, and `restart` and `quit` through kit/app.sh as an app's command runs them"""
    test_a_crash = test_a_restart = test_the_users_close = None

    def command(self, *args):
        """An app's command, sourcing app.sh. What it starts is this test's to end"""
        run = subprocess.run(["bash", "-c", 'QS_DIR=$1 APP_TITLE=Example APP_IPC=probe; . "$2"; shift 2; app_command "$@"',
                              "example", str(self.app), str(HERE / "app.sh"), *args], env=self.env, capture_output=True, text=True, timeout=40)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def end(self):
        subprocess.run(["qs", "kill", "-p", str(self.app)], env=self.env, capture_output=True)
        super().end()

    def test_the_command_restart_comes_back_and_quit_does_not(self):
        was = self.went()
        self.command("restart")
        self.assertTrue(until(lambda: self.read() == was), self.read())
        self.command("quit")
        self.assertTrue(self.kept()["closed"])
        self.start()
        self.assertTrue(self.rest(self.still()), self.read())

    def test_a_place_that_takes_the_app_down(self):
        """Two starts in a row that didn't stand: the third opens on the sidebar's choice alone"""
        self.went()
        self.restart()
        self.assertEqual(self.kept()["tries"], 0)
        for tries in (1, 2):
            self.start()
            self.assertTrue(self.there(self.still()), self.read())
            self.kill()
            self.assertEqual(self.kept()["tries"], tries)
        self.start()
        self.assertTrue(self.rest(self.still()), self.read())
        # It stands: the count starts over
        self.assertTrue(until(lambda: self.kept()["tries"] == 0, 8), self.kept())

    def test_another_windows_place_is_written_over(self):
        """Tasks' Try opens a second window of an app over the same file: the one that goes last says where it was, though
        nothing moved in it since"""
        was = self.went()
        self.assertTrue(until(lambda: self.kept().get("place") == {"box": 2, "thing": 12} and self.kept()["tries"] == 0, 8), self.kept())
        self.file.write_text('{"closed": true, "tries": 0, "rest": {"box": 0}, "place": {"box": 0, "thing": 1}}')
        self.restart()
        self.back(was)

    def test_a_broken_file_is_a_first_start(self):
        for text in ("", "{", "[1]", "null", '{"place": 7}', '{"place": {"box": 99, "thing": "x"}}'):
            with self.subTest(text):
                self.file.parent.mkdir(parents=True, exist_ok=True)
                self.file.write_text(text)
                self.start()
                now = self.still(0.3)
                self.assertEqual(now["thing"], "Thing 3" if "99" in text else "Thing 1", self.log())
                self.kill()

    def test_a_scroll_writes_once_a_second(self):
        """Something that changes all the time is written meanwhile, not only once it rests"""
        self.start()
        writes, end = set(), time.time() + 20
        n = 0
        while len(writes) < 3 and time.time() < end:
            n += 1
            self.ipc("pick", str(n % 4))
            if self.kept():
                writes.add(self.kept().get("at"))
            time.sleep(0.02)
        self.assertEqual(len(writes), 3, self.kept())
        self.assertFalse(list(self.file.parent.glob("place.json?*")), "nothing left beside it")

    fields = example.Example.fields + """
            function pick(i: int): void { win.index = i }"""


if __name__ == "__main__":
    unittest.main()
