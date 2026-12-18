#!/usr/bin/env python3
"""../status, the top bar's module (#4471): what it shows, and how seldom it asks a printer that doesn't print."""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
EMIT = os.path.join(HERE, "..", "..", "..", "config", "topbar", "scripts", "emit")
HIDDEN = {"icon": "", "text": "", "class": ""}


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class Status(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        for d in ("bin", "run", ".config/topbar/scripts"):
            os.makedirs(self.path(d))
        shutil.copy(os.path.join(HERE, "..", "status"), self.path("status"))
        shutil.copy(EMIT, self.path(".config/topbar/scripts/emit"))
        # A nightforge that counts how often it is asked
        with open(self.path("bin/nightforge"), "w") as f:
            f.write('#!/bin/bash\necho >> asked\ncat answer\n')
        os.chmod(self.path("bin/nightforge"), 0o755)
        # The kit's keyring check: locked while there is a file of that name
        os.makedirs(self.path("app/kit"))
        with open(self.path("app/kit/keyring.py"), "w") as f:
            f.write('import os, sys\nsys.exit(0 if "--early" in sys.argv and os.path.exists("locked") else 1)\n')
        self.env = {"HOME": self.dir, "XDG_RUNTIME_DIR": self.path("run"), "PATH": os.environ["PATH"],
                    "FORGE_OCTOPRINT_URL": "http://127.0.0.1:1"}

    def path(self, name):
        return os.path.join(self.dir, name)

    def answer(self, state, progress=None, left=None):
        with open(self.path("answer"), "w") as f:
            json.dump({"state": state, "busy": state in ("printing", "paused"), "progress": progress, "left": left}, f)

    def bar(self):
        r = subprocess.run(["./status"], cwd=self.dir, env=self.env, capture_output=True, text=True, check=True)
        self.assertEqual(r.stderr, "")
        self.assertEqual([n for n in os.listdir(self.path("run")) if n != "nightforge-bar.json"], [])
        return json.loads(r.stdout)

    def asked(self):
        try:
            with open(self.path("asked")) as f:
                return len(f.readlines())
        except FileNotFoundError:
            return 0

    def later(self, seconds):
        t = time.time() - seconds
        os.utime(self.path("run/nightforge-bar.json"), (t, t))

    def test_printing(self):
        for progress, left, text in ((43.9, 4229, "43% · 1 h 10 min"), (99.9, 20, "99% · 1 min"), (50, 7200, "50% · 2 h"),
                                     (0.0, None, "0%")):
            self.answer("printing", progress, left)
            self.assertEqual(self.bar(), {"icon": "box", "text": text, "class": "busy"})   # breathes (#5385)
        self.assertEqual(self.asked(), 4)           # each time

    def test_paused(self):
        self.answer("paused", 43.9, 4229)
        self.assertEqual(self.bar(), {"icon": "box", "text": "43% · paused", "class": "off"})

    def test_goes_by_itself(self):
        self.answer("printing", 99, 60)
        self.bar()
        self.answer("idle")
        self.assertEqual(self.bar(), HIDDEN)

    def test_a_printer_that_does_nothing_is_asked_once_a_minute(self):
        for state in ("idle", "off", "offline", "error"):
            self.answer(state)
            self.assertEqual(self.bar(), HIDDEN)
            before = self.asked()
            self.bar()
            self.assertEqual(self.asked(), before)
            self.later(61)
            self.bar()
            self.assertEqual(self.asked(), before + 1)
            self.later(61)

    def test_a_new_print_shows_at_once(self):
        self.answer("idle")
        self.bar()
        self.answer("printing", 1, 600)
        os.unlink(self.path("run/nightforge-bar.json"))     # as nightforge print does (cli.tell_bar)
        self.assertEqual(self.bar()["text"], "1% · 10 min")

    def test_a_server_gone_silent(self):
        self.answer("printing", 43, 600)
        self.bar()
        self.answer("offline")
        self.assertEqual(self.bar(), {"icon": "box", "text": "43% · 10 min", "class": "stale"})
        self.later(31)
        self.assertEqual(self.bar(), HIDDEN)

    def test_no_answer_at_all(self):
        self.answer("idle")
        with open(self.path("answer"), "w"):
            pass
        self.assertEqual(self.bar(), HIDDEN)

    def test_a_locked_keyring_is_left_alone(self):
        self.answer("printing", 50, 600)
        with open(self.path("locked"), "w"):
            pass
        self.assertEqual(self.bar(), HIDDEN)
        self.assertEqual(self.asked(), 0)
        os.unlink(self.path("locked"))              # the password at the login screen: the next round asks
        self.assertEqual(self.bar()["text"], "50% · 10 min")

    def test_no_printer_set_up(self):
        del self.env["FORGE_OCTOPRINT_URL"]
        self.assertEqual(self.bar(), HIDDEN)
        self.assertEqual(self.asked(), 0)


if __name__ == "__main__":
    unittest.main()
