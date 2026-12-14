#!/usr/bin/env python3
"""Tests for the lists of installed programs in the backup (programs.py), with a dnf and a flatpak of the tests' own
(testenv.py) and, when restic is installed, whole backups to a repository in a folder."""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testenv  # noqa: E402
TMP = testenv.isolate("backup-programs-test-")
import cli  # noqa: E402
import conf  # noqa: E402
import programs  # noqa: E402
import restic  # noqa: E402

HOME = os.environ["HOME"]


def installed(tool, *names):
    """What the fake dnf or flatpak lists; no names at all: it fails."""
    out = os.path.join(TMP, "bin", tool + ".out")
    if names:
        with open(out, "w") as f:
            f.write("".join(n + "\n" for n in names if n))
    elif os.path.exists(out):
        os.remove(out)


def text(name):
    return (programs.folder() / name).read_text()


class Fresh(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(HOME, ignore_errors=True)
        os.makedirs(HOME)
        installed("dnf", "vim", "git")
        installed("flatpak", "org.gimp.GIMP")


class Lists(Fresh):
    def test_a_name_a_line_each_once(self):
        installed("dnf", "vim", "git", "vim")       # two versions or architectures of one package
        programs.save()
        self.assertEqual(text("dnf.txt"), "git\nvim\n")
        self.assertEqual(text("flatpak.txt"), "org.gimp.GIMP\n")

    def test_one_that_fails_keeps_its_earlier_list(self):
        programs.save()
        installed("dnf")
        installed("flatpak", "org.gimp.GIMP", "org.telegram.desktop")
        programs.save()
        self.assertEqual(text("dnf.txt"), "git\nvim\n")
        self.assertEqual(text("flatpak.txt"), "org.gimp.GIMP\norg.telegram.desktop\n")

    def test_one_that_hangs_or_is_not_there(self):
        self.assertIsNone(programs.read(["no-such-command-here"]))
        with mock.patch.object(programs, "TIMEOUT", 0.1):
            self.assertIsNone(programs.read(["sleep", "5"]))

    def test_empty(self):
        programs.save()
        installed("dnf", "")
        installed("flatpak", "")
        programs.save()
        self.assertEqual(text("dnf.txt"), "git\nvim\n", "no packages at all is a failed read")
        self.assertEqual(text("flatpak.txt"), "", "the last Flatpak app removed")

    def test_a_folder_that_cannot_be_made_is_no_error(self):
        conf.STATE_DIR.mkdir(parents=True)
        programs.folder().write_text("in the way")
        programs.save()
        cfg = {"path": [TMP + "/bin"]}
        self.assertEqual(programs.with_lists(cfg), cfg)


class Paths(Fresh):
    def test_home_has_them(self):
        for path in (HOME, os.path.dirname(HOME), str(conf.STATE_DIR)):
            self.assertEqual(programs.with_lists({"path": ["/srv", path]})["path"], ["/srv", path])

    def test_other_folders_get_theirs(self):
        # A name that only begins the same isn't the home folder
        for path in (HOME + "/docs", HOME[:-1]):
            os.makedirs(path, exist_ok=True)
            self.assertEqual(programs.with_lists({"path": [path]})["path"],
                             [path, os.path.realpath(programs.folder())])
        self.assertTrue(programs.folder().is_dir())

    def test_home_on_another_disk_than_its_parent(self):
        # path = / on Fedora's btrfs: /home is a subvolume, where --one-file-system stops
        real, stat = os.path.realpath(programs.folder()), os.stat
        other = mock.Mock(st_dev=-1)
        with mock.patch.object(programs.os, "stat", lambda p, *a, **k: other if p == "/" else stat(p, *a, **k)):
            self.assertEqual(programs.with_lists({"path": ["/"]})["path"], ["/", real])

    def test_a_link_to_home_is_only_the_link(self):
        link = os.path.join(tempfile.mkdtemp(dir=TMP), "me")
        os.symlink(HOME, link)
        self.assertEqual(programs.with_lists({"path": [link]})["path"],
                         [link, os.path.realpath(programs.folder())])

    def test_lists_alone_are_no_backup(self):
        gone = {"path": [os.path.join(TMP, "unplugged")]}
        self.assertEqual(programs.with_lists(gone), gone)

    def test_state_behind_a_link_out_of_home(self):
        away = tempfile.mkdtemp(dir=TMP)
        os.makedirs(os.path.join(HOME, ".local"))
        os.symlink(away, os.path.join(HOME, ".local", "state"))
        self.assertEqual(programs.with_lists({"path": [HOME]})["path"],
                         [HOME, os.path.join(os.path.realpath(away), "nightdrive", "backup", "programs")])


@unittest.skipUnless(shutil.which("restic"), "restic isn't installed")
class Whole(Fresh):
    def backup(self, *paths):
        """A run to the repository; the status."""
        if not conf.CONF.exists():
            args = ["setup", os.path.join(tempfile.mkdtemp(dir=TMP), "repo"), "--password-cmd", "echo test-password"]
            for p in paths:
                args += ["--path", p]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(args), 0)
        st = cli.run_backup()
        self.assertEqual(st["state"], "ok", st.get("error"))
        return st

    def newest(self, name):
        path = os.path.join(os.path.realpath(programs.folder()), name)
        return restic.run(conf.load(), ["dump", "latest", path]).stdout

    def test_the_next_backup_has_a_new_package(self):
        self.backup()
        self.assertEqual(self.newest("dnf.txt"), "git\nvim\n")
        self.assertEqual(self.newest("flatpak.txt"), "org.gimp.GIMP\n")
        installed("dnf", "vim", "git", "htop")
        self.backup()
        self.assertEqual(self.newest("dnf.txt"), "git\nhtop\nvim\n")

    def test_without_the_home_folder(self):
        data = tempfile.mkdtemp(dir=TMP)
        self.backup(data)
        self.assertEqual(self.newest("dnf.txt"), "git\nvim\n")

    def test_its_only_folder_gone(self):
        # The lists alone would have made a snapshot, and last_ok of it
        data = tempfile.mkdtemp(dir=TMP)
        before = self.backup(data)["summary"]["snapshot_id"]
        os.rmdir(data)
        st = cli.run_backup()
        self.assertEqual(st["state"], "error")
        self.assertEqual([s["id"] for s in restic.snapshots(conf.load())], [before])

    def test_unread_lists_do_not_fail_it(self):
        installed("dnf")
        installed("flatpak")
        self.backup()
        self.backup()


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
