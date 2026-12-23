#!/usr/bin/env python3
"""An app's test window leaves the user's files as they were (#5044), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/hypr/scripts/testwin_home_sandbox_test.py

A made-up home stands for the user's, with an unsaved draft Text kept and an unread Inbox message. Text's and Inbox's
windows are opened by testwin from it and killed: every file in it must be byte for byte as before, with the data
copied to the window (--copy) too, where the app did change its copy. --real-home does change it, so the test would see.

It opens windows, so elsewhere (CI, your own Hyprland) it skips itself.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from testwin_home_test import snapshot  # noqa: E402

REPO = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
TESTWIN = os.path.join(HERE, "testwin")
IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
UNSAVED = ".local/state/nightdrive/text/unsaved"
INBOX = ".local/share/nightdrive/inbox"
WAIT = "4"      # s: Text opens its kept files at once, Inbox marks the newest read after 1.2


@unittest.skipUnless(IN_SANDBOX and shutil.which("qs"), "opens windows: only in the sandbox (nightdrive sandbox exec)")
class StandInHome(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="user-home-")
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_") or k == "XDG_RUNTIME_DIR"}
        self.env.update(HOME=self.home, PYTHONDONTWRITEBYTECODE="1")
        self.run_([sys.executable, os.path.join(REPO, "plugins/text/lib/kept.py"), "keep"],
                  input=json.dumps([{"untitled": "Untitled", "dir": self.home, "text": "the only copy", "cursor": 3}]))
        self.run_([sys.executable, os.path.join(REPO, "config/inbox/cli.py"), "post", "Unread", "--body", "Not yet seen"])
        self.assertEqual(len(self.drafts(self.home)), 1)
        self.assertTrue(self.unread(self.home))
        self.before = snapshot(self.home)       # last: a first read of the inbox writes there too

    def run_(self, cmd, **kw):
        r = subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=60, **kw)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def drafts(self, home):
        """Text's kept drafts in home, by name (beside them is their lock)."""
        folder = os.path.join(home, UNSAVED)
        out = {}
        for n in os.listdir(folder):
            if n.endswith(".json"):
                with open(os.path.join(folder, n)) as f:
                    out[n] = f.read()
        return out

    def unread(self, home):
        r = subprocess.run([sys.executable, os.path.join(REPO, "config/inbox/cli.py"), "list", "--unread", "--json"],
                           env={**self.env, "HOME": home}, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["messages"]

    def window(self, app, *options):
        """app's test window opened, left open a moment: its JSON."""
        out = self.run_([TESTWIN, "--keep", "--json", "--wait", WAIT, *options, "--", "qs", "-p",
                         os.path.join(REPO, "plugins", app, "app")])
        st = json.loads(out)
        self.addCleanup(subprocess.run, [TESTWIN, "close", st["output"]], env=self.env)
        return st

    def kill(self, st):
        os.killpg(st["pid"], 9)
        time.sleep(0.5)
        self.run_([TESTWIN, "close", st["output"]])
        if st["home"]:
            self.assertFalse(os.path.exists(st["home"]))

    def test_opened_and_killed(self):
        for app in ("text", "inbox"):
            with self.subTest(app):
                self.kill(self.window(app))
                self.assertEqual(snapshot(self.home), self.before)

    def test_on_copies_of_the_data(self):
        with self.subTest("text"):
            st = self.window("text", "--copy", UNSAVED)
            # Opened: the window is its owner now (kept.py), in the copy only
            self.assertNotEqual(self.drafts(os.path.join(st["home"], "home")), self.drafts(self.home))
            self.assertIn("target text", self.run_([TESTWIN, "ipc", st["output"], "show"]))
            self.kill(st)
            self.assertEqual(snapshot(self.home), self.before)
        with self.subTest("inbox"):
            st = self.window("inbox", "--copy", INBOX)
            self.assertEqual(self.unread(os.path.join(st["home"], "home")), [])             # marked read there
            self.kill(st)
            self.assertEqual(snapshot(self.home), self.before)

    def test_the_real_home_would_change(self):
        st = self.window("text", "--real-home")
        self.assertIsNone(st["home"])
        self.kill(st)
        self.assertNotEqual(snapshot(self.home), self.before)


if __name__ == "__main__":
    unittest.main()
