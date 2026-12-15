#!/usr/bin/env python3
"""app-icons (#5170): `.github/ci/check.py --test config/hypr/scripts/app_icons_test.py`. Every Nightdrive app's icon
is a rounded tile, and `app-icons` refreshes an installed copy that differs, leaving alone an app not installed and a
link the user put there. Runs the repo's own script with a throwaway XDG_DATA_HOME."""

import glob
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SCRIPT = HERE / "app-icons"


def app_icons():
    """{Icon= name: the app's svg} for each app folder with one icon, as app-icons pairs them."""
    found = {}
    for desktop in glob.glob(str(REPO / "plugins/*/share/*.desktop")):
        svgs = glob.glob(os.path.join(os.path.dirname(desktop), "*.svg"))
        name = re.search(r"^Icon=(.+)$", Path(desktop).read_text(), re.M)
        if len(svgs) == 1 and name and "/" not in name.group(1):
            found[name.group(1)] = Path(svgs[0])
    return found


class Shape(unittest.TestCase):
    def test_every_app_icon_is_a_rounded_tile(self):
        icons = glob.glob(str(REPO / "plugins/*/share/*.svg"))
        self.assertGreater(len(icons), 10)
        for f in icons:
            s = Path(f).read_text()
            with self.subTest(icon=os.path.relpath(f, REPO)):
                # The clip's corner radius (browsers, rsvg), a fifth of the side, and everything drawn inside it
                self.assertRegex(s, r'<clipPath id="tile"><rect width="512" height="512" rx="102"/></clipPath>')
                self.assertIn('<g clip-path="url(#tile)">', s)
                # Qt's SVG renderer (the launcher, our apps) ignores clip-path: the background rounds itself too
                self.assertRegex(s, r'<rect width="512" height="512" rx="102" fill="#[0-9a-f]{6}"/>')
                self.assertNotRegex(s.split('<g clip-path="url(#tile)">')[0], r"<(path|circle|g|rect width=\"512\" height=\"512\" fill)")


class Refresh(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.icons = Path(self.tmp.name, "icons/hicolor/scalable/apps")
        self.icons.mkdir(parents=True)
        self.apps = app_icons()
        self.assertIn("nightdrive-tasks", self.apps)

    def tearDown(self):
        self.tmp.cleanup()

    def run_it(self, status=0):
        env = dict(os.environ, XDG_DATA_HOME=self.tmp.name)
        r = subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, status, r.stderr)
        return r.stdout.split()

    def test_a_copy_that_fails_fails_the_step(self):
        old = self.icons / "nightdrive-tasks.svg"
        old.write_text("<svg/>")
        self.icons.chmod(0o555)               # read-only folder: cp can't replace a file in it
        old.chmod(0o444)
        try:
            if os.access(old, os.W_OK):
                self.skipTest("running as root: nothing is read-only")
            self.assertEqual(self.run_it(status=1), [])
        finally:
            self.icons.chmod(0o755)

    def test_an_old_copy_is_replaced_and_others_left(self):
        (self.icons / "nightdrive-tasks.svg").write_text("<svg/>")
        same = self.icons / "nightdrive-notes.svg"
        same.write_bytes(self.apps["nightdrive-notes"].read_bytes())
        target = Path(self.tmp.name, "mine.svg")
        target.write_text("<svg>mine</svg>")
        (self.icons / "nightdrive-files.svg").symlink_to(target)

        self.assertEqual(self.run_it(), ["nightdrive-tasks"])
        self.assertEqual((self.icons / "nightdrive-tasks.svg").read_bytes(), self.apps["nightdrive-tasks"].read_bytes())
        self.assertEqual(target.read_text(), "<svg>mine</svg>")          # the user's link: theirs
        self.assertFalse((self.icons / "nightdrive-mail.svg").exists())  # not installed: nothing
        self.assertFalse((self.icons / "nightmail.svg").exists())
        self.assertEqual(self.run_it(), [])                              # once up to date, nothing to say


if __name__ == "__main__":
    unittest.main()
