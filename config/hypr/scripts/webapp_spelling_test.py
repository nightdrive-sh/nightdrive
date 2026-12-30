#!/usr/bin/env python3
"""Spell checking off in web apps (#6366: webapp_spelling.py, webapp-browser, webapp-add).
`.github/ci/check.py --test config/hypr/scripts/webapp_spelling_test.py`. In webapp_browser_test's throwaway home, with a
stand-in for the open browser: no real one is started."""
import json
import os
import socket
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "quickshell/kit")]
from waituntil import until  # noqa: E402
import webapp_browser_test as base  # noqa: E402
import webapp_spelling  # noqa: E402

DEAD = "--disable-spell-checking"


class Spelling(base.Home):
    def setUp(self):
        super().setUp()
        self.default("brave-origin")
        self.prof = self.profiles / "slack/brave-origin"
        self.path = self.prof / "Default/Preferences"

    def installed(self, prefs, name="Slack"):
        """A web app from before: its profile in use for long, its Exec with the dead switch."""
        self.add(name)
        desktop = self.apps / f"webapp-{name.lower()}.desktop"
        desktop.write_text(desktop.read_text().replace(" --no-first-run ", f" --no-first-run {DEAD} "))
        path = self.profiles / name.lower() / "brave-origin/Default/Preferences"
        path.write_text(prefs if isinstance(prefs, str) else json.dumps(prefs))
        return path

    def browser_open(self):
        """The profile's browser: a process with its path on the command line, and the lock that names it."""
        p = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()", f"--user-data-dir={self.prof}"],
                             stdin=subprocess.PIPE)
        self.addCleanup(self.close, p)
        self.lock(p.pid)
        until(lambda: str(self.prof).encode() in Path(f"/proc/{p.pid}/cmdline").read_bytes())
        return p

    def lock(self, pid, host=None):
        link = self.prof / "SingletonLock"
        link.unlink(missing_ok=True)
        link.symlink_to(f"{host or socket.gethostname()}-{pid}")

    def close(self, p):
        if p.stdin and not p.stdin.closed:
            p.stdin.close()
        if p.stdout:
            p.stdout.close()
        p.wait()

    def value(self, path=None):
        return json.loads((path or self.path).read_text()).get("browser", {}).get("enable_spellchecking")

    def test_a_new_web_app_starts_with_it_off(self):
        for app, folder in (("brave-origin", "brave-origin"), ("chromium-browser", ""), ("google-chrome", "google-chrome"),
                            ("microsoft-edge", "microsoft-edge"), ("vivaldi-stable", "vivaldi")):
            with self.subTest(app):
                self.default(app)
                self.add()
                self.assertIs(self.value(self.profiles / "slack" / folder / "Default/Preferences"), False)
                self.assertNotIn(DEAD, self.keys()["Exec"])

    def test_an_installed_one_keeps_everything_else(self):
        prefs = {"account_info": [{"email": "ä@example"}], "browser": {"window_placement": {"left": 12}},
                 "big": 13379834567890123456, "title": "\ud83d", "spellcheck": {"dictionaries": ["en-US"]}}
        path = self.installed(prefs)
        path.chmod(0o640)
        self.run_script("webapp-browser", "move")
        after = json.loads(path.read_text())
        self.assertIs(after["browser"].pop("enable_spellchecking"), False)
        self.assertEqual(after, prefs)
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)
        self.assertEqual([f.name for f in path.parent.iterdir()], ["Preferences"])
        self.assertFalse((self.home / "units").exists())        # nothing was open: nothing to wait for

    def test_the_dead_switch_goes_and_the_rest_of_the_entry_stays(self):
        self.add()
        clean = (self.apps / "webapp-slack.desktop").read_text()
        self.installed({})
        self.assertIn(DEAD, self.keys()["Exec"])
        self.run_script("webapp-browser", "move")
        self.assertEqual((self.apps / "webapp-slack.desktop").read_text(), clean)

    def test_the_users_own_choice_stays(self):
        for own in (True, False):
            with self.subTest(own):
                text = json.dumps({"browser": {"enable_spellchecking": own}}, indent=1)
                path = self.installed(text)
                self.run_script("webapp-browser", "move")
                self.assertEqual(path.read_text(), text)

    def test_an_unreadable_file_is_left_alone(self):
        for text in ("{\"browser\": ", "[]", "{\"browser\": 1}"):
            with self.subTest(text):
                path = self.installed(text)
                self.run_script("webapp-browser", "move")
                self.assertEqual(path.read_text(), text)

    def test_an_open_one_is_left_until_it_closes(self):
        path = self.installed({"a": 1})
        p = self.browser_open()
        self.run_script("webapp-browser", "move")
        self.assertIsNone(self.value())
        self.assertIn("spelling --wait", (self.home / "units").read_text())
        waiter = subprocess.Popen([str(HERE / "webapp-browser"), "spelling", "--wait"], env=self.env)
        self.addCleanup(lambda: (waiter.kill(), waiter.wait()))
        # It holds a pidfd once it waits
        until(lambda: any("pidfd" in f for f in fds(waiter.pid)))
        self.assertIsNone(self.value())
        path.write_text('{"a": 2}')                             # what the browser writes as it quits
        self.close(p)
        self.assertEqual(waiter.wait(60), 0)
        self.assertEqual(json.loads(path.read_text()), {"a": 2, "browser": {"enable_spellchecking": False}})

    def test_one_that_quits_has_no_lock_but_still_writes(self):
        path = self.installed({})
        p = self.browser_open()
        (self.prof / "SingletonLock").unlink()                  # Chromium's order: the lock, the settings, the end
        self.run_script("webapp-browser", "spelling")
        self.assertIsNone(self.value())
        self.close(p)
        self.run_script("webapp-browser", "spelling")
        self.assertIs(self.value(path), False)

    def test_settings_written_meanwhile_are_not_written_over(self):
        path = self.installed({"a": "old"})
        looks = []

        def quits_between(prof):
            looks.append(prof)
            if len(looks) == 2:
                new = path.with_name("new")
                new.write_text('{"a": "new"}')
                new.replace(path)
            return 0
        with mock.patch.object(webapp_spelling, "running", quits_between):
            self.assertFalse(webapp_spelling.turn_off(str(self.prof)))
            self.assertEqual(json.loads(path.read_text()), {"a": "new"})
            self.assertTrue(webapp_spelling.turn_off(str(self.prof)))
        self.assertEqual(json.loads(path.read_text()), {"a": "new", "browser": {"enable_spellchecking": False}})
        self.assertEqual([f.name for f in path.parent.iterdir()], ["Preferences"])

    def test_the_command_line_as_brave_and_as_chromium_have_it(self):
        self.installed({})
        arg = f"--user-data-dir={self.prof}"
        for args, open_ in (([arg], True), ([f"--headless {arg} --x"], True), ([arg + "-beta"], False), ([arg + "/x"], False)):
            with self.subTest(args):
                p = subprocess.Popen([sys.executable, "-c", "import sys; print(flush=True); sys.stdin.read()", *args],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                self.addCleanup(self.close, p)
                p.stdout.readline()
                self.assertEqual(webapp_spelling.running(str(self.prof)), p.pid if open_ else 0)
                self.close(p)

    def test_one_open_doesnt_hold_up_the_others(self):
        other = self.installed({}, "Teams")
        self.installed({})
        self.browser_open()
        self.run_script("webapp-browser", "spelling")
        self.assertIsNone(self.value())
        self.assertIs(self.value(other), False)

    def test_a_lock_left_by_a_crash_and_another_machines(self):
        path = self.installed({})
        self.lock(os.getpid())                                  # the pid is another program's by now
        self.run_script("webapp-browser", "spelling")
        self.assertIs(self.value(), False)
        path.write_text("{}")
        self.lock(1, "another-machine")
        self.run_script("webapp-browser", "spelling", "--wait") # ends, though it can't be known when that one closes
        self.assertIsNone(self.value())

    def test_login_does_it_before_a_web_app_starts(self):
        text = (HERE / "autostart").read_text()
        self.assertLess(text.index("webapp-browser\" spelling"), text.index("hl.dsp.exec_cmd"))


def fds(pid):
    """What the process has open. One closed between the listing and the look is none."""
    found = []
    for f in Path(f"/proc/{pid}/fd").iterdir():
        try:
            found.append(os.readlink(f))
        except FileNotFoundError:
            pass
    return found


if __name__ == "__main__":
    unittest.main()
