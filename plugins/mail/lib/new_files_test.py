#!/usr/bin/env python3
"""`nightmail new FILE…` (Files' m): more paths than fit the one argument they go to Mail in (MAX_ARG_STRLEN, 128 KiB)
are refused with a word to compress them, before Mail is started or asked; before, qs failed to start and only bash's
"Argument list too long" was left (#4868). Runs bin/nightmail with a stand-in qs that only notes it was called."""
import os, subprocess, tempfile, unittest
from pathlib import Path

NIGHTMAIL = Path(__file__).resolve().parent.parent / "bin/nightmail"


class NewFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        (self.t / "bin").mkdir()
        qs = self.t / "bin/qs"
        qs.write_text(f"#!/bin/sh\necho \"$1\" >> {self.t}/qs-called\nexit 1\n")
        qs.chmod(0o755)
        self.env = {"HOME": str(self.t), "PATH": f"{self.t}/bin:/usr/bin:/bin", "LANG": "C.UTF-8"}

    def tearDown(self):
        self.tmp.cleanup()

    def test_too_many_files_are_refused(self):
        d = self.t / "many"
        d.mkdir()
        # ~1000 paths of ~200 bytes: past the 120 000 bytes `new` hands on, under ARG_MAX for nightmail itself
        files = []
        for i in range(700):
            f = d / (f"{i:04d}-" + "ä" * 90)
            f.write_text("x")
            files.append(str(f))
        r = subprocess.run(["bash", str(NIGHTMAIL), "new", "--", *files], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("too many files for one message (700): compress them first", r.stderr)
        self.assertFalse((self.t / "qs-called").exists())


if __name__ == "__main__":
    unittest.main()
