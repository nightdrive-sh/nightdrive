#!/usr/bin/env python3
"""cli.py's arguments on stdin (#4722): `.github/ci/check.py --test plugins/files/lib/cli_test.py`. The window writes
them NUL-separated to `cli.py --args-from -`, as 20 000 paths in argv pass ARG_MAX and the helper never started: a
move of that many goes through, an empty last argument stays, a name with a dash or a newline is a name, and the
undo it prints runs the same way. A name that isn't UTF-8 (Latin-1 from an old USB stick, #4721) comes in as "%XX"
(Format.wire), goes out in ASCII JSON as its lone surrogates, and a copy of a folder holding one goes through."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cli  # noqa: E402


def run(args, ok=True):
    """cli.py as Ops.qml runs it: the arguments on stdin, NUL between them, each escaped as Format.wire does (more:
    every byte, which reads back the same)"""
    r = subprocess.run([sys.executable, "-I", str(HERE / "cli.py"), "--args-from", "-"],
                       input="\0".join(quote(os.fsencode(str(a)), safe="") for a in args).encode(),
                       capture_output=True, timeout=120)
    if ok:
        assert r.returncode == 0, r.stderr.decode()
        return json.loads(r.stdout.decode("ascii").strip().split("\n")[-1])
    return r


class ArgsFrom(unittest.TestCase):
    def test_split(self):
        self.assertEqual(cli.args_from(io.BytesIO(b"move\0--into\0/a b\0-x\0line\nbreak")),
                         ["move", "--into", "/a b", "-x", "line\nbreak"])
        self.assertEqual(cli.args_from(io.BytesIO(b"place-move\0/a\0--before\0")), ["place-move", "/a", "--before", ""])
        self.assertEqual(cli.args_from(io.BytesIO("ä".encode())), ["ä"])
        self.assertEqual(cli.args_from(io.BytesIO(b"")), [])
        # Format.wire: "%" as "%25", a byte UTF-8 can't take as "%XX"; what isn't an escape stays
        self.assertEqual(cli.args_from(io.BytesIO(b"/k%E4yr%e4.txt\x00100%25 %zz")), ["/k\udce4yr\udce4.txt", "100% %zz"])

    def test_beyond_arg_max(self):
        """Names of 120 characters, at least 20 000 as the review's folder (some 2.8 MB of arguments), and more where
        argv takes that much: its limit is a quarter of the stack's, 2 MB here and 4 MB on GitHub's machine (#5061)"""
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp, "a"), Path(tmp, "b")
            a.mkdir(); b.mkdir()
            # The kernel takes at most 6 MB of arguments whatever the stack (3/4 of _STK_LIM): an unlimited stack's
            # ARG_MAX is no count of files to make
            arg_max = min(os.sysconf("SC_ARG_MAX"), 6 << 20)
            count = max(20000, arg_max // 100)
            paths = []
            for i in range(count):
                p = a / ("%06d-" % i + "x" * 113)
                p.touch()
                paths.append(str(p))
            size = sum(len(p) + 1 for p in paths)
            self.assertGreater(size, arg_max)
            d = run(["move", "--into", b, "--"] + paths)
            self.assertEqual(len(d["moved"]), count)
            self.assertEqual(len(os.listdir(b)), count)
            self.assertEqual(os.listdir(a), [])
            run(d["undo"])                     # the undo, as long, back through stdin too
            self.assertEqual(len(os.listdir(a)), count)
            self.assertEqual(os.listdir(b), [])

    def test_odd_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            run(["new", "--dir", "--", tmp, "-dash\nnewline"])     # as Ops.create sends it
            self.assertTrue(Path(tmp, "-dash\nnewline").is_dir())
            d = run(["rename", "--", Path(tmp, "-dash\nnewline"), "-other"])
            self.assertTrue(Path(tmp, "-other").is_dir())
            run(d["undo"])
            self.assertTrue(Path(tmp, "-dash\nnewline").is_dir())

    def test_a_name_not_in_utf8(self):
        """A copy of a folder with a Latin-1 name in it stopped at its progress line (UnicodeEncodeError), leaving the
        copy half done; trash and the trash's list did the same (#4721)"""
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["XDG_DATA_HOME"] = str(Path(tmp, "data"))     # the trash: the child gets it, -I keeps env
            try:
                src, dst = Path(tmp, "stick"), Path(tmp, "copy")
                src.mkdir(); dst.mkdir()
                odd = os.fsdecode(b"k\xe4yr\xe4.txt")
                (src / odd).write_text("x")
                (src / "z.txt").write_text("z")
                r = run(["copy", "--into", dst, "--", src], ok=False)
                self.assertEqual(r.returncode, 0, r.stderr.decode())
                lines = [json.loads(x) for x in r.stdout.decode("ascii").splitlines()]
                self.assertIn(odd, {d.get("name") for d in lines})       # its progress line, in \udcXX
                self.assertEqual(sorted(os.listdir(dst / "stick")), sorted([odd, "z.txt"]))
                d = run(["trash", "--", src / odd])
                self.assertFalse((src / odd).exists())
                items = run(["trash-list"])["items"]
                self.assertEqual([(i["name"], i["origin"]) for i in items], [(odd, str(src / odd))])
                run(d["undo"])                                          # restore, its id escaped as Ops sends it
                self.assertTrue((src / odd).exists())
            finally:
                del os.environ["XDG_DATA_HOME"]

    def test_refusal_said(self):
        r = run(["rename", "/nonexistent-4722/x", "y"], ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stderr.strip())


if __name__ == "__main__":
    unittest.main()
