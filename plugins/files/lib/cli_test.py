#!/usr/bin/env python3
"""cli.py's arguments on stdin (#4722): `.github/ci/check.py --test plugins/files/lib/cli_test.py`. The window writes
them NUL-separated to `cli.py --args-from -`, as 20 000 paths in argv pass ARG_MAX and the helper never started: a
move of that many goes through, an empty last argument stays, a name with a dash or a newline is a name, and the
undo it prints runs the same way."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cli  # noqa: E402


def run(args, ok=True):
    """cli.py as Ops.qml runs it: the arguments on stdin, NUL between them"""
    r = subprocess.run([sys.executable, "-I", str(HERE / "cli.py"), "--args-from", "-"],
                       input="\0".join(map(str, args)).encode(), capture_output=True, timeout=120)
    if ok:
        assert r.returncode == 0, r.stderr.decode()
        return json.loads(r.stdout.decode().strip().split("\n")[-1])
    return r


class ArgsFrom(unittest.TestCase):
    def test_split(self):
        self.assertEqual(cli.args_from(io.BytesIO(b"move\0--into\0/a b\0-x\0line\nbreak")),
                         ["move", "--into", "/a b", "-x", "line\nbreak"])
        self.assertEqual(cli.args_from(io.BytesIO(b"place-move\0/a\0--before\0")), ["place-move", "/a", "--before", ""])
        self.assertEqual(cli.args_from(io.BytesIO("ä".encode())), ["ä"])
        self.assertEqual(cli.args_from(io.BytesIO(b"")), [])

    def test_beyond_arg_max(self):
        """20 000 names of 120 characters, as the review's folder: some 2.8 MB of arguments, more than argv takes"""
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp, "a"), Path(tmp, "b")
            a.mkdir(); b.mkdir()
            paths = []
            for i in range(20000):
                p = a / ("%05d-" % i + "x" * 114)
                p.touch()
                paths.append(str(p))
            size = sum(len(p) + 1 for p in paths)
            self.assertGreater(size, os.sysconf("SC_ARG_MAX"))
            d = run(["move", "--into", b, "--"] + paths)
            self.assertEqual(len(d["moved"]), 20000)
            self.assertEqual(len(os.listdir(b)), 20000)
            self.assertEqual(os.listdir(a), [])
            run(d["undo"])                     # the undo, as long, back through stdin too
            self.assertEqual(len(os.listdir(a)), 20000)
            self.assertEqual(os.listdir(b), [])

    def test_odd_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            run(["new", "--dir", "--", tmp, "-dash\nnewline"])     # as Ops.create sends it
            self.assertTrue(Path(tmp, "-dash\nnewline").is_dir())
            d = run(["rename", "--", Path(tmp, "-dash\nnewline"), "-other"])
            self.assertTrue(Path(tmp, "-other").is_dir())
            run(d["undo"])
            self.assertTrue(Path(tmp, "-dash\nnewline").is_dir())

    def test_refusal_said(self):
        r = run(["rename", "/nonexistent-4722/x", "y"], ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stderr.strip())


if __name__ == "__main__":
    unittest.main()
