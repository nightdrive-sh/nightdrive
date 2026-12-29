"""verify's tests by what they open (#6212): the nearest run, the rest are left to CI, and a list that is missing, broken
or old takes nothing away."""
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_opened  # noqa: E402

DAY = 24 * 3600


def listed(tests, time=0):
    files = sorted({f for got in tests.values() for f in got})
    return {"commit": "c", "time": time, "files": files, "tests": {t: [files.index(f) for f in got] for t, got in tests.items()}}


class Pick(unittest.TestCase):
    def pick(self, tests, *files, named=(), known=None, most=40):
        with mock.patch.object(verify_opened, "MOST", most):
            return verify_opened.pick(listed(tests), files, known or list(tests), named)

    def test_the_one_that_opens_the_fewest_files_first(self):
        # As alert_test among the kit's app.sh's (#6196)
        tests = {"window_test.py": ["app.sh", "a", "b", "c"], "alert_test.py": ["app.sh", "a"], "other_test.py": ["a"]}
        self.assertEqual(self.pick(tests, "app.sh"), (["alert_test.py", "window_test.py"], []))
        self.assertEqual(self.pick(tests, "app.sh", most=1), (["alert_test.py"], ["window_test.py"]))

    def test_the_changed_files_take_turns(self):
        # As sessions_kept_test, one of the few that open Tasks' Reads.qml, beside a file that many small ones open (#6050)
        tests = {f"small{i}_test.py": ["wire.py"] for i in range(9)}
        tests["kept_test.py"] = ["Reads.qml", "a", "b", "c"]
        run, left = self.pick(tests, "wire.py", "Reads.qml", most=2)
        self.assertEqual(run, ["kept_test.py", "small0_test.py"])
        self.assertEqual(len(left), 8)

    def test_the_parts_of_the_repo_take_turns(self):
        """Photos' many cloud tests, each nearer to app.sh than Logs' alert_test, left it without a place"""
        tests = {f"photos/{i}_test.py": ["app.sh"] for i in range(9)}
        tests["logs/alert_test.py"] = ["app.sh", "a"]
        run, _ = self.pick(tests, "app.sh", most=5)
        self.assertEqual(run, [*(f"photos/{i}_test.py" for i in range(4)), "logs/alert_test.py"])

    def test_not_one_that_runs_anyway_or_is_gone(self):
        tests = {"a_test.py": ["x"], "b_test.py": ["x"], "gone_test.py": ["x"]}
        self.assertEqual(self.pick(tests, "x", named=["a_test.py"], known=["a_test.py", "b_test.py"]), (["b_test.py"], []))

    def test_no_list_or_a_file_it_lacks(self):
        self.assertEqual(verify_opened.pick(None, ["x"], ["a_test.py"], []), ([], []))
        self.assertEqual(self.pick({"a_test.py": ["x"]}, "new.py"), ([], []))


class Said(unittest.TestCase):
    def test_what_is_left_to_ci(self):
        line, = verify_opened.said(listed({}), ["r"], ["p/a/1", "p/a/2", "p/b/1"], os.path.dirname, now=DAY)
        self.assertIn("the 1 nearest run, 3 left to CI: p/a 2, p/b 1", line)

    def test_a_missing_and_an_old_list(self):
        self.assertIn("no list", verify_opened.said(None, [], [], None)[0])
        self.assertEqual(verify_opened.said(listed({}), [], [], None, now=20 * DAY), [])
        self.assertIn("22 days old", verify_opened.said(listed({}), [], [], None, now=22 * DAY)[0])


class Load(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = os.path.join(tmp.name, "ci-opened")
        p = mock.patch.object(verify_opened, "CACHE", self.cache)
        p.start()
        self.addCleanup(p.stop)
        self.asked = []
        self.artifacts = []
        self.data = json.dumps(listed({"a_test.py": ["x"]})).encode()

    def artifact(self, number, created, repo=1, expired=False):
        self.artifacts.append({"id": number, "created_at": created, "expired": expired,
                               "workflow_run": {"repository_id": 1, "head_repository_id": repo}})

    def gh(self, _root, path):
        self.asked.append(path)
        if not path.endswith("/zip"):
            return json.dumps({"artifacts": self.artifacts}).encode()
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("opened.json", self.data)
        return out.getvalue()

    def load(self, gh=None, later=0):
        import time
        with mock.patch.object(verify_opened, "gh", gh or self.gh):
            return verify_opened.load("/r", now=time.time() + later)

    def test_the_latest_of_our_own(self):
        self.artifact(1, "2026-12-01")
        self.artifact(2, "2026-12-08")
        self.artifact(3, "2026-12-09", repo=7)      # a fork's pull request
        self.artifact(4, "2026-12-10", expired=True)
        self.assertEqual(self.load()["files"], ["x"])
        self.assertTrue(self.asked[-1].endswith("artifacts/2/zip"), self.asked)

    def test_asked_once_a_day_and_fetched_once(self):
        self.artifact(1, "2026-12-01")
        self.load()
        self.assertEqual(len(self.asked), 2)
        self.assertEqual(self.load()["files"], ["x"])
        self.assertEqual(len(self.asked), 2)
        self.load(later=2 * DAY)
        self.assertEqual(len(self.asked), 3)        # looked, the same one still

    def test_no_answer_keeps_what_there_is(self):
        self.assertIsNone(self.load(gh=lambda *_: None))
        self.artifact(1, "2026-12-01")
        self.load(later=2 * DAY)
        for answer in (None, b"", b"[]", b"<html>", b'{"artifacts": [{}]}'):
            os.utime(os.path.join(self.cache, "artifact"), (0, 0))
            self.assertEqual(self.load(gh=lambda *_, a=answer: a)["files"], ["x"], answer)

    def test_a_list_lost_here_is_fetched_again(self):
        self.artifact(1, "2026-12-01")
        self.load()
        for damage in (os.unlink, lambda p: open(p, "w").close()):
            damage(os.path.join(self.cache, "opened.json"))
            self.assertIsNone(self.load())
            self.assertEqual(self.load(later=2 * DAY)["files"], ["x"])
            os.utime(os.path.join(self.cache, "artifact"))

    def test_a_broken_list_isnt_taken(self):
        self.artifact(1, "2026-12-01")
        self.load()
        self.artifact(2, "2026-12-08")
        for data in (b"{", b"[]", b"{}", b'{"time": 1, "files": [], "tests": {"a_test.py": [3]}}', b'{"time": 1, "files": [], "tests": {"a": 3}}'):
            self.data = data
            os.utime(os.path.join(self.cache, "artifact"), (0, 0))
            self.assertEqual(self.load()["files"], ["x"], data)


if __name__ == "__main__":
    unittest.main()
