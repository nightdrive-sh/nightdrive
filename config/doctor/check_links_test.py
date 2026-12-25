#!/usr/bin/env python3
"""The links' check of nightdrive doctor (#5928): `.github/ci/check.py --test config/doctor/check_links_test.py`. A made-up
checkout and home: a link gone, dead or replaced is found, one of the user's own to elsewhere isn't."""
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import check_links  # noqa: E402


class Links(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home, self.repo = os.path.join(tmp.name, "home"), os.path.join(tmp.name, "repo")
        for name in ("link.sh", "bin/nightdrive", "config/kitty/kitty.conf", "config/systemd/user/nightdrive-a.service",
                     "plugins/x/plugin.conf", "plugins/x/bin/x", "plugins/x/bin/x_test.py",
                     "plugins/x/systemd/nightdrive-x.timer"):
            self.file(os.path.join(self.repo, name))
        self.bin, self.units = os.path.join(self.home, ".local/bin"), os.path.join(self.home, ".config/systemd/user")
        for name, value in {"MADE": os.path.join(self.home, "links"), "COMMANDS": self.bin, "UNITS": self.units,
                            "EXTERNAL": os.path.join(self.home, "external"),
                            "FOLDERS": [self.bin, self.units, self.units + "/*.wants"]}.items():
            p = mock.patch.object(check_links, name, value)
            p.start()
            self.addCleanup(p.stop)
        for name, fake in (("live", lambda: self.repo), ("relink", lambda: {"command": "", "fix": [self.repo + "/link.sh"]})):
            p = mock.patch.object(check_links, name, fake)
            p.start()
            self.addCleanup(p.stop)
        for source, link in check_links.expected(self.repo):
            self.link(source, link)
        self.kitty = os.path.join(self.home, ".config/kitty")
        self.link(os.path.join(self.repo, "config/kitty"), self.kitty)
        with open(check_links.MADE, "w", encoding="utf-8") as f:
            f.write(f"{self.repo}/config/kitty\t{self.kitty}\n{self.repo}/bin/nightdrive\t{self.bin}/nightdrive\n")

    def file(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8"):
            pass

    def link(self, source, link):
        os.makedirs(os.path.dirname(link), exist_ok=True)
        os.symlink(source, link)

    def found(self):
        return [(f.level, f.title, f.detail, f.fix) for f in check_links.check()[0]]

    def test_all_in_place(self):
        self.assertEqual(self.found(), [])
        self.assertEqual(check_links.check()[1].split()[0], "5")     # a plugin's test isn't a command
        self.link("/nowhere/of/mine", os.path.join(self.bin, "mine"))      # a dead one of the user's own
        self.assertEqual(self.found(), [])

    def test_missing(self):
        os.unlink(self.kitty)                               # link.sh's list knows it
        os.unlink(os.path.join(self.bin, "x"))              # a command no run of link.sh has linked yet
        self.assertEqual(self.found(), [("error", "2 links missing", f"{self.kitty}, {self.bin}/x", [self.repo + "/link.sh"])])

    def test_missing_without_link_shs_list(self):
        os.unlink(check_links.MADE)
        self.assertEqual(self.found(), [])
        os.unlink(os.path.join(self.units, "nightdrive-a.service"))
        self.assertEqual([f[1] for f in self.found()], ["1 link missing"])

    def test_dead(self):
        os.unlink(os.path.join(self.repo, "plugins/x/bin/x"))
        self.link("/gone/nightdrive-old.timer", os.path.join(self.units, "timers.target.wants/nightdrive-old.timer"))
        self.assertEqual(self.found(), [("error", "2 links to a file that is gone",
                                         f"{self.units}/timers.target.wants/nightdrive-old.timer, {self.bin}/x",
                                         [self.repo + "/link.sh"])])

    def test_a_moved_checkout(self):
        os.unlink(self.kitty)
        self.link("/old/place/config/kitty", self.kitty)
        self.assertEqual([f[1:3] for f in self.found()], [("1 link to a file that is gone", self.kitty)])

    def test_replaced_by_the_users_own(self):
        os.unlink(self.kitty)
        os.makedirs(self.kitty)
        self.assertEqual([f[:3] for f in self.found()], [("warning", "1 link replaced by something else", self.kitty)])
        os.rmdir(self.kitty)
        self.link(self.home, self.kitty)
        self.assertEqual([f[1] for f in self.found()], ["1 link replaced by something else"])


    def test_a_unit_turned_off_isnt_missing(self):
        unit = os.path.join(self.repo, "config/systemd/user/nightdrive-a.service")
        with open(unit, "w", encoding="utf-8") as f:
            f.write("[Install]\nWantedBy=default.target\n")
        os.unlink(os.path.join(self.units, "nightdrive-a.service"))     # as systemctl disable does
        self.assertEqual(self.found(), [])

    def test_a_dead_link_of_the_users_own_isnt_ours_to_drop(self):
        os.unlink(self.kitty)
        self.link("/mnt/unmounted/mine", self.kitty)
        f, = check_links.check()[0]
        self.assertEqual((f.title, bool(f.fix_note)), ("1 link replaced by something else", True))

    def test_a_worktree_is_never_linked_by_fix(self):
        import found
        with mock.patch.object(found, "live", lambda: self.repo):
            self.assertEqual(found.relink()["fix"], [self.repo + "/link.sh"])
            self.file(os.path.join(self.repo, ".git"))
            self.assertIsNone(found.relink()["fix"])


class LinkSh(unittest.TestCase):
    def test_link_sh_writes_its_list_whole_at_the_end(self):
        with open(os.path.join(HERE, "../../link.sh"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("links=$HOME/" + os.path.relpath(check_links.MADE, os.path.expanduser("~")) + "\n", text)
        # Written before link() can return early for a link that is right already
        body = text[text.index("\nlink() {"):]
        self.assertLess(body.index('>> "$links.$$"'), body.index("return; fi"))
        self.assertEqual(text.rstrip().splitlines()[-1], 'mv "$links.$$" "$links"')


if __name__ == "__main__":
    unittest.main()
