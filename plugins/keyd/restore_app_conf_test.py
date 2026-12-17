#!/usr/bin/env python3
"""A keyd of the user's own gets its app.conf back (#4844). Before #4806 link.sh linked our app.conf over theirs
(moved aside as app.conf.bak-<time>) wherever /etc/keyd/default.conf was; restore-app-conf, run by link.sh when that
config isn't ours, puts the newest backup of theirs back in place of the link. Each test runs it with a throwaway HOME."""
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SCRIPT = os.path.join(HERE, "restore-app-conf")
OURS_APP = os.path.join(HERE, "app.conf")
THEIRS = "# my own per-app keys\n[firefox]\nalt.left = C-left\n"


class RestoreTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.home.name, ".config/keyd")
        os.makedirs(self.dir)
        self.conf = os.path.join(self.dir, "app.conf")

    def tearDown(self):
        self.home.cleanup()

    def run_it(self):
        env = {"HOME": self.home.name, "PATH": os.environ["PATH"]}
        r = subprocess.run([SCRIPT], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        return r.stdout

    def write(self, name, text):
        with open(os.path.join(self.dir, name), "w") as f:
            f.write(text)

    def read_conf(self):
        with open(self.conf) as f:
            return f.read()

    def test_newest_backup_of_theirs_comes_back(self):
        os.symlink(OURS_APP, self.conf)
        self.write("app.conf.bak-1700000000", "# older of theirs\n")
        self.write("app.conf.bak-1800000000", THEIRS)
        out = self.run_it()
        self.assertFalse(os.path.islink(self.conf))
        self.assertEqual(self.read_conf(), THEIRS)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "app.conf.bak-1800000000")))
        self.assertTrue(os.path.exists(os.path.join(self.dir, "app.conf.bak-1700000000")))
        self.assertIn("restored", out)

    def test_backup_that_is_ours_is_skipped(self):
        # link() moved aside a link to another checkout's app.conf: that one is ours, not the user's
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        copy = os.path.join(other.name, "app.conf")
        with open(OURS_APP) as src, open(copy, "w") as dst:
            dst.write(src.read())
        os.symlink(OURS_APP, self.conf)
        self.write("app.conf.bak-1700000000", THEIRS)
        os.symlink(copy, os.path.join(self.dir, "app.conf.bak-1800000000"))
        os.symlink("/nonexistent/app.conf", os.path.join(self.dir, "app.conf.bak-1900000000"))
        self.run_it()
        self.assertEqual(self.read_conf(), THEIRS)

    def test_their_link_to_a_file_of_theirs_comes_back_as_a_link(self):
        mine = os.path.join(self.home.name, "keys.conf")
        with open(mine, "w") as f:
            f.write(THEIRS)
        os.symlink(OURS_APP, self.conf)
        os.symlink(mine, os.path.join(self.dir, "app.conf.bak-1800000000"))
        self.run_it()
        self.assertEqual(os.readlink(self.conf), mine)

    def test_no_backup_removes_the_link(self):
        os.symlink(OURS_APP, self.conf)
        self.write("app.conf.bak-x", THEIRS)  # not a link() backup
        out = self.run_it()
        self.assertFalse(os.path.lexists(self.conf))
        self.assertIn("removed", out)

    def test_their_own_app_conf_is_left_alone(self):
        self.write("app.conf", THEIRS)
        self.write("app.conf.bak-1800000000", "# older\n")
        self.assertEqual(self.run_it(), "")
        self.assertEqual(self.read_conf(), THEIRS)
        mine = os.path.join(self.home.name, "keys.conf")
        with open(mine, "w") as f:
            f.write(THEIRS)
        os.remove(self.conf)
        os.symlink(mine, self.conf)
        self.assertEqual(self.run_it(), "")
        self.assertEqual(os.readlink(self.conf), mine)

    def test_nothing_there(self):
        self.assertEqual(self.run_it(), "")
        self.assertFalse(os.path.lexists(self.conf))

    def test_link_sh_runs_it_when_not_ours(self):
        with open(os.path.join(REPO, "link.sh")) as f:
            link = f.read()
        start = link.index('if "$repo/plugins/keyd/ours"; then')
        other = link.index("\nelse\n", start)
        self.assertLess(other, link.index('"$repo/plugins/keyd/restore-app-conf" || true\nfi\n', start))
        self.assertNotIn("\nfi\n", link[start:other])  # the else is ours's, not the mapper's inner if's


if __name__ == "__main__":
    unittest.main()
