#!/usr/bin/env python3
"""Tests for `nightdrive backup versions` and `fetch` (#5042): which versions a file and a folder have, what a folder had
then, bringing one back beside the present one, and why a path isn't in the backups. A throwaway home and a repository
in a folder; what needs restic is skipped without it."""
import contextlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testenv  # noqa: E402
TMP = testenv.isolate("backup-versions-test-")
import cli  # noqa: E402
import conf  # noqa: E402
import leftout  # noqa: E402
import restic  # noqa: E402
import trees  # noqa: E402
import versions  # noqa: E402

HOME = os.environ["HOME"]


def lines(*args):
    """The command's exit code, its JSON lines and what it said on stderr"""
    out, err = io.StringIO(), io.StringIO()
    old = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT)}
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
    finally:
        for s, h in old.items():
            signal.signal(s, h)
    return code, [json.loads(ln) for ln in out.getvalue().splitlines()], err.getvalue()


def write(path, text, at=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    if at:
        os.utime(path, (at, at))


def read(path):
    with open(path) as f:
        return f.read()


class Names(unittest.TestCase):
    def test_a_trees_name_is_unquoted(self):
        self.assertEqual(trees.name_of('a \\"b\\" ä.txt'), 'a "b" ä.txt')
        self.assertEqual(trees.name_of("back\\\\slash\\n"), "back\\slash\n")
        self.assertEqual(os.fsencode(trees.name_of("caf\\xe9")), b"caf\xe9")

    def test_a_pattern_means_the_path_alone(self):
        self.assertEqual(trees.escape("/a/[b]*?\\c"), "/a/\\[b\\]\\*\\?\\\\c")

    def test_the_date_goes_before_the_ending(self):
        self.assertEqual(versions.dated("report.pdf", "2026-12-10 21.10", False), "report (2026-12-10 21.10).pdf")
        self.assertEqual(versions.dated("old.tar.gz", "D", False), "old (D).tar.gz")
        self.assertEqual(versions.dated("v1.2", "D", True), "v1.2 (D)")
        for name in ("ä" * 120 + ".pdf", "x" * 255, "a" * 10 + "." + "ä" * 120):
            long = versions.dated(name, "2026-12-10 21.10", False)
            self.assertLessEqual(len(os.fsencode(long)), 255)
            self.assertIn(" (2026-12-10 21.10)", long)
            long.encode()                   # no character cut in half
        self.assertTrue(versions.dated("ä" * 120 + ".pdf", "D", False).endswith("ä (D).pdf"))
        self.assertEqual(versions.dated(".bashrc", "D", False), ".bashrc (D)")


class LeftOut(unittest.TestCase):
    def excluded(self, path, *pats):
        return leftout.excluded(path, list(pats))

    def test_patterns_as_restic_reads_them(self):
        self.assertTrue(self.excluded("/h/.cache/x/y", "/h/.cache"))
        self.assertFalse(self.excluded("/h/.cachet", "/h/.cache"))
        self.assertTrue(self.excluded("/h/p/node_modules/a.js", "node_modules"))
        self.assertTrue(self.excluded("/h/storage/overlay-layers/x", "/h/storage/overlay*"))
        self.assertFalse(self.excluded("/h/a/b/c.o", "/h/*.o"))
        self.assertTrue(self.excluded("/h/a/b/c.o", "/h/**/*.o"))
        self.assertFalse(self.excluded("/h/keep.o", "*.o", "!keep.o"))

    def test_the_default_list(self):
        pats = leftout.patterns(conf.EXCLUDES_DEFAULT.read_text())
        self.assertTrue(leftout.excluded(HOME + "/.cache/a", pats))
        self.assertTrue(leftout.excluded(HOME + "/.var/app/org.x/cache/a", pats))
        self.assertFalse(leftout.excluded(HOME + "/Documents/a.txt", pats))

    def test_reasons(self):
        os.makedirs(HOME + "/tagged/in", exist_ok=True)
        with open(HOME + "/tagged/CACHEDIR.TAG", "wb") as f:
            f.write(leftout.CACHE_SIGN)
        cfg = {"path": [HOME]}
        self.assertIsNone(leftout.reason(cfg, HOME + "/Documents/gone/x"))
        self.assertIsNone(leftout.reason(cfg, os.path.dirname(HOME)))
        self.assertIn("outside", leftout.reason(cfg, "/etc/fstab"))
        self.assertIn("cache", leftout.reason(cfg, HOME + "/tagged/in/x"))
        self.assertIn("leaves it out", leftout.reason(cfg, HOME + "/.cache/x"))


@unittest.skipUnless(shutil.which("restic"), "restic isn't installed")
class Whole(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(HOME, ignore_errors=True)
        os.makedirs(HOME)
        self.repo = os.path.join(TMP, "repo-" + self.id().rsplit(".", 1)[-1])
        conf.save(conf.render(self.repo, ["~"], "echo secret"))
        restic.init(conf.load())
        self.docs = HOME + "/Docs [a]"
        self.file = self.docs + "/re*port.txt"

    def backup(self):
        # restic's alone: cli.run_backup's first prune and check took most of a test's time
        return restic.backup(conf.load(), conf.ensure_excludes(), cli.TAG)["snapshot_id"]

    def versions(self, path):
        code, out, err = lines("versions", path, "--json")
        self.assertEqual(code, 0, err)
        self.assertTrue(out[-1].get("done"), out)
        got = [o["version"] for o in out if "version" in o]
        self.assertEqual(out[-1]["versions"], len(got))
        return got, out[-1]

    def test_a_files_versions(self):
        write(self.file, "one", 1000)
        self.backup()
        second = self.backup()                  # the same: told once, at the newest that has it
        write(self.file, "two, longer", 2000)
        third = self.backup()
        got, end = self.versions(self.file)
        self.assertEqual([v["snapshot"] for v in got], [third, second])
        self.assertEqual([v["size"] for v in got], [11, 3])
        self.assertEqual([v["current"] for v in got], [True, False])
        self.assertEqual((end["snapshots"], end["left_out"]), (3, None))

    def test_only_touched_is_no_version_but_the_same_time_and_size_can_be(self):
        write(self.file, "one", 1000)
        first = self.backup()
        write(self.file, "two", 1000)           # as VeraCrypt: the size and the time kept
        self.backup()
        os.utime(self.file, (3000, 3000))
        last = self.backup()
        got, _ = self.versions(self.file)
        self.assertEqual([v["snapshot"] for v in got], [last, first])

    def test_a_deleted_file_and_one_never_there(self):
        write(self.file, "one")
        sid = self.backup()
        os.unlink(self.file)
        self.backup()
        self.assertEqual([v["snapshot"] for v in self.versions(self.file)[0]], [sid])
        self.assertEqual(self.versions(self.docs + "/never")[0], [])
        got, end = self.versions(HOME + "/.cache/x")
        self.assertEqual(got, [])
        self.assertIn("leaves it out", end["left_out"])

    def test_a_folders_versions_tell_a_change_deep_in_it(self):
        write(self.docs + "/sub/deep/x", "1", 1000)
        first = self.backup()
        write(self.docs + "/sub/deep/x", "2", 1000)
        self.backup()
        os.chmod(self.docs + "/sub/deep/x", 0o600)      # its ctime and mode alone: no version
        last = self.backup()
        got, _ = self.versions(self.docs)
        self.assertEqual([v["snapshot"] for v in got], [last, first])
        self.assertEqual((got[0]["kind"], got[0]["items"]), ("dir", 1))

    def test_what_a_folder_had(self):
        write(self.file, "one")
        with open(os.fsencode(self.docs) + b"/caf\xe9", "w") as f:
            f.write("x")
        sid = self.backup()
        os.unlink(self.file)
        code, out, err = lines("versions", self.docs, "--at", sid, "--json")
        self.assertEqual(code, 0, err)
        got = {e["name"]: e for e in out[0]["entries"]}
        self.assertEqual({n: e["here"] for n, e in got.items()}, {"re*port.txt": False, os.fsdecode(b"caf\xe9"): True})
        self.assertEqual(lines("versions", self.docs + "/no", "--at", sid, "--json")[0], 1)
        self.assertEqual(len(self.versions(os.fsdecode(os.fsencode(self.docs) + b"/caf\xe9"))[0]), 1)
        with open(os.fsencode(self.docs) + b"/b\xe2\x82x", "w") as f:     # a character cut short: two bytes, one by Python
            f.write("x")
        self.backup()
        self.assertEqual(len(self.versions(os.fsdecode(os.fsencode(self.docs) + b"/b\xe2\x82x"))[0]), 1)

    def test_a_snapshot_that_cant_be_read_doesnt_hide_the_others(self):
        write(self.file, "one")
        first = self.backup()
        before = self.packs()
        write(self.file, "two, gone")
        self.backup()
        damaged = self.packs() - before
        write(self.file, "three, the last")
        last = self.backup()
        for p in damaged:
            os.chmod(p, 0o600)
            os.unlink(p)
        shutil.rmtree(HOME + "/.cache/restic")
        for path in (self.file, self.docs):
            got, end = self.versions(path)
            self.assertEqual([v["snapshot"] for v in got], [last, first], path)
            self.assertEqual(end["unread"], 1)

    def packs(self):
        return {os.path.join(d, f) for d, _, fs in os.walk(self.repo + "/data") for f in fs}

    def test_a_file_that_was_a_folder_and_back(self):
        write(self.docs + "/was/x", "1")
        write(self.docs + "/now", "1")
        sid = self.backup()
        shutil.rmtree(self.docs + "/was")
        write(self.docs + "/was", "file")
        os.unlink(self.docs + "/now")
        os.mkdir(self.docs + "/now")
        self.assertEqual([(v["snapshot"], v["kind"]) for v in self.versions(self.docs + "/was")[0]], [(sid, "dir")])
        self.assertEqual([(v["snapshot"], v["kind"]) for v in self.versions(self.docs + "/now")[0]], [(sid, "file")])

    def test_a_home_reached_through_a_link(self):
        # /home -> /var/home: the backup has the path as it was given, not where it really is
        os.symlink(TMP, os.path.join(TMP, "linked"))
        link = os.path.join(TMP, "linked", "home")
        conf.save(conf.render(self.repo, [link], "echo secret"))
        write(self.file, "one")
        sid = self.backup()
        write(self.file, "now")
        for path in (self.file, self.file.replace(HOME, link)):
            got, end = self.versions(path)
            self.assertEqual(([v["snapshot"] for v in got], end["left_out"]), ([sid], None), path)
            made = lines("fetch", sid, path, "--json")[1][-1]["made"]
            self.assertEqual((os.path.dirname(made), read(made)), (os.path.dirname(path), "one"))
            os.unlink(made)

    def test_a_folder_that_became_a_link(self):
        write(self.file, "one")
        first = self.backup()
        os.mkdir(HOME + "/Sync")
        os.rename(self.docs, HOME + "/Sync/Docs")
        os.symlink("Sync/Docs", self.docs)
        write(self.file, "two, through the link")
        last = self.backup()
        write(self.file, "now")
        for path in (self.file, self.docs + "/"):
            self.assertEqual([v["snapshot"] for v in self.versions(path)[0]], [last, first], path)
        for sid, text in ((first, "one"), (last, "two, through the link")):
            self.assertEqual([e["name"] for e in lines("versions", self.docs, "--at", sid, "--json")[1][0]["entries"]],
                             ["re*port.txt"])
            made = lines("fetch", sid, self.file, "--json")[1][-1]["made"]
            self.assertEqual(read(made), text)
            os.unlink(made)
            made = lines("fetch", sid, self.docs + "/", "--json")[1][-1]["made"]   # the folder, not the link
            self.assertFalse(os.path.islink(made))
            self.assertRegex(made, r"/Docs \[a\] \(")
            self.assertEqual(read(made + "/re*port.txt"), text)
            shutil.rmtree(made)

    def test_a_reinstalled_computer_finds_its_host_names(self):
        write(self.file, "one")
        sid = self.backup()
        old, restic.machine_tag = restic.machine_tag, lambda: "machine-new"
        try:
            self.assertEqual([v["snapshot"] for v in self.versions(self.file)[0]], [sid])
        finally:
            restic.machine_tag = old

    @unittest.skipIf(os.geteuid() == 0, "root writes into a read-only folder")
    def test_into_a_read_only_folder_says_so(self):
        write(self.file, "one")
        sid = self.backup()
        os.chmod(self.docs, 0o555)
        try:
            code, out, err = lines("fetch", sid, self.file)
        finally:
            os.chmod(self.docs, 0o755)
        self.assertEqual((code, out), (1, []))
        self.assertIn("Nothing can be restored into", err)

    def test_a_deleted_one_comes_back_to_its_place(self):
        write(self.file, "one")
        write(self.docs + "/report.txt", "another that a * would take too")
        sid = self.backup()
        shutil.rmtree(self.docs)
        code, out, err = lines("fetch", sid, self.file, "--json")
        self.assertEqual((code, out[-1]), (0, {"made": self.file}), err)
        self.assertEqual(os.listdir(self.docs), ["re*port.txt"])
        self.assertEqual(read(self.file), "one")

    def test_beside_the_present_one_never_over_it(self):
        write(self.file, "one")
        sid = self.backup()
        write(self.file, "now")
        a, b = (lines("fetch", sid, self.file, "--json")[1][-1]["made"] for _ in range(2))
        self.assertRegex(a, r"/re\*port \(\d{4}-\d\d-\d\d \d\d\.\d\d\)\.txt$")
        self.assertRegex(b, r"\d\d\.\d\d, 2\)\.txt$")
        self.assertEqual([read(p) for p in (self.file, a, b)], ["now", "one", "one"])
        self.assertEqual(len(os.listdir(self.docs)), 3)

    def test_a_read_only_folder(self):
        write(self.docs + "/ro/in/f", "1")
        os.chmod(self.docs + "/ro/in", 0o555)
        os.chmod(self.docs + "/ro", 0o555)
        os.chmod(self.docs, 0o555)
        try:
            sid = self.backup()
        finally:
            os.chmod(self.docs, 0o755)
        code, out, err = lines("fetch", sid, self.docs + "/ro", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(read(out[-1]["made"] + "/in/f"), "1")
        self.assertEqual(os.stat(out[-1]["made"]).st_mode & 0o777, 0o555)
        self.assertEqual(len(os.listdir(self.docs)), 2)
        for p in (self.docs + "/ro", out[-1]["made"]):      # so that the next test's setUp can clear it
            os.chmod(p, 0o755)
            os.chmod(p + "/in", 0o755)

    def test_one_that_isnt_there_leaves_nothing(self):
        write(self.file, "one")
        sid = self.backup()
        code, out, err = lines("fetch", sid, HOME + "/gone/deep/x", "--into", HOME + "/p/q/", "--json")
        self.assertFalse(os.path.exists(HOME + "/p"))
        code, out, err = lines("fetch", sid, HOME + "/gone/deep/x", "--json")
        self.assertEqual(code, 1, out)
        self.assertFalse(os.path.exists(HOME + "/gone"))
        self.assertEqual(lines("fetch", "0000", self.file)[0], 1)

    def test_out_of_reach_says_so(self):
        write(self.file, "one")
        sid = self.backup()
        shutil.rmtree(self.repo)
        for args in (("versions", self.file, "--json"), ("fetch", sid, self.file)):
            code, out, err = lines(*args)
            self.assertEqual((code, out), (1, []))
            self.assertIn("can't be reached now", err)

    def test_cancelled_it_leaves_nothing_behind(self):
        # A restic that never answers, as a connection gone quiet: SIGTERM (Files' Esc) ends it and the part goes
        write(self.file, "one")
        sid = self.backup()
        os.unlink(self.file)
        slow = os.path.join(TMP, "slow")
        os.makedirs(slow, exist_ok=True)
        with open(slow + "/restic", "w") as f:
            f.write('#!/bin/bash\ncase " $* " in *" restore "*|*" cat "*) echo $$ >>%s/pids; exec sleep 60;; esac\nexec %s "$@"\n'
                    % (slow, shutil.which("restic")))
        os.chmod(slow + "/restic", 0o755)
        env = dict(os.environ, PATH=slow + ":" + os.environ["PATH"])
        for args in (["fetch", sid, self.file], ["versions", self.docs, "--json"]):
            open(slow + "/pids", "w").close()
            p = subprocess.Popen([sys.executable, cli.__file__] + args, env=env, stdout=subprocess.DEVNULL)
            for _ in range(100):
                if read(slow + "/pids"):
                    break
                time.sleep(0.1)
            p.terminate()
            self.assertEqual(p.wait(timeout=10), 130)
            for pid in read(slow + "/pids").split():
                self.assertFalse(os.path.exists("/proc/" + pid), "restic runs on")
            self.assertEqual(os.listdir(self.docs), [])


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
