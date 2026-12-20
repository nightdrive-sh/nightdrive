#!/usr/bin/env python3
"""Tests for Claude's backup tools (#5545): `nightdrive backup claude run|versions|fetch`, which backup_run,
backup_versions and backup_restore run. They keep Claude's folders and hidden files out, bring a file back beside the
present one and never a folder, and a run is waited for. A throwaway home and a repository in a folder; what needs
restic is skipped without it."""
import contextlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testenv  # noqa: E402
TMP = testenv.isolate("backup-claude-test-")
import cli  # noqa: E402
import conf  # noqa: E402
import restic  # noqa: E402
import running  # noqa: E402
import versions  # noqa: E402

HOME = os.environ["HOME"]
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def call(*args, folders=None):
    """(exit code, the JSON answer or None, stderr) of `backup claude ARGS…`, as Claude's tool runs it: with the
    folders it may use (None: run by hand, no limit of folders)"""
    env = {"NIGHTDRIVE_MCP": "1", "NIGHTDRIVE_MCP_OPTIONS": json.dumps({"folders": folders})} if folders else {}
    out, err = io.StringIO(), io.StringIO()
    old_env = {k: os.environ.get(k) for k in ("NIGHTDRIVE_MCP", "NIGHTDRIVE_MCP_OPTIONS")}
    old_sig = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT)}
    os.environ.update(env)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli.main(["claude"] + list(args))
            except SystemExit as e:             # files_rules.die
                code = e.code
    finally:
        for k, v in old_env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        for s, h in old_sig.items():
            signal.signal(s, h)
    text = out.getvalue().strip()
    return code, json.loads(text) if text else None, err.getvalue()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def read(path):
    with open(path) as f:
        return f.read()


