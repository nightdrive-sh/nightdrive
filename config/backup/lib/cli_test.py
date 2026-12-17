#!/usr/bin/env python3
"""Tests for `nightdrive backup` (cli.py, conf.py, restic.py): settings, when a run is due or stale, the repository out
of reach, and a whole setup, backup and restore against a local repository when restic is installed."""
import contextlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testenv  # noqa: E402
# A home of its own before conf.py reads it, so a run by hand never touches the person's real backup, keyring or bus
TMP = testenv.isolate("backup-test-")
import cli  # noqa: E402
import conf  # noqa: E402
import restic  # noqa: E402

HOME = os.environ["HOME"]


def stamp(hours_ago):
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - hours_ago * 3600))


def quiet(fn, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fn(*args)
    return code, out.getvalue() + err.getvalue()


class Settings(unittest.TestCase):
    def test_paths_and_keep(self):
        cfg = conf.parse("# c\nrepository = sftp:box:/m\npath = ~\npath = /srv/data\nkeep-daily = 3\n")
        self.assertEqual(cfg["path"], ["~", "/srv/data"])
        self.assertEqual(cfg["keep-daily"], 3)

    def test_unknown_key_is_an_error(self):
        # A typo such as "paths" would otherwise leave a folder out of every backup without a word
        with self.assertRaises(ValueError):
            conf.parse("repository = x\npaths = ~/Work\n")
        with self.assertRaises(ValueError):
            conf.parse("keep-daily = many\n")

    def test_defaults(self):
        path = os.path.join(TMP, "defaults.conf")
        with open(path, "w") as f:
            f.write("repository = sftp:backup-server:/my machine\n")
        cfg = conf.load(path)
        self.assertEqual(cfg["path"], [HOME])
        self.assertEqual(cfg["keep-yearly"], conf.KEEP["keep-yearly"])
        # The repository quoted for the shell restic runs the command in
        self.assertEqual(cfg["password-cmd"],
                         "secret-tool lookup service nightdrive-backup repository 'sftp:backup-server:/my machine'")

    def test_render_parses_back(self):
        cfg = conf.parse(conf.render("/mnt/disk/repo", ["~", "/srv"], "op read op://x"))
        self.assertEqual((cfg["repository"], cfg["password-cmd"], cfg["path"]),
                         ("/mnt/disk/repo", "op read op://x", ["~", "/srv"]))


class Commands(unittest.TestCase):
    def test_every_help_prints(self):
        # A bare % in a help ("default 5%") is a format error to argparse: Python 3.14 raises it as the parser is built,
        # so every command failed, and only Whole (skipped without restic, as in CI) went through main()
        for cmd in ([], ["setup"], ["run"], ["status"], ["snapshots"], ["check"], ["restore"], ["timer"]):
            with self.subTest(cmd=cmd), self.assertRaises(SystemExit) as e:
                quiet(cli.main, cmd + ["--help"])
            self.assertEqual(e.exception.code, 0)


class Timing(unittest.TestCase):
    def test_due(self):
        self.assertTrue(cli.due({}))
        self.assertFalse(cli.due({"last_ok": stamp(2)}))
        self.assertTrue(cli.due({"last_ok": stamp(cli.DUE_HOURS + 1)}))

    def test_first_waits_after_setup(self):
        # The timer is on as setup ends: its first run waits, so the excludes can be looked over before it starts
        self.assertFalse(cli.due({"setup": stamp(0.1)}))
        self.assertTrue(cli.due({"setup": stamp(cli.FIRST_WAIT_HOURS + 0.1)}))
        self.assertFalse(cli.due({"setup": stamp(500), "last_ok": stamp(1)}))

    def test_stale_counts_from_setup(self):
        self.assertFalse(cli.stale({"setup": stamp(1)}))
        self.assertTrue(cli.stale({"setup": stamp(cli.STALE_DAYS * 24 + 1)}))
        self.assertFalse(cli.stale({"setup": stamp(500), "last_ok": stamp(1)}))


class Reachable(unittest.TestCase):
    def test_local_disk_not_mounted(self):
        with self.assertRaises(restic.Offline):
            restic.reachable({"repository": os.path.join(TMP, "no-disk", "repo")})
        restic.reachable({"repository": os.path.join(TMP, "repo-here")}, setup=True)

    def test_repository_at_a_disks_root(self):
        # /run/media/USER/Disk unplugged: its parent stays, and only the repository's own config file tells (#4725)
        disk = os.path.join(TMP, "media", "Disk")
        os.makedirs(disk)
        for repo in (disk, "local:" + disk):
            with self.assertRaises(restic.Offline):
                restic.reachable({"repository": repo})
        with open(os.path.join(disk, "config"), "w") as f:
            f.write("x")
        restic.reachable({"repository": "local:" + disk})

    def test_host_out_of_reach(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()                          # a port nothing listens on: refused at once
        with self.assertRaises(restic.Offline):
            restic.reachable({"repository": "sftp://u@127.0.0.1:%d//backup" % port}, timeout=2)

    def test_rclone_left_to_restic(self):
        restic.reachable({"repository": "rclone:jotta:backup"})


class Errors(unittest.TestCase):
    def test_json_error_gives_its_message(self):
        # restic --json writes its errors as JSON lines on stderr: the status and backup.failed had the JSON itself
        err = ('/x does not exist, skipping\n{"message_type":"exit_error","code":1,'
               '"message":"Fatal: all source directories/files do not exist"}\n')
        self.assertEqual(restic.last_error(err), "Fatal: all source directories/files do not exist")
        err = '{"message_type":"error","error":{"message":"open /x: permission denied"},"item":"/x"}\n'
        self.assertEqual(restic.last_error(err), "open /x: permission denied")
        self.assertEqual(restic.last_error("Fatal: wrong password\n"), "Fatal: wrong password")


class HandWritten(unittest.TestCase):
    def test_offline_becomes_stale_without_a_setup_stamp(self):
        # A backup.conf written by hand, or a status lost: offline had nothing to count from and stayed quiet for good
        conf.save("repository = %s\npassword-cmd = echo x\n" % os.path.join(TMP, "gone-disk", "repo"))
        try:
            if os.path.exists(conf.STATUS):
                os.remove(conf.STATUS)
            self.assertEqual(quiet(cli.main, ["run", "--quiet"]), (0, ""))
            st = conf.read_status()
            self.assertEqual(st["state"], "offline")
            self.assertTrue(st["setup"])
            st["setup"] = stamp(cli.STALE_DAYS * 24 + 1)
            conf.write_status(st)
            code, out = quiet(cli.main, ["run", "--quiet"])
            self.assertEqual(code, 1, out)
        finally:
            os.remove(conf.CONF)
            os.remove(conf.STATUS)


class Busy(unittest.TestCase):
    def test_run_json_and_check_while_another_runs(self):
        # #4732: run --json printed text when busy, and check ran beside a backup that could overwrite its last_check
        conf.save("repository = %s\npassword-cmd = echo x\n" % os.path.join(TMP, "busy-disk", "repo"))
        try:
            with cli.Lock():
                code, out = quiet(cli.main, ["run", "--json"])
                self.assertEqual(code, 0, out)
                self.assertEqual(json.loads(out)["skipped"], "busy")
                code, out = quiet(cli.main, ["check"])
                self.assertEqual(code, 1, out)
                self.assertIn("already running", out)
        finally:
            os.remove(conf.CONF)


@unittest.skipUnless(shutil.which("restic"), "restic isn't installed")
class Whole(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(HOME, ignore_errors=True)
        os.makedirs(os.path.join(HOME, "docs"))
        os.makedirs(os.path.join(HOME, ".cache", "app"))
        with open(os.path.join(HOME, "docs", "a.txt"), "w") as f:
            f.write("hello")
        with open(os.path.join(HOME, ".cache", "app", "junk"), "w") as f:
            f.write("junk")
        self.repo = tempfile.mkdtemp(dir=TMP) + "/repo"

    def setup(self, *extra):
        return quiet(cli.main, ["setup", self.repo, "--password-cmd", "echo test-password"] + list(extra))

    def test_backup_and_restore(self):
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        code, out = quiet(cli.main, ["run"])
        self.assertEqual(code, 0, out)
        st = conf.read_status()
        self.assertEqual(st["state"], "ok")
        self.assertTrue(st["last_prune"] and st["last_check"])
        # The timer's run the same hour does nothing
        self.assertEqual(cli.run_backup(only_if_due=True).get("skipped"), "not due")
        target = os.path.join(TMP, "restored-%d" % os.getpid())
        code, out = quiet(cli.main, ["restore", "latest", target])
        self.assertEqual(code, 0, out)
        root = target + HOME
        with open(os.path.join(root, "docs", "a.txt")) as f:
            self.assertEqual(f.read(), "hello")
        self.assertFalse(os.path.exists(os.path.join(root, ".cache")), "the default excludes leave caches out")
        # Restoring over files is refused: into an empty folder only
        self.assertEqual(quiet(cli.main, ["restore", "latest", target])[0], 1)

    def test_setup_again_uses_the_repository(self):
        self.assertEqual(self.setup()[0], 0)
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertIn("Using the repository", out)

    def test_wrong_password_for_an_existing_one(self):
        self.assertEqual(self.setup()[0], 0)
        code, out = quiet(cli.main, ["setup", self.repo, "--password-cmd", "echo wrong", "--existing"])
        self.assertEqual(code, 1, out)
        self.assertIn("That isn't the password", out)

    def test_no_repository_for_an_existing_one(self):
        code, out = quiet(cli.main, ["setup", self.repo, "--password-cmd", "echo pw", "--existing"])
        self.assertEqual(code, 1, out)
        self.assertIn("There is no repository at %s." % self.repo, out)

    def test_server_turning_us_away_is_not_a_wrong_password(self):
        # A new computer whose key the server doesn't have (#1614): what ssh said, and no word of the password
        said = ("subprocess ssh: box@box: Permission denied (publickey).\n"
                "Fatal: unable to open repository at sftp:me@box:/x: unable to start the sftp session\n")
        why = self.why_not(said)
        self.assertTrue(why.startswith("Can't open the repository: box@box: Permission denied (publickey)."), why)
        self.assertIn("(sftp me@box)", why)
        self.assertNotIn("password", why)

    def test_ssh_warning_does_not_hide_restics_error(self):
        # ssh warns on every connection to an older server: the repository's own trouble is restic's line
        why = self.why_not("subprocess ssh: ** The server may need to be upgraded.\n"
                           "Fatal: config cannot be loaded: permission denied\n")
        self.assertEqual(why, "Can't open the repository: Fatal: config cannot be loaded: permission denied")

    def test_wrong_keys_tried_for_minutes_stop_the_setup(self):
        slow = subprocess.TimeoutExpired([], 60, stderr=b"Load(<config/0>) failed: InvalidAccessKeyId\n")
        with mock.patch.object(restic.subprocess, "run", side_effect=slow):
            kind, why = restic.why_not({"repository": "s3:https://x/y", "password-cmd": "echo pw"})
        self.assertEqual(kind, "timeout")
        self.assertIn("InvalidAccessKeyId", why)

    def why_not(self, stderr):
        failed = subprocess.CompletedProcess([], 1, "", stderr)
        with mock.patch.object(restic.subprocess, "run", return_value=failed):
            return restic.why_not({"repository": "sftp:me@box:/x", "password-cmd": "echo pw"})[1]

    @unittest.skipIf(os.geteuid() == 0, "root writes into a read-only folder")
    def test_folder_not_made_is_not_an_existing_repository(self):
        # A Storage Box sub-account can't write to / (only /home): restic's error, without the --existing hint
        parent = os.path.dirname(self.repo)
        os.chmod(parent, 0o555)
        try:
            code, out = self.setup()
        finally:
            os.chmod(parent, 0o755)
        self.assertEqual(code, 1, out)
        self.assertNotIn("--existing", out)

    def test_prune_after_a_killed_run(self):
        # A run killed half-way leaves its lock in the repository; prune needs the repository to itself and failed on
        # that lock every week after (found on a Storage Box, after systemctl stop)
        self.assertEqual(self.setup()[0], 0)
        cfg = conf.load()
        held = subprocess.Popen(["restic", "backup", "--stdin", "--stdin-filename", "held"], env=restic.env(cfg),
                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        locks = os.path.join(self.repo, "locks")
        for _ in range(100):                           # restic takes its lock as it starts
            if os.listdir(locks):
                break
            time.sleep(0.1)
        held.kill()
        held.wait()
        self.assertTrue(os.listdir(locks), "the killed run left its lock")
        restic.forget(cfg, cli.TAG)
        restic.check(cfg, "1%")

    def test_out_of_reach_is_quiet_until_stale(self):
        self.assertEqual(self.setup()[0], 0)
        shutil.rmtree(os.path.dirname(self.repo))      # the disk holding it is gone
        code, out = quiet(cli.main, ["run", "--quiet"])
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(conf.read_status()["state"], "offline")
        st = conf.read_status()
        st["setup"] = stamp(cli.STALE_DAYS * 24 + 1)
        conf.write_status(st)
        code, out = quiet(cli.main, ["run", "--quiet"])
        self.assertEqual(code, 1)
        self.assertIn("No backup in", out)


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
