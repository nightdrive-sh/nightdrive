"""For the tests of an app's place (AppPlace, #5904): each app's place_test.py runs the real app offscreen (draftapp's
copy with a probe in its IPC), goes somewhere deep in it, and ends it as a crash, a restart and the user do. The first
two must bring back all of it, the last only the sidebar's choice.

A test says: `make()` its made-up data and copy, `fields` the probe's functions (`read()`: a JSON object with `ready`
and where the window is; `go()`: there; `shut()`: the window closed, as its title bar or the compositor does), `there`
what is true once it has gone, `there_too` the same of what comes a moment later, and `rest` what a start after the
user's close has."""
import json
import time

import draftapp
from draftapp import until  # noqa: F401  (for the tests)


class Base(draftapp.Base):
    name = ""               # its folder in ~/.local/state

    @property
    def file(self):
        return self.root / "home/state" / self.name / "place.json"

    def kept(self):
        try:
            return json.loads(self.file.read_text())
        except (OSError, ValueError):
            return {}

    def there(self, now):
        """The window is where go() leads, its texts read and set"""
        raise NotImplementedError

    def rest(self, now):
        """The window as it opens after the user closed it"""
        raise NotImplementedError

    def still(self, seconds=0.7):
        """What the window says once it has said the same for a while"""
        last, since, end = self.read(), time.time(), time.time() + 20
        while time.time() < end and time.time() - since < seconds:
            time.sleep(0.1)
            now = self.read()
            if now != last:
                last, since = now, time.time()
        return last

    def went(self):
        """Started and gone there: where that is, as the window tells it"""
        self.start()
        self.ipc("go")
        self.assertTrue(until(lambda: self.there(self.read())), f"{self.read()}\n{self.log()}")
        return self.still()

    def ended(self):
        self.proc.wait(10)
        self.no_errors()

    def restart(self):
        self.ipc("quit", target="leave")
        self.ended()

    def back(self, was):
        """The next start, and it is where it was"""
        self.start()
        until(lambda: self.same(self.read()) == self.same(was))
        self.assertEqual(self.same(self.still()), self.same(was), self.log())

    def same(self, now):
        """Of what the window says, what must come back"""
        return now


class Round(Base):
    """One more place of an app whose exits a Case has: there, back after a restart, and closed by the user"""
    def test_restart_then_the_users_close(self):
        was = self.went()
        self.restart()
        self.back(was)
        self.closed_by_user()

    def closed_by_user(self):
        self.ipc("shut")
        self.ended()
        self.assertTrue(self.kept()["closed"])
        self.start()
        self.assertTrue(until(lambda: self.rest(self.read())), f"{self.read()}\n{self.log()}")
        self.assertTrue(self.rest(self.still()), f"{self.read()}\n{self.log()}")


class Case(Round):
    test_restart_then_the_users_close = None        # each on its own below

    def test_a_crash(self):
        was = self.went()
        time.sleep(1.2)                 # it is written at most a second later
        self.kill()
        self.assertFalse(self.kept()["closed"])
        self.back(was)
        # And once more, nothing touched in between
        self.kill()
        self.back(was)

    def test_a_restart(self):
        was = self.went()
        self.restart()
        self.assertFalse(self.kept()["closed"])
        self.back(was)

    def test_the_users_close(self):
        self.went()
        self.closed_by_user()
