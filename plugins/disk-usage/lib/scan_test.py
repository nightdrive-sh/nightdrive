#!/usr/bin/env python3
"""scan.py and claude.py: the cache and the chosen folders, and what Claude's top shows (hidden names folded, only
the folders Access lets it use)."""

import io
import json
import os
import resource
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

# A home of its own before the modules read it
TMP = tempfile.TemporaryDirectory()
HOME = os.path.realpath(TMP.name)
os.environ.update(HOME=HOME, XDG_CACHE_HOME=HOME + "/.cache", XDG_STATE_HOME=HOME + "/.local/state")
for var in ("NIGHTDRIVE_MCP", "NIGHTDRIVE_MCP_OPTIONS", "NIGHTDRIVE_MCP_OPTIONS_FROM"):
    os.environ.pop(var, None)

# CI runs the tests with python3 -I, which leaves the script's own folder off the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import claude  # noqa: E402
import scan  # noqa: E402


def write(path, n=50_000):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(os.urandom(n))


class Scan(unittest.TestCase):
    def test_scan_cached_and_read_back(self):
        write(f"{HOME}/Pictures/a.jpg")
        r = scan.scan(HOME + "/Pictures", progress=False)
        self.assertTrue(os.path.isfile(scan.cache_file(HOME + "/Pictures")))
        self.assertEqual(scan.read_cache(HOME + "/Pictures")["total"], r["total"])
        self.assertTrue(scan.cache_file(HOME + "/Pictures").startswith(HOME + "/.cache/nightdrive/disk-usage/"))

    def test_a_small_folder_on_a_big_disk(self):
        """Its first scan guesses its size from the disk's: its entries came as one row of smaller items (#5998)"""
        for n in "abc":
            write(f"{HOME}/Small/{n}/file", 200_000)
        with mock.patch.object(scan.walk, "disk", return_value={"size": 2 * 10**12, "free": 10**11, "used": 15 * 10**11}):
            r = scan.scan(HOME + "/Small", progress=False)
        self.assertEqual(sorted(k["n"] for k in r["tree"]["c"]), ["a", "b", "c"])
        self.assertEqual(r["files"], 3)

    def test_many_small_ones_are_walked_once(self):
        """Nothing in it is big enough for a row of its own: a second walk would end the same"""
        for n in range(20):
            write(f"{HOME}/Mails/{n}", 20_000)
        big = {"size": 2 * 10**12, "free": 10**11, "used": 15 * 10**11}
        with mock.patch.object(scan.walk, "disk", return_value=big), mock.patch.object(scan.walk, "Scan", wraps=scan.walk.Scan) as walked:
            r = scan.scan(HOME + "/Mails", progress=False)
        self.assertEqual((walked.call_count, [k["i"] for k in r["tree"]["c"]]), (1, [20]))

    def run_scan(self, *args, **kw):
        """scan.py as a command of its own, its output strict UTF-8 as in a terminal"""
        env = {**os.environ, "PYTHONIOENCODING": "utf-8:strict"}
        return subprocess.run([sys.executable, "-B", scan.__file__, *args], env=env, capture_output=True, timeout=60, **kw)

    def test_full_disk_still_gives_the_result(self):
        """No file may grow past 64 bytes: the cache's write fails midway, as on a full disk"""
        write(f"{HOME}/Full/a.bin")

        def full():
            resource.setrlimit(resource.RLIMIT_FSIZE, (64, 64))
        p = self.run_scan("scan", HOME + "/Full", preexec_fn=full)
        self.assertEqual((p.returncode, p.stderr), (0, b""))
        done, result = [json.loads(line) for line in p.stdout.splitlines()][-2:]
        self.assertEqual(done, {"done": HOME + "/Full"})
        self.assertEqual((result["path"], result["files"]), (HOME + "/Full", 1))
        self.assertFalse(os.path.exists(scan.cache_file(HOME + "/Full")))
        self.assertEqual([n for n in os.listdir(scan.CACHE_DIR) if n.endswith(".tmp")], [])
        p = self.run_scan("top", HOME + "/Full", preexec_fn=full)
        self.assertEqual((p.returncode, p.stderr), (0, b""))
        self.assertIn(b"(1 files", p.stdout)

    def test_two_writes_at_once_have_their_own_tmp(self):
        file, dump, tmps = scan.CACHE_DIR + "/two.json", json.dump, []

        def slow(data, f, **kw):
            tmps.append([n for n in os.listdir(scan.CACHE_DIR) if n.startswith("two.json.")])
            if data == "window":
                scan.write_json(file, "claude")
            dump(data, f, **kw)
        with mock.patch.object(scan.json, "dump", slow):
            scan.write_json(file, "window")
        self.assertEqual([len(t) for t in tmps], [1, 2])
        with open(file) as f:
            self.assertEqual(json.load(f), "window")

    def test_left_tmp_goes_once_old(self):
        os.makedirs(scan.CACHE_DIR, exist_ok=True)
        old, new = scan.CACHE_DIR + "/a.json.x.tmp", scan.CACHE_DIR + "/b.json.y.tmp"
        for f in (old, new):
            write(f, 10)
        self.addCleanup(os.unlink, new)
        os.utime(old, (0, 0))
        scan.forget_old()
        self.assertEqual((os.path.exists(old), os.path.exists(new)), (False, True))

    def test_name_that_is_not_utf8(self):
        folder = os.fsencode(HOME) + b"/caf\xe9"
        os.makedirs(folder + b"/in\xe9")
        with open(folder + b"/in\xe9/f", "wb") as f:
            f.write(os.urandom(9_000_000))
        p = self.run_scan("top", folder)
        self.assertEqual((p.returncode, p.stderr), (0, b""))
        self.assertIn("/caf\ufffd (1 files", p.stdout.decode())
        p = self.run_scan("scan", folder, "9000000")
        self.assertEqual((p.returncode, p.stderr), (0, b""))
        self.assertEqual(scan.read_cache(os.fsdecode(folder))["tree"]["c"][0]["n"], "in\udce9")
        p = self.run_scan("top", folder)            # the last scan's size now keeps its rows on any disk
        self.assertIn("in\ufffd/", p.stdout.decode())

    def test_not_a_folder(self):
        with self.assertRaises(SystemExit):
            scan.scan(HOME + "/nothing", progress=False)

    def test_remember_newest_first_and_capped(self):
        for i in range(scan.MAX_FOLDERS + 2):
            os.makedirs(f"{HOME}/f{i}", exist_ok=True)
            scan.remember(f"{HOME}/f{i}")
        got = scan.folders()
        self.assertEqual(len(got), scan.MAX_FOLDERS)
        self.assertEqual(got[0], f"{HOME}/f{scan.MAX_FOLDERS + 1}")
        scan.remember(got[0], add=False)
        self.assertNotIn(got[0], scan.folders())

    def test_places_start_with_home_and_system(self):
        p = scan.places()
        self.assertEqual([r["path"] for r in p[:2]], [os.path.expanduser("~"), "/"])
        self.assertIn("free", p[0]["disk"])

    def test_human(self):
        self.assertEqual(scan.human(512), "512 B")
        self.assertEqual(scan.human(1_500_000), "1.5 MB")
        self.assertEqual(scan.human(250_000_000_000), "250 GB")


