#!/usr/bin/env python3
"""release-finish (#5639): the second half of a release, which waits for CI's check before main moves. What it takes
from the tag alone, so `nightdrive release --finish` can resume after a rerun: the release's CHANGELOG.md section as the
notes and the GitHub title, a named release's as the number people say. gh is a stub: nothing reaches GitHub, and
only --dry-run runs, which pushes nothing."""

import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "release-finish")

CHANGELOG = """# Changelog

What each release of Nightdrive changed, newest first.

## 0.2.0 Afterglow – 2026-12-01

**New**

- Something users see.

![A picture](docs/releases/0.2.0-x.jpg)

## 0.1.0 – 2026-11-01

- The first.
"""

# The check's state as the script asks it: the jq expression's answer, whatever it is
GH = """#!/bin/sh
case "$1" in api) echo "$GH_STATE" ;; *) exit 0 ;; esac
"""


@unittest.skipUnless(shutil.which("git"), "needs git")
class FinishTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        repo = os.path.join(self.tmp, "repo")
        scripts = os.path.join(repo, "config/hypr/scripts")
        os.makedirs(scripts)
        shutil.copy(SCRIPT, scripts)
        shutil.copy(os.path.join(HERE, "release"), scripts)
        with open(os.path.join(repo, "CHANGELOG.md"), "w") as f:
            f.write(CHANGELOG)
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir)
        with open(os.path.join(bin_dir, "gh"), "w") as f:
            f.write(GH)
        os.chmod(os.path.join(bin_dir, "gh"), 0o755)
        self.env = dict(os.environ, PATH=bin_dir + ":" + os.environ["PATH"], HOME=self.tmp,
                        GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")

        def git(*a):
            subprocess.run(["git", "-C", repo, *a], check=True, env=self.env, capture_output=True)
        git("init", "-q", "-b", "dev")
        git("-c", "user.name=T", "-c", "user.email=t@example.invalid", "add", "-A")
        git("-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "Release 0.2.0")
        git("tag", "v0.2.0")
        git("tag", "v0.1.0")
        git("remote", "add", "origin", os.path.join(self.tmp, "no-origin.git"))  # a path: a regression pushes nowhere
        self.run_script = os.path.join(scripts, "release-finish")

    def finish(self, *args, state="success"):
        env = dict(self.env, GH_STATE=state)
        return subprocess.run([self.run_script, *args], env=env, capture_output=True, text=True)

    def test_named_release_title_and_notes(self):
        r = self.finish("0.2.0", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("GitHub: Nightdrive 0.2 Afterglow", r.stdout)
        self.assertIn("CI's check: success", r.stdout)
        notes = [line[6:] for line in r.stdout.splitlines() if line.startswith("    |")]
        self.assertEqual(notes[0], "**New**")  # no heading, no blank line first
        self.assertEqual(notes[-1], "![A picture](docs/releases/0.2.0-x.jpg)")  # stops before the next section
        self.assertNotIn("The first.", r.stdout)

    def test_unnamed_release_keeps_the_whole_number(self):
        r = self.finish("0.1.0", "--dry-run", state="")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("GitHub: Nightdrive 0.1.0\n", r.stdout)
        self.assertIn("    | - The first.", r.stdout)

    def test_untagged_version_refused(self):
        r = self.finish("0.3.0", "--dry-run")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("isn't tagged", r.stderr)

    def test_dry_run_before_finish_stays_dry(self):
        # release --dry-run --finish: the flag came before --finish, and a dropped one would push main
        r = subprocess.run([os.path.join(os.path.dirname(self.run_script), "release"), "--dry-run", "--finish", "0.2.0"],
                           env=dict(self.env, GH_STATE="success"), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("GitHub: Nightdrive 0.2 Afterglow", r.stdout)

    def test_usage(self):
        self.assertEqual(self.finish("--bogus").returncode, 2)
        self.assertEqual(self.finish().returncode, 2)


if __name__ == "__main__":
    unittest.main()
