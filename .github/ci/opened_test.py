"""What a test opens, as strace tells it (#6212), and the list made of the parts' reports.

Run through .github/ci/check.py --test .github/ci/opened_test.py."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opened  # noqa: E402
import summary  # noqa: E402
from tests_test import Repo  # noqa: E402

# Through a link, from a program it starts, by a module's compiled copy; and one it only looks for
OPENS = """import os, subprocess, sys, unittest
sys.path.insert(0, os.getcwd())
class T(unittest.TestCase):
    def test_it(self):
        subprocess.run(["cat", "link"], check=True)
        import module
        os.path.exists("unopened")
        self.assertFalse(os.path.exists("missing"))
unittest.main()
"""


class Read(unittest.TestCase):
    def test_a_trace(self):
        lines = ['7 openat(AT_FDCWD</r>, "a.py", O_RDONLY|O_CLOEXEC) = 3</r/a.py>\n',
                 '7 openat(AT_FDCWD</r>, "x", O_RDONLY) = 3</r/lib/__pycache__/b.cpython-314.pyc>\n',
                 '8 <... openat resumed>)             = 12</r/with space.qml>\n',
                 '8 openat(AT_FDCWD</r>, "u", O_RDONLY) = 3</r/untracked>\n',
                 '8 openat(AT_FDCWD</r>, "u", O_RDONLY) = 3</rest/a.py>\n', '8 +++ exited with 0 +++\n']
        self.assertEqual(opened.read(lines, "/r", {"a.py", "lib/b.py", "with space.qml", "c"}),
                         {"a.py", "lib/b.py", "with space.qml"})


@unittest.skipUnless(shutil.which("strace"), "strace is not installed")
@unittest.skipIf(os.environ.get(opened.TRACED), "strace runs this test itself, and can't run another")
class Traced(Repo):
    def test_the_files_a_test_opens(self):
        for name in ("real", "unopened", "module.py"):
            with open(os.path.join(self.root, name), "w"):
                pass
        os.symlink("real", os.path.join(self.root, "link"))
        self.files(a=OPENS)
        p = self.python(f"import opened\nt = opened.Trace({self.root!r})\nn = tests.run({self.root!r}, trace=t)\n"
                        "print('FOUND', t.found)\nsys.exit(n)")
        out = p.communicate(timeout=50)[0]
        self.assertEqual(p.returncode, 0, out)
        self.assertIn("FOUND {'a_test.py': ['a_test.py', 'module.py', 'real']}", out)


class Whole(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.parts = [p for p in summary.expected() if p.startswith("tests ")]

    def make(self, **last):
        for i, part in enumerate(self.parts):
            os.makedirs(os.path.join(self.dir, "in", str(i)), exist_ok=True)
            report = {"part": part, "commit": "abc", "opened": {f"t{i:02}_test.py": ["shared", f"f{i:02}"]}}
            with open(os.path.join(self.dir, "in", str(i), "ci-result.json"), "w") as fh:
                json.dump({**report, **(last if part == self.parts[-1] else {})}, fh)
        path = os.path.join(self.dir, "opened.json")
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "opened.py"), os.path.join(self.dir, "in"), path],
                           capture_output=True, text=True)
        return r, path

    def test_the_parts_together(self):
        r, path = self.make()
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(path) as fh:
            got = json.load(fh)
        self.assertEqual((got["commit"], len(got["tests"])), ("abc", len(self.parts)))
        self.assertEqual([got["files"][i] for i in got["tests"]["t01_test.py"]], ["shared", "f01"])

    def test_none_of_a_run_that_lacks_a_part(self):
        for last, why in (({"opened": {}}, "no list from"), ({"cut": ["x_test.py"]}, "cut short"), ({"unbegun": 2}, "cut short")):
            r, path = self.make(**last)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(why, r.stderr)
            self.assertFalse(os.path.exists(path))


if __name__ == "__main__":
    unittest.main()
