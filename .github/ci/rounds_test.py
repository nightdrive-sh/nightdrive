"""rounds.py: a test that fails now and then is seen to, one that hangs doesn't take the others' time, and the limit ends
the rounds without calling what it cut a failure (#6213)."""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rounds  # noqa: E402
import tests  # noqa: E402

TEST = "import unittest\nclass T(unittest.TestCase):\n    def test_it(self):\n        {}\nunittest.main()\n"
# Fails on its second run: the count is in the repo's folder, which this test may write as both are in one guard
SECOND = "p = {!r}; open(p, 'a').write('x'); self.assertNotEqual(len(open(p).read()), 2, 'the reason')"


class Rounds(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="rounds-test-")
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def run_these(self, n, limit=50, **bodies):
        for name, body in bodies.items():
            with open(os.path.join(self.root, name), "w") as fh:
                fh.write(TEST.format(body))
        self.said = []
        return rounds.run(self.root, list(bodies), n, 2, limit, self.said.append)

    def test_one_that_fails_once(self):
        got = self.run_these(4, bad=SECOND.format(os.path.join(self.root, "count")), good="pass")
        self.assertEqual({f: (g["ran"], g["failed"]) for f, g in got.items()}, {"bad": (4, 1), "good": (4, 0)})
        self.assertIn("the reason", got["bad"]["output"])
        self.assertEqual(got["good"]["output"], "")
        self.assertEqual(len(self.said), 8)

    def test_skipped_tests_and_why(self):
        got = self.run_these(2, some="self.skipTest('needs Chromium')", good="pass")
        self.assertEqual({f: (g["ran"], g["skipped"], g["reasons"]) for f, g in got.items()},
                         {"some": (2, 1, ["needs Chromium"]), "good": (2, 0, [])})

    def test_a_hung_one_isnt_run_again(self):
        with mock.patch.object(tests, "limit_of", lambda f: 1):
            got = self.run_these(6, hung="__import__('time').sleep(60)")
        self.assertEqual((got["hung"]["ran"], got["hung"]["failed"]), (1, 1))
        self.assertIn("timed out after 1 s", got["hung"]["output"])

    def test_the_heavy_ones_come_last_and_alone(self):
        ran = []

        def one(root, f, running):
            ran.append(f"{f} begins")
            __import__("time").sleep(0.1)
            ran.append(f"{f} ends")
            return f, True, 0.1, "", 0, ""
        with mock.patch.object(tests, "run_one", one):
            rounds.run(self.root, ["x/appkeys_test.py", "y/appkeys_test.py", "a_test.py", "b_test.py"], 2, 4, 50, lambda _: None)
        heavy = [i for i, line in enumerate(ran) if "appkeys" in line]
        self.assertEqual(heavy, list(range(8, 16)))
        for i in heavy[::2]:
            self.assertEqual(ran[i].split()[0], ran[i + 1].split()[0])

    def test_the_limit(self):
        got = self.run_these(3, limit=2, slow="__import__('time').sleep(60)", good="pass")
        self.assertEqual((got["slow"]["ran"], got["slow"]["failed"]), (0, 0))
        self.assertEqual((got["good"]["ran"], got["good"]["failed"]), (3, 0))


if __name__ == "__main__":
    unittest.main()
