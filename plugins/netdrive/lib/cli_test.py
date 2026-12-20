#!/usr/bin/env python3
"""Network Drives' command, with systemctl and the server stood in for (no drive, unit or network is touched): remove
keeps what isn't uploaded yet, key all takes only the ssh drives and starts none that is off, add leaves nothing behind
when it is cut short, the folder is refused as it was found, and only this home's drive is ever unmounted (#5054).
PATH holds only stand-ins here and the mounts are a made-up table: this test's remove used to unmount the user's own
drive of the same name. Run it through check.py --test, as every test."""
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cli  # noqa: E402
import drives  # noqa: E402
import mountcmd  # noqa: E402
import state  # noqa: E402

systemctl = cli.systemctl      # the real one: the tests below replace it


class Cli(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        env = {k: v for k, v in os.environ.items() if k not in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME")}
        env.update(HOME=str(self.home), XDG_RUNTIME_DIR=str(self.home / "run"), PATH=str(self.home / "bin"))
        (self.home / "bin").mkdir()
        self.ran = self.home / "ran"           # what the stand-ins were called with
        for c in ("fusermount3", "systemctl", "rclone"):
            (self.home / "bin" / c).write_text(f'#!/bin/sh\necho "{c} $*" >> "{self.ran}"\n')
            (self.home / "bin" / c).chmod(0o755)
        # The user's own drive of the same name, mounted
        self.table = [self.mount("/home/someone/Storage/Files")]
        self.calls, self.on_stop = [], lambda: None
        for p in (mock.patch.dict(os.environ, env, clear=True), mock.patch.object(cli, "systemctl", self.systemctl),
                  mock.patch.object(cli, "check", lambda d: None),
                  mock.patch.object(state, "mounts", lambda text=None: self.table)):
            p.start()
            self.addCleanup(p.stop)

    def mount(self, path, name="Files"):
        return f"netdrive:{name}", str(path), ["rw", f"user_id={os.getuid()}"]

    def programs(self):
        return self.ran.read_text().splitlines() if self.ran.exists() else []

    def systemctl(self, *a):
        self.calls.append(a)
        if a[0] == "disable":
            self.on_stop()
        return mock.Mock(returncode=0, stdout="", stderr="")

    def run_cli(self, *argv):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = cli.main(list(argv))
        return status, out.getvalue() + err.getvalue()

    def cached(self, name, dirty, drive="Files", remote=mountcmd.REMOTE):
        base = self.home / ".cache/netdrive" / drive
        for tree, text in (("vfs", "x"), ("vfsMeta", json.dumps({"Size": 1, "Dirty": dirty}))):
            f = base / tree / remote / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        return base

    def verbs(self):
        return [c[0] for c in self.calls]

    def test_remove_keeps_what_is_not_uploaded(self):
        drives.add("Files", ssh="h")
        base = self.cached("docs/offline.txt", True)
        self.cached("done.txt", False)
        status, said = self.run_cli("remove", "Files")
        self.assertEqual(status, 1)
        self.assertIn("1 file (docs/offline.txt) not uploaded", said)
        self.assertNotIn("disable", self.verbs(), "not even stopped")
        self.assertEqual(drives.get("Files")["name"], "Files")
        self.assertTrue((base / "vfs/netdrive/docs/offline.txt").exists())
        self.assertEqual(self.run_cli("remove", "Files", "--force")[0], 0)
        self.assertEqual(drives.load(), [])
        self.assertFalse(base.exists())

    def test_remove_looks_in_older_caches(self):
        drives.add("Files", ssh="h")
        self.cached("offline.txt", True, remote=":sftp{AAAAA}")
        self.assertEqual(self.run_cli("remove", "Files")[0], 1)

    def test_remove_looks_again_once_stopped(self):
        drives.add("Files", ssh="h")
        self.on_stop = lambda: self.cached("late.txt", True)
        self.assertEqual(self.run_cli("remove", "Files")[0], 1)
        self.assertIn("enable", self.verbs(), "started again")
        self.assertEqual(len(drives.load()), 1)

    def test_remove_takes_the_cache_and_the_folder(self):
        drives.add("Files", ssh="h")
        base = self.cached("done.txt", False)
        (self.home / "Storage/Files").mkdir(parents=True)
        self.assertEqual(self.run_cli("remove", "Files")[0], 0)
        self.assertFalse(base.exists())
        self.assertFalse((self.home / "Storage/Files").exists())

    def test_add_after_a_drive_that_left_files(self):
        """Another server may be behind the same name: the earlier drive's files mustn't go there"""
        self.cached("offline.txt", True)
        status, said = self.run_cli("add", "Files", "--ssh", "other")
        self.assertEqual(status, 1)
        self.assertIn("offline.txt", said)
        self.assertEqual(drives.load(), [])

    def test_add_cut_short_leaves_nothing(self):
        with mock.patch.object(cli, "check", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_cli("add", "Files", "--ssh", "h")
        self.assertEqual(drives.load(), [])
        self.assertEqual(self.run_cli("add", "Files", "--ssh", "h")[0], 0)
        self.assertEqual(len(drives.load()), 1)

    def test_key_all(self):
        drives.add("Jotta", remote="jotta:")
        drives.add("Files", ssh="h")
        drives.set_key("Files", "~/.ssh/netdrive")
        status, said = self.run_cli("key", "all", "--off")
        self.assertEqual((status, json.loads(said)["drives"]), (0, ["Files"]))
        self.assertNotIn("key", drives.get("Files"))
        self.assertEqual(self.verbs(), ["try-restart"], "one that is off stays off")
        self.assertEqual(self.run_cli("key", "Jotta", "--off")[0], 1)

    def test_stop_leaves_no_failure(self):
        drives.add("Files", ssh="h")
        self.run_cli("stop", "Files")
        self.assertEqual(self.verbs(), ["disable", "reset-failed"])

    def test_show_gives_the_switch_back(self):
        """Claude's netdrive_mount reads it first: its Undo runs netdrive WAS NAME (#5549)"""
        drives.add("Files", ssh="h")
        self.table = []                        # nothing mounted: the user's own drive isn't this home's
        # By its state, not by login alone: ejected (enabled, off) is put back off, restarted by hand (mounted, not
        # enabled) back on
        for unit, mounted, was in (({"UnitFileState": "enabled", "ActiveState": "inactive"}, False, "stop"),
                                   ({"UnitFileState": "disabled", "ActiveState": "active"}, True, "start"),
                                   ({"UnitFileState": "enabled", "ActiveState": "activating"}, False, "start"),
                                   ({"UnitFileState": "enabled", "ActiveState": "failed"}, False, "stop")):
            self.table = [self.mount(drives.mountpoint(drives.get("Files")))] if mounted else []
            with mock.patch.object(state, "units", lambda names, u=unit: {"Files": u}), \
                    mock.patch.object(state, "rc", lambda d, method, params=None: {}):
                status, said = self.run_cli("show", "--", "Files")
            self.assertEqual((status, json.loads(said)["was"], json.loads(said)["name"]), (0, was, "Files"), unit)

    def test_show_takes_one_drive(self):
        """all isn't a drive: netdrive_mount, which reads show first, can't switch every drive at once"""
        drives.add("Files", ssh="h")
        self.assertEqual(self.run_cli("show", "all")[0], 1)
        self.assertEqual(self.verbs(), [])
        self.assertEqual(self.run_cli("add", "all", "--ssh", "h")[0], 1, "a drive named all would be every drive")

    def test_release_notes_an_unmount_by_another_program(self):
        """The service ended well with no job on it; a stop and a restart are jobs, and a failure is none of it"""
        d = drives.add("Files", ssh="h")
        note = Path(mountcmd.unmounted_file(d))
        for result, shown, noted in (("success", "StatusText=x\n", True), ("success", "Job=\nStatusText=x\n", True),
                                     ("success", "StatusText=x\nJob=14464\n", False),
                                     ("exit-code", "StatusText=x\n", False)):
            with self.subTest(result=result, shown=shown), mock.patch.dict(os.environ, SERVICE_RESULT=result), \
                 mock.patch.object(cli, "systemctl", lambda *a: mock.Mock(returncode=0, stdout=shown)):
                self.assertEqual(self.run_cli("release", "Files")[0], 0)
                self.assertEqual(note.exists(), noted)
                note.unlink(missing_ok=True)
        for again in (lambda: cli.prepare(d), lambda: self.run_cli("stop", "Files")):
            note.parent.mkdir(parents=True, exist_ok=True)
            note.touch()
            again()                            # started, or turned off, since
            self.assertFalse(note.exists())

    def test_another_homes_drive_stays_mounted(self):
        """Same name, same user, another home: no command takes its mount away"""
        for argv in (["stop", "Files"], ["stop", "all"], ["release", "Files"], ["remove", "Files", "--force"]):
            with self.subTest(argv):
                if not drives.load():
                    drives.add("Files", ssh="h")
                self.assertEqual(self.run_cli(*argv)[0], 0)
                self.assertEqual(self.programs(), [])
        cli.prepare(drives.add("Files", ssh="h"))                             # netdrive run, before rclone
        self.assertEqual(self.programs(), [])

    def test_own_drive_is_unmounted(self):
        mine = self.home / "Storage/Files"
        self.table.append(self.mount(mine))
        drives.add("Files", ssh="h")
        self.run_cli("stop", "Files")
        self.assertEqual(self.programs(), [f"fusermount3 -uz {mine}"])

    def test_a_folder_linked_to_another_homes_drive(self):
        """A copy of a home has its links too: where one leads out of it is not its own"""
        real = self.home.parent / f"{self.home.name}-real"
        real.mkdir()
        self.addCleanup(real.rmdir)
        (self.home / "Files").symlink_to(real)
        self.table = [self.mount(real)]
        d = drives.add("Files", ssh="h", path="~/Files")
        cli.unmount(d)
        self.assertEqual(self.programs(), [])
        with mock.patch.object(drives, "own_home", lambda: True):
            cli.unmount(d)
        self.assertEqual(self.programs(), [f"fusermount3 -uz {real}"])

    def test_another_home_has_its_own_runtime_folder(self):
        """With the user's own XDG_RUNTIME_DIR (HOME=/tmp/x netdrive …): not their drive's socket, config or note"""
        d, theirs = {"name": "Files"}, f"/run/user/{os.getuid()}"
        with mock.patch.dict(os.environ, XDG_RUNTIME_DIR=theirs):
            self.assertFalse(mountcmd.rc_socket(d).startswith(f"{theirs}/netdrive/"))
            with mock.patch.object(drives, "own_home", lambda: True):
                self.assertEqual(mountcmd.rc_socket(d), f"{theirs}/netdrive/Files.sock")

    def test_services_are_the_own_homes(self):
        """In a throwaway home the units are still the user's: not stopped, not asked about"""
        drives.add("Files", ssh="h")
        with mock.patch.object(cli, "systemctl", systemctl):
            self.run_cli("stop", "Files")
            status, said = self.run_cli("start", "Files")
            self.assertEqual(self.run_cli("list")[1], "Files off.\n")
            self.assertEqual((status, self.programs()), (1, []))
            self.assertIn("only in your own home folder", said)
            with mock.patch.object(drives, "own_home", lambda: True):
                self.run_cli("stop", "Files")
        self.assertIn("systemctl --user disable --now nightdrive-netdrive@Files.service", self.programs())

    def test_a_private_folder_stays_private(self):
        d = drives.add("Files", ssh="h", path="~/private")
        folder = self.home / "private"
        folder.mkdir(mode=0o700)
        (folder / "mine.txt").write_text("x")
        with self.assertRaises(drives.Refused):
            cli.prepare(d)
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        (folder / "mine.txt").unlink()
        folder.chmod(0o500)                    # rclone needs to write to it
        cli.prepare(d)
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)


if __name__ == "__main__":
    unittest.main()