class Setup(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(HOME, ignore_errors=True)
        os.makedirs(HOME + "/Docs")
        os.makedirs(HOME + "/Other")
        self.repo = os.path.join(TMP, "repo-" + self.id().rsplit(".", 1)[-1])
        conf.save(conf.render(self.repo, ["~"], "echo secret"))


class Limits(Setup):
    """Refused before the repository is asked anything: these need no restic."""

    def refused(self, *args):
        code, out, err = call(*args, folders=["~/Docs"])
        self.assertEqual((code, out), (1, None), err)
        return err

    def test_outside_claudes_folders(self):
        self.assertIn("outside the folders Claude may use", self.refused("versions", HOME + "/Other/a.txt"))
        self.assertIn("outside the folders Claude may use", self.refused("fetch", "a" * 8, "~/Other/a.txt"))

    def test_hidden_and_out_of_home(self):
        os.makedirs(HOME + "/Docs/.secret")
        self.assertIn("none hidden", self.refused("versions", "~/Docs/.secret/key"))
        err = call("versions", "/etc/passwd")[2]            # by hand, without Claude's folders: still home only
        self.assertIn("only files in your home folder", err)

    def test_a_link_out_counts_where_it_leads(self):
        os.symlink(HOME + "/Other", HOME + "/Docs/out")
        self.assertIn("outside", self.refused("versions", "~/Docs/out/a.txt"))
        write(HOME + "/Other/b.txt", "b")
        os.symlink(HOME + "/Other/b.txt", HOME + "/Docs/b-link")
        self.assertIn("outside", self.refused("versions", "~/Docs/b-link"))

    def test_nothing_comes_back_into_a_git_repository(self):
        os.makedirs(HOME + "/Docs/code/.git")
        self.assertIn("a git repository", self.refused("fetch", "a" * 8, "~/Docs/code/a.py"))

    def test_the_cards_lines(self):
        code, out, err = call("fetch", "1a2b3c4d5e", "~/Docs/a.txt", "--check", folders=["~/Docs"])
        self.assertEqual(code, 0, err)
        self.assertEqual((out["Bring back"], out["From the backup"]), ("~/Docs/a.txt", "1a2b3c4d"))
        code, out, err = call("run", "--check")
        self.assertEqual((code, out["Back up now"], out["Last backup"]), (0, self.repo, "never"), err)


class Put(Setup):
    def test_never_over_what_is_there(self):
        write(HOME + "/a", "new")
        write(HOME + "/b", "mine")
        self.assertFalse(versions.put(HOME + "/a", HOME + "/b"))
        self.assertEqual((read(HOME + "/a"), read(HOME + "/b")), ("new", "mine"))
        self.assertTrue(versions.put(HOME + "/a", HOME + "/c"))
        self.assertEqual((os.path.lexists(HOME + "/a"), read(HOME + "/c")), (False, "new"))


@unittest.skipUnless(shutil.which("restic"), "restic isn't installed")
class Whole(Setup):
    def setUp(self):
        super().setUp()
        restic.init(conf.load())
        self.file = HOME + "/Docs/report.txt"

    def backup(self):
        return restic.backup(conf.load(), conf.ensure_excludes(), cli.TAG)["snapshot_id"]

    def test_versions_and_one_back_beside_it(self):
        write(self.file, "one")
        first = self.backup()
        write(self.file, "two, longer")
        second = self.backup()
        code, out, err = call("versions", "~/Docs/report.txt", folders=["~/Docs"])
        self.assertEqual(code, 0, err)
        self.assertEqual([v["snapshot"] for v in out["versions"]], [second, first])
        self.assertEqual([v["current"] for v in out["versions"]], [True, False])
        self.assertEqual((out["path"], out["more"], out["snapshots"], out["left_out"]), (self.file, 0, 2, None))

        code, out, err = call("fetch", first[:8], "~/Docs/report.txt", folders=["~/Docs"])
        self.assertEqual(code, 0, err)
        self.assertRegex(out["what"], r"^report \(\d{4}-\d\d-\d\d \d\d\.\d\d\)\.txt$")
        self.assertEqual((out["in"], out["snapshot"], read(out["made"]), read(self.file)),
                         ("~/Docs", first[:8], "one", "two, longer"))

    def test_a_deleted_one_comes_back_by_its_name(self):
        write(self.file, "one")
        sid = self.backup()
        os.unlink(self.file)
        code, out, err = call("fetch", sid, self.file, folders=["~/Docs"])
        self.assertEqual((code, out["made"], read(self.file)), (0, self.file, "one"), err)

    def test_a_name_taken_during_the_restore_isnt_written_over(self):
        # Two calls at once for a deleted file, or an app making it again: the name free when it was looked for
        write(self.file, "one")
        sid = self.backup()
        os.unlink(self.file)
        real, calls = versions.free, []

        def taken_meanwhile(folder, name, when, is_dir):
            calls.append(name)
            if len(calls) == 1:
                write(self.file, "made meanwhile")
                return name
            return real(folder, name, when, is_dir)
        with mock.patch.object(versions, "free", taken_meanwhile):
            code, out, err = call("fetch", sid, self.file, folders=["~/Docs"])
        self.assertEqual(code, 0, err)
        self.assertNotEqual(out["made"], self.file)
        self.assertEqual((read(self.file), read(out["made"]), out["size"]), ("made meanwhile", "one", 3))

    def test_a_folder_isnt_brought_back(self):
        write(HOME + "/Docs/sub/a.txt", "a")
        sid = self.backup()
        shutil.rmtree(HOME + "/Docs/sub")
        code, out, err = call("fetch", sid, "~/Docs/sub", folders=["~/Docs"])
        self.assertEqual((code, out), (1, None))
        self.assertIn("Files › Previous versions", err)
        self.assertEqual(sorted(os.listdir(HOME + "/Docs")), [])

    def test_an_unknown_backup(self):
        write(self.file, "one")
        self.backup()
        code, out, err = call("fetch", "0" * 8, self.file, folders=["~/Docs"])
        self.assertEqual((code, out), (1, None))
        self.assertIn("No backup 00000000", err)

    def test_undo_trashes_what_came_back(self):
        # backup.json's undo, as Undo runs it: `nightdrive files trash -- {made}`
        if not shutil.which("gio"):
            self.skipTest("gio isn't installed")
        write(self.file, "one")
        sid = self.backup()
        made = call("fetch", sid, self.file, folders=["~/Docs"])[1]["made"]
        env = dict(os.environ, NIGHTDRIVE_MCP="1", NIGHTDRIVE_MCP_OPTIONS=json.dumps({"folders": ["~/Docs"]}))
        r = subprocess.run([os.path.join(REPO_ROOT, "bin", "nightdrive"), "files", "trash", "--json", "--", made],
                           env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.lexists(made))
        self.assertEqual(read(self.file), "one")

    def test_a_run_is_waited_for(self):
        write(self.file, "one")
        code, out, err = call("run", "--wait", "120")
        self.assertEqual(code, 0, err)
        self.assertTrue(out["started"] and out["done"], out)
        self.assertEqual((out["state"], out["running"]), ("ok", None))
        self.assertTrue(out["last_ok"] and out["backed_up"])

    def test_a_check_running_alone_isnt_taken_for_a_backup(self):
        write(self.file, "one")
        running.start("check")                  # as `nightdrive backup check` holds the lock
        threading.Timer(3, running.stop).start()
        code, out, err = call("run", "--wait", "120")
        self.assertEqual(code, 0, err)
        self.assertTrue(out["started"] and out["done"] and out["backed_up"], out)

    def test_not_waited_for(self):
        running.start("check")
        try:
            code, out, err = call("run", "--wait", "0")
        finally:
            running.stop()
        self.assertEqual((code, out["started"], out["done"], out["backed_up"]), (0, False, False, False), err)


if __name__ == "__main__":
    unittest.main()
