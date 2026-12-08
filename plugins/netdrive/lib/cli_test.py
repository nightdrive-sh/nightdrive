#!/usr/bin/env python3
"""Network Drives' command, with systemctl and the server stood in for (no drive, unit or network is touched): remove
keeps what isn't uploaded yet, key all takes only the ssh drives and starts none that is off, add leaves nothing behind
when it is cut short, and the folder is refused as it was found."""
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


class Cli(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        env = {k: v for k, v in os.environ.items() if k not in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME")}
        env.update(HOME=str(self.home), XDG_RUNTIME_DIR=str(self.home / "run"))
        self.calls, self.on_stop = [], lambda: None
        for p in (mock.patch.dict(os.environ, env, clear=True), mock.patch.object(cli, "systemctl", self.systemctl),
                  mock.patch.object(cli, "check", lambda d: None)):
            p.start()
            self.addCleanup(p.stop)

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
