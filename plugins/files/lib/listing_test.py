#!/usr/bin/env python3
"""listing.py and search.py --wire with names that aren't UTF-8 (#4900):
`.github/ci/check.py --test plugins/files/lib/listing_test.py`."""

import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from urllib.parse import quote_from_bytes

HERE = os.path.dirname(os.path.abspath(__file__))


def wire(b):
    """Format.wire of a path given as bytes: "%" as %25, a byte that isn't UTF-8 as %XX, the rest as it is"""
    return quote_from_bytes(b, safe=bytes(range(0x20, 0x7f)).replace(b"%", b"")).replace("%2F", "/")


def touch(path, data=b""):
    with open(path, "wb") as f:     # bytes: such a name
        f.write(data)


class Listing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.dir = os.fsencode(self.tmp)

    def start(self, folder, *extra, script=(os.path.join(HERE, "listing.py"),)):
        p = subprocess.Popen([sys.executable, "-I", *script, "--wire", wire(folder), *extra],
                             stdout=subprocess.PIPE, bufsize=0)     # line()'s select sees a second line only unbuffered
        self.addCleanup(lambda: (p.kill(), p.wait(), p.stdout.close()))
        return p

    def line(self, p, timeout=5):
        r, _, _ = select.select([p.stdout], [], [], timeout)
        self.assertTrue(r, "no line from listing.py")
        return json.loads(p.stdout.readline())

    def test_only_names_that_arent_utf8_then_those_made(self):
        touch(self.dir + b"/a.txt")
        touch(self.dir + b"/caf\xe9.txt", b"xyz")
        p = self.start(self.dir)
        d = self.line(p)
        self.assertEqual(d["folder"], self.tmp)
        self.assertEqual([r["name"] for r in d["rows"]], ["caf\udce9.txt"])
        r = d["rows"][0]
        self.assertEqual((r["path"], r["dir"], r["size"]), (self.tmp + "/caf\udce9.txt", False, 3))
        # A UTF-8 name written: the model has its row, and is told of the write (#5785); a Latin-1 one: a line with it
        touch(self.dir + b"/b.txt", b"1234")
        d = self.line(p)
        self.assertEqual([(r["name"], r["size"]) for r in d["written"]], [("b.txt", 4)])
        os.mkdir(self.dir + b"/na\xefve")
        d = self.line(p)
        self.assertEqual([(r["name"], r["dir"]) for r in d["rows"]], [("caf\udce9.txt", False), ("na\udcefve", True)])
        os.remove(self.dir + b"/caf\xe9.txt")
        self.assertEqual([r["name"] for r in self.line(p)["rows"]], ["na\udcefve"])

    def test_what_came_and_went_is_told_once_it_is_quiet(self):
        """For Folder.qml to check its rows against: the model may have lost a change (#6176)"""
        for i in range(16):
            touch(self.dir + b"/%d.png" % i)
        away = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, away)
        p = self.start(self.dir)
        self.assertEqual(self.line(p)["rows"], [])
        for i in range(16):
            os.rename(self.dir + b"/%d.png" % i, os.fsencode(away) + b"/%d.png" % i)
        os.mkdir(self.dir + b"/new")
        self.assertEqual([(r["name"], r["dir"]) for r in self.line(p)["written"]], [("new", True)])
        self.assertEqual(sorted(self.line(p)["gone"]), sorted(f"{i}.png" for i in range(16)))

    def test_all_of_a_folder_whose_path_isnt_utf8(self):
        odd = self.dir + b"/dir\xe9"
        os.mkdir(odd)
        touch(odd + b"/b.txt")
        touch(odd + b"/.hidden")
        d = self.start(odd, "--all")
        rows = self.line(d)["rows"]
        self.assertEqual([r["path"] for r in rows], [self.tmp + "/dir\udce9/.hidden", self.tmp + "/dir\udce9/b.txt"])

    def unwatched(self, folder, *extra, tries=99):
        """listing.py with no inotify to be had for its first tries (the user's all taken, #5848)"""
        code = ("import sys; sys.path.insert(0, %r); import listing; real, left = listing.watch, [None] * %d\n"
                "listing.POLL = 0.2; listing.watch = lambda f: left.pop() if left else real(f)\n"
                "sys.exit(listing.main(sys.argv[1:]))" % (HERE, tries))
        return self.start(folder, *extra, script=("-c", code))

    def test_a_folder_that_cant_be_watched(self):
        """A chmod and a file made are told all the same, and the folder's end"""
        folder = self.dir + b"/d"
        os.mkdir(folder)
        touch(folder + b"/run.sh")
        some, every = self.unwatched(folder), self.unwatched(folder, "--all")
        self.assertEqual(self.line(some)["rows"], [])
        self.assertEqual(len(self.line(every)["rows"]), 1)
        os.chmod(folder + b"/run.sh", 0o755)
        self.assertIs(self.line(some)["changed"], True)
        self.assertEqual([r["name"] for r in self.line(every)["rows"]], ["run.sh"])
        touch(folder + b"/caf\xe9")
        self.assertEqual([r["name"] for r in self.line(some)["rows"]], ["caf\udce9"])
        self.assertIs(self.line(some)["changed"], True)
        self.assertEqual(len(self.line(every)["rows"]), 2)
        shutil.rmtree(folder)
        for p in (some, every):
            d = self.line(p)
            while d.get("there"):       # a look midway through the delete
                d = self.line(p)
            self.assertEqual((d["there"], d["rows"]), (False, []))

    def test_watched_once_it_can_be(self):
        p = self.unwatched(self.dir, tries=2)
        self.assertEqual(self.line(p)["rows"], [])
        fds, end = "/proc/%d/fd/" % p.pid, time.monotonic() + 5
        while not any(os.path.realpath(fds + f).endswith("inotify") for f in os.listdir(fds)):
            self.assertLess(time.monotonic(), end, "still not watched")
            time.sleep(0.05)
        time.sleep(0.3)                 # the look after it done
        touch(self.dir + b"/b.txt", b"1234")
        self.assertEqual([r["name"] for r in self.line(p)["written"]], ["b.txt"])    # only the watch says written

    def test_a_chmod_is_told_while_watched(self):
        """The model may be blind though this isn't: it had no instance as its window opened (#5848)"""
        touch(self.dir + b"/run.sh")
        p = self.start(self.dir)
        self.line(p)
        os.chmod(self.dir + b"/run.sh", 0o755)
        self.assertIs(self.line(p)["changed"], True)

    def test_a_drive_that_gives_an_error_is_asked_again(self):
        """Its server is gone: an empty list would say "Empty folder" of one that isn't (#6171)"""
        sys.path.insert(0, HERE)
        import listing
        touch(os.path.join(self.dir, b"a"))
        plain, tries = os.listdir, []

        def flaky(path):
            tries.append(path)
            if len(tries) < 3:
                raise OSError(5, "Input/output error")
            return plain(path)
        with mock.patch.object(os, "listdir", flaky), mock.patch.object(listing, "AGAIN", 0.01):
            self.assertEqual([r["name"] for r in listing.rows(self.dir, True)], ["a"])
        self.assertEqual(listing.rows(os.path.join(self.dir, b"none"), True), [])

    def test_a_folder_that_goes_and_is_made_anew(self):
        """Told as gone, then as at first, and followed again (#6176)"""
        odd = self.dir + b"/gone"
        os.mkdir(odd)
        touch(odd + b"/\xe0")
        p = self.start(odd)
        self.assertEqual(len(self.line(p)["rows"]), 1)
        shutil.rmtree(odd)
        d = self.line(p)
        self.assertEqual((d["there"], d["rows"]), (False, []))
        os.mkdir(odd)
        d = self.line(p)
        self.assertEqual((d["there"], d["rows"]), (True, []))
        self.assertIs(self.line(p)["changed"], True)
        touch(odd + b"/b.txt")
        self.assertEqual([r["name"] for r in self.line(p)["written"]], ["b.txt"])


@unittest.skipUnless(shutil.which("fd") or shutil.which("fdfind"), "needs fd")
class SearchWire(unittest.TestCase):
    def test_a_folder_named_in_latin1(self):
        with tempfile.TemporaryDirectory() as tmp:
            odd = os.fsencode(tmp) + b"/dir\xe9"
            os.mkdir(odd)
            touch(odd + b"/report.txt")
            out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "search.py"), "--wire", wire(odd),
                                  "report"], capture_output=True, text=True)
            rows = [r for line in out.stdout.splitlines() for r in json.loads(line).get("rows", [])]
            self.assertEqual([r["path"] for r in rows], [tmp + "/dir\udce9/report.txt"])


if __name__ == "__main__":
    unittest.main()
