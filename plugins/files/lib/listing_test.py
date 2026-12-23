#!/usr/bin/env python3
"""listing.py, unwire.py and search.py --wire with names that aren't UTF-8 (#4900):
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

    def start(self, folder, *extra):
        p = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "listing.py"), "--wire", wire(folder), *extra],
                             stdout=subprocess.PIPE, text=True)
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

    def test_all_of_a_folder_whose_path_isnt_utf8(self):
        odd = self.dir + b"/dir\xe9"
        os.mkdir(odd)
        touch(odd + b"/b.txt")
        touch(odd + b"/.hidden")
        d = self.start(odd, "--all")
        rows = self.line(d)["rows"]
        self.assertEqual([r["path"] for r in rows], [self.tmp + "/dir\udce9/.hidden", self.tmp + "/dir\udce9/b.txt"])

    def test_ends_when_the_folder_goes(self):
        odd = self.dir + b"/gone"
        os.mkdir(odd)
        touch(odd + b"/\xe0")
        p = self.start(odd)
        self.assertEqual(len(self.line(p)["rows"]), 1)
        shutil.rmtree(odd)
        self.assertEqual(self.line(p)["rows"], [])
        deadline = time.monotonic() + 5
        while p.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(p.returncode, 0)


class Unwire(unittest.TestCase):
    def test_runs_the_command_with_the_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            odd = os.fsencode(tmp) + b"/100%\xe9"
            os.mkdir(odd)
            script = '[ -d "$1" ] && printf %s "$1"'
            out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "unwire.py"), "sh", "-c",
                                  wire(script.encode()), "-", wire(odd)], capture_output=True)
            self.assertEqual((out.returncode, out.stdout), (0, odd))


    def test_the_command_gets_sigpipe_back(self):
        """Python ignores SIGPIPE, and exec would pass that on to the terminal's shell (found in review)"""
        out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "unwire.py"), "grep", "SigIgn", "/proc/self/status"],
                             capture_output=True, text=True)
        ignored = int(out.stdout.split()[1], 16)
        self.assertFalse(ignored & (1 << 12), "SIGPIPE ignored")      # bit signal-1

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
