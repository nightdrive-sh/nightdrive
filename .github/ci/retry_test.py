"""A failed file's second try (#6211): what passes then is unsteady and named, and only a test the push brought or changed,
or one with no second result, keeps the run red for it.

Run through .github/ci/check.py --test .github/ci/retry_test.py."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shares  # noqa: E402
import tests  # noqa: E402
from tests_test import FAIL, OK, SLOW, Repo  # noqa: E402


class Retry(Repo):
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory(prefix="retry-test-")   # outside the repo, which the guard has read only
        self.addCleanup(tmp.cleanup)
        self.mark = os.path.join(tmp.name, "mark")

    def once(self):
        """Fails the first time, passes the second. Its mark goes where the guard lets a test write, seen by both tries"""
        return OK.replace("pass", f"p = {self.mark!r}; import os; seen = os.path.exists(p); open(p, 'w').close(); "
                                  "self.assertTrue(seen, 'the first reason')")

    def tried(self, args="retry=True, since=[]", setup=""):
        code = (f"{setup}\nimport json\nreport = {{}}\nn = tests.run({self.root!r}, jobs=2, report=report, {args})\n"
                "print('REPORT ' + json.dumps(report))\nsys.exit(n)")
        p = self.python(code)
        out = p.communicate(timeout=50)[0]
        return p.returncode, out, json.loads(out.rpartition("REPORT ")[2])

    def commit(self):
        git = ["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        return subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()

    def test_one_that_passes_then_is_unsteady_and_green(self):
        self.files(a=self.once(), b=OK)
        sha = self.commit()
        code, out, report = self.tried(f"retry=True, since=[{sha!r}]")
        self.assertEqual(code, 0, out)
        self.assertIn("test: FAIL a_test.py", out)
        self.assertIn("test: again ok   a_test.py", out)
        self.assertIn("then passed by itself (the output is at its FAIL line above):\n  a_test.py\n", out)
        self.assertEqual(report["failed"], [])
        self.assertEqual([(u["file"], u["changed"]) for u in report["unsteady"]], [("a_test.py", False)])
        self.assertIn("the first reason", report["unsteady"][0]["output"])

    def test_one_that_fails_twice_is_red(self):
        self.files(a=FAIL, b=OK)
        code, out, report = self.tried()
        self.assertEqual(code, 1, out)
        self.assertIn("test: again FAIL a_test.py", out)
        self.assertEqual([(f["file"], f["tries"]) for f in report["failed"]], [("a_test.py", 2)])

    def test_one_changed_in_the_push_stays_red(self):
        self.files(a=OK, b=OK)
        old = self.commit()
        self.files(a=self.once())
        self.commit()
        code, out, report = self.tried(f"retry=True, since=[{old!r}]")
        self.assertEqual(code, 1, out)
        self.assertIn("a_test.py: new or changed in this push", out)
        self.assertTrue(report["unsteady"][0]["changed"])

    def test_red_when_what_changed_is_not_known(self):
        self.files(a=self.once())
        self.commit()
        code, out, _ = self.tried(f"retry=True, since=[{'0' * 40!r}]")
        self.assertEqual(code, 1, out)
        self.assertIn("isn't known", out)

    def test_a_second_try_the_limit_ends_is_red(self):
        self.files(a=self.once().replace("seen = os", "os.path.exists(p) and __import__('time').sleep(60); seen = os"))
        code, out, report = self.tried("retry=True, since=[], limit=10")
        self.assertEqual(code, 1, out)
        self.assertIn("a_test.py (its second try was cut short)", out)
        self.assertEqual([(f["file"], f["tries"]) for f in report["failed"]], [("a_test.py", 1)])

    def test_no_second_try_after_a_run_cut_short(self):
        self.files(a=self.once(), b=SLOW)
        code, out, report = self.tried("retry=True, since=[], limit=8")
        self.assertEqual(code, 2, out)
        self.assertNotIn("again", out)
        self.assertEqual((report["cut"], report["failed"][0]["tries"]), (["b_test.py"], 1))

    def test_none_by_hand(self):
        self.files(a=self.once())
        code, out, _ = self.tried("retry=False")
        self.assertEqual(code, 1, out)

    def test_changed_since_the_nearest_run_not_the_first(self):
        self.files(a=OK)
        first = self.commit()
        self.files(b=OK)
        second = self.commit()
        self.files(c=OK)
        self.commit()
        self.assertEqual(tests.changed_since(self.root, [first, second]), {"c_test.py"})
        self.assertEqual(tests.changed_since(self.root, [first]), {"b_test.py", "c_test.py"})
        self.assertIsNone(tests.changed_since(self.root, []))

    def test_the_shares_times_are_of_the_first_try(self):
        self.assertEqual(shares.read(["test: FAIL a_test.py (1 tests, 9.0 s)", "test: again ok   a_test.py (1 tests, 2.0 s)"]),
                         {"a_test.py": 9.0})


if __name__ == "__main__":
    unittest.main()
