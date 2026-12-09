#!/usr/bin/env python3
"""`nightdrive backup` against a real restic and a local repository (#4725): prune keeps each machine's and each path
set's snapshots, restore takes this machine's latest, a file not read and a path not there are counted and the latter
is an error, setup again keeps the settings, and the default excludes keep Podman's volumes."""
import contextlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testenv  # noqa: E402
# A home of its own before conf.py reads it, so a run by hand never touches the person's real backup, keyring or bus
TMP = testenv.isolate("backup-restic-test-")
import cli  # noqa: E402
import conf  # noqa: E402
import restic  # noqa: E402

HOME = os.environ["HOME"]
HOST = socket.gethostname()


def quiet(fn, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fn(*args)
    return code, out.getvalue() + err.getvalue()


def write(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


@unittest.skipUnless(shutil.which("restic"), "restic isn't installed")
class Real(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(HOME, ignore_errors=True)
        shutil.rmtree(conf.STATE_DIR, ignore_errors=True)
        write(os.path.join(HOME, "a", "file"), "a")
        write(os.path.join(HOME, "b", "file"), "b")
        self.repo = tempfile.mkdtemp(dir=TMP) + "/repo"

    def setup(self, *extra):
        return quiet(cli.main, ["setup", self.repo, "--password-cmd", "echo test-password", "--no-timer"]
                     + list(extra))

    def snap(self, path, day, tags, host=HOST):
        """A snapshot of PATH on day DAY of December, as a run on HOST with TAGS would have made it."""
        restic.run(conf.load(), ["backup", "--host", host, "--tag", ",".join(tags), "--time",
                                 "2026-12-%02d 12:00:00" % day, path])

    def test_prune_keeps_each_path_set_and_machine(self):
        # Paths a and b on the same host (the paths changed, or two installs both "fedora" backing up other folders),
        # and the same paths from another machine of this host name: keep-daily 1 kept only the newest of them all
        self.assertEqual(self.setup()[0], 0)
        a, b = os.path.join(HOME, "a"), os.path.join(HOME, "b")
        for day in (1, 2, 3):
            self.snap(a, day, restic.tags(cli.TAG))
            self.snap(b, day, restic.tags(cli.TAG))
            self.snap(a, day, [cli.TAG, "machine-other"])
        cfg = dict(conf.load(), **{"keep-daily": 1, "keep-weekly": 0, "keep-monthly": 0, "keep-yearly": 0})
        restic.forget(cfg, cli.TAG)
        left = restic.snapshots(cfg)
        kept = sorted((s["paths"][0][-1], "machine-other" in s.get("tags", []), s["time"][:10]) for s in left)
        self.assertEqual(kept, [("a", False, "2026-12-03"), ("a", True, "2026-12-03"), ("b", False, "2026-12-03")])

    def test_restore_takes_this_machines_latest(self):
        self.assertEqual(self.setup()[0], 0)
        target = os.path.join(TMP, "restored-none")
        code, out = quiet(cli.main, ["restore", target])
        self.assertEqual(code, 1, out)                 # nothing of this machine's yet
        self.assertIn("No backup of this computer", out)
        self.snap(os.path.join(HOME, "a"), 1, restic.tags(cli.TAG))
        self.snap(os.path.join(HOME, "b"), 2, [cli.TAG], host="other-machine")   # newer, but another machine's
        target = os.path.join(TMP, "restored-own")
        code, out = quiet(cli.main, ["restore", target])
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.exists(target + os.path.join(HOME, "a", "file")))
        self.assertFalse(os.path.exists(target + os.path.join(HOME, "b")), "another machine's snapshot restored")

    def test_restore_prefers_this_machines_tag(self):
        # Two machines named alike: the other's newer snapshot has another machine tag
        if not restic.machine_tag():
            self.skipTest("no /etc/machine-id")
        self.assertEqual(self.setup()[0], 0)
        self.snap(os.path.join(HOME, "a"), 1, restic.tags(cli.TAG))
        self.snap(os.path.join(HOME, "b"), 2, [cli.TAG, "machine-other"])
        target = os.path.join(TMP, "restored-tag")
        self.assertEqual(quiet(cli.main, ["restore", target])[0], 0)
        self.assertTrue(os.path.exists(target + os.path.join(HOME, "a", "file")))
        self.assertFalse(os.path.exists(target + os.path.join(HOME, "b")))

    @unittest.skipIf(os.geteuid() == 0, "root reads a file of mode 000")
    def test_unreadable_and_missing_are_counted(self):
        # restic 0.19 writes its errors to stderr: a file it couldn't read was counted 0, and a path not there (a
        # typo, a disk unplugged) was left out of every backup with state "ok"
        locked = os.path.join(HOME, "a", "locked")
        write(locked, "secret")
        os.chmod(locked, 0)
        missing = os.path.join(HOME, "Work")
        self.assertEqual(self.setup("--path", os.path.join(HOME, "a"), "--path", missing)[0], 0)
        code, out = quiet(cli.main, ["run", "--quiet"])
        os.chmod(locked, 0o600)
        self.assertEqual(code, 1, out)
        st = conf.read_status()
        self.assertEqual(st["state"], "error")
        self.assertTrue(st["last_ok"], "the rest was backed up")
        self.assertEqual(st["summary"]["unreadable"], 1)
        self.assertEqual(st["summary"]["missing"], [missing])
        self.assertIn(missing, st["error"])
        self.assertIn("1 files couldn't be read; 1 path not there", cli.line(st))

    def test_error_is_restics_message_not_json(self):
        self.assertEqual(self.setup("--path", os.path.join(HOME, "nothing-here"))[0], 0)
        self.assertEqual(quiet(cli.main, ["run", "--quiet"])[0], 1)
        err = conf.read_status()["error"]
        self.assertNotIn("{", err)
        self.assertIn("do not exist", err)

    def test_unplugged_disk_at_the_repository_itself(self):
        # The repository at a disk's root: unplugged, its mount point's parent (/run/media/USER) stays
        self.assertEqual(self.setup()[0], 0)
        shutil.rmtree(self.repo)
        code, out = quiet(cli.main, ["run", "--quiet"])
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(conf.read_status()["state"], "offline")

    def test_setup_again_keeps_the_settings(self):
        self.assertEqual(self.setup("--path", "~/a")[0], 0)
        text = conf.CONF.read_text().replace("keep-daily = 7", "keep-daily = 3")
        conf.save(text)
        code, out = quiet(cli.main, ["setup", self.repo, "--no-timer"])   # no --path, no --password-cmd
        self.assertEqual(code, 0, out)
        cfg = conf.raw()
        self.assertEqual((cfg["keep-daily"], cfg["path"], cfg["password-cmd"]), (3, ["~/a"], "echo test-password"))
        code, out = self.setup("--path", "~/b")
        self.assertEqual(code, 0, out)
        self.assertEqual((conf.raw()["keep-daily"], conf.raw()["path"]), (3, ["~/b"]))

    def test_keyring_setup_stays_off_the_desktop(self):
        # setup's keyring password goes to testenv's secret-tool: the real one, run by hand, reached the desktop's bus
        # and put a keyring prompt on the screen
        code, out = quiet(cli.main, ["setup", self.repo, "--no-timer"])
        self.assertEqual(code, 0, out)
        with open(os.path.join(TMP, "bin", "keyring.json")) as f:
            self.assertIn(self.repo, json.load(f))
        self.assertEqual(quiet(cli.main, ["run"])[0], 0, conf.read_status())

    def test_excludes_keep_podman_volumes(self):
        share = os.path.join(HOME, ".local", "share")
        write(os.path.join(share, "containers", "storage", "volumes", "db", "_data", "rows"))
        write(os.path.join(share, "containers", "storage", "overlay", "l1", "diff", "bin"))
        write(os.path.join(share, "containers", "storage", "overlay-images", "images.json"))
        write(os.path.join(HOME, ".var", "app", "com.valvesoftware.Steam", ".local", "share", "Steam", "game"))
        write(os.path.join(HOME, ".var", "app", "com.valvesoftware.Steam", "config", "keep"))
        self.assertEqual(self.setup()[0], 0)
        self.assertEqual(quiet(cli.main, ["run"])[0], 0, conf.read_status())
        out = restic.run(conf.load(), ["ls", "--json", "latest"]).stdout
        paths = {json.loads(ln).get("path") for ln in out.splitlines() if ln.strip()}
        rel = {p[len(HOME):] for p in paths if p and p.startswith(HOME)}
        self.assertIn("/.local/share/containers/storage/volumes/db/_data/rows", rel)
        self.assertIn("/.var/app/com.valvesoftware.Steam/config/keep", rel)
        for gone in ("/.local/share/containers/storage/overlay", "/.local/share/containers/storage/overlay-images",
                     "/.var/app/com.valvesoftware.Steam/.local/share/Steam"):
            self.assertNotIn(gone, rel)


class ReachTest(unittest.TestCase):
    """Which host and port reachable() tries (#4732): rest:http:// without a port is 80, and an ssh host behind a
    ProxyJump or ProxyCommand is left to restic instead of an Offline that is never true."""

    def tried(self, repo, ssh_g=""):
        seen = []
        real_connect, real_run = restic.connect, restic.subprocess.run
        restic.connect = lambda host, port, timeout: seen.append((host, port))
        restic.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 0, ssh_g, "")
        try:
            restic.reachable({"repository": repo})
        finally:
            restic.connect, restic.subprocess.run = real_connect, real_run
        return seen

    def test_rest_ports(self):
        self.assertEqual(self.tried("rest:http://nas.lan/"), [("nas.lan", 80)])
        self.assertEqual(self.tried("rest:https://nas.lan/"), [("nas.lan", 443)])
        self.assertEqual(self.tried("rest:http://nas.lan:8000/"), [("nas.lan", 8000)])

    def test_ssh_alias_and_proxy(self):
        self.assertEqual(self.tried("sftp:box:/srv/r", "hostname 10.0.0.2\nport 2222\n"), [("10.0.0.2", 2222)])
        self.assertEqual(self.tried("sftp:box:/srv/r", "hostname box\nport 22\nproxyjump gate\n"), [])
        self.assertEqual(self.tried("sftp:box:/srv/r", "hostname box\nport 22\nproxycommand nc %h %p\n"), [])


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