class Claude(unittest.TestCase):
    def setUp(self):
        # A first scan expects the disk's used space and folds what is under 1/EARLY_FOLD of it: on CI's disk that is
        # megabytes, which would fold these test files away. A small disk keeps the result the same everywhere.
        disk = mock.patch.object(scan.walk, "disk", return_value={"size": 10**9, "free": 10**8, "used": 10**6})
        disk.start()
        self.addCleanup(disk.stop)
        write(f"{HOME}/Videos/film.mkv", 300_000)
        write(f"{HOME}/.secret-app/data.bin", 200_000)
        write(f"{HOME}/.cache/thing/blob", 100_000)

    def tearDown(self):
        for var in ("NIGHTDRIVE_MCP", "NIGHTDRIVE_MCP_OPTIONS_FROM"):
            os.environ.pop(var, None)

    def as_claude(self, folders):
        os.environ["NIGHTDRIVE_MCP"] = "1"
        os.environ["NIGHTDRIVE_MCP_OPTIONS_FROM"] = json.dumps({"apps-files": {"folders": folders}})

    def top(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            claude.main(["claude.py", "top", *args])
        return json.loads(out.getvalue())

    def test_hidden_names_folded(self):
        self.as_claude(["~"])
        r = self.top("--limit", "50")
        names = [e["name"] for e in r["entries"]]
        self.assertFalse([n for n in names if n.startswith(".")], names)
        hidden = [e for e in r["entries"] if e["kind"] == claude.HIDDEN]
        self.assertEqual(len(hidden), 1)
        self.assertGreaterEqual(hidden[0]["size"], 300_000)
        self.assertIn("Videos", names)

    def test_outside_claudes_folders_refused(self):
        os.makedirs(f"{HOME}/Downloads", exist_ok=True)
        self.as_claude(["~/Downloads"])
        with self.assertRaises(SystemExit):
            self.top("--", HOME + "/Videos")
        with self.assertRaises(SystemExit):
            self.top()                          # home itself is outside Downloads

    def test_hidden_or_outside_home_refused(self):
        self.as_claude(["~"])
        for path in (HOME + "/.cache", "/etc", HOME + "/Videos/../.cache"):
            with self.assertRaises(SystemExit, msg=path):
                self.top("--", path)

    def test_link_counts_where_it_leads(self):
        os.makedirs(f"{HOME}/Downloads", exist_ok=True)
        os.symlink(HOME + "/.cache", f"{HOME}/Downloads/sneaky")
        self.as_claude(["~/Downloads"])
        with self.assertRaises(SystemExit):
            self.top("--", HOME + "/Downloads/sneaky")

    def test_card_names_kinds_and_refuses_unknown(self):
        out = claude.card(["thumbnails", "packages"])
        self.assertEqual(out["Empties"].splitlines()[0].split(":")[0], "Thumbnails")
        with self.assertRaises(SystemExit):
            claude.card(["home"])


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        TMP.cleanup()
