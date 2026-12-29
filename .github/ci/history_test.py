"""history.py's figures from made-up logs: a second try's result apart from the first's, and what the same code did elsewhere
(#6211). Nothing here asks GitHub.

Run through .github/ci/check.py --test .github/ci/history_test.py."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import history  # noqa: E402


def tried(run, sha, first, second=None, number=1):
    return history.Attempt(run, number, sha, "2026-12-29T00:00:00Z", first, second or {})


def same(wanted):
    return {k: k[1] for k in wanted}   # no test's own file ever changed


class History(unittest.TestCase):
    def test_the_log_has_both_tries(self):
        first, second = history.results(["2026-12-29T00:00:00Z test: FAIL a_test.py (4 tests, 1.0 s)", "test: ok   b_test.py (1 tests, 2.0 s)",
                                         "test: again ok   a_test.py (4 tests, 1.0 s)", "test: 2 of 2 files passed"])
        self.assertEqual((first, second), ({"a_test.py": False, "b_test.py": True}, {"a_test.py": True}))

    def test_the_same_commit_passed_in_its_second_try_or_another_attempt(self):
        rows = history.tally([tried(1, "s", {"a": False, "b": False}, {"a": True}), tried(1, "s", {"b": True}, number=2)], same)
        self.assertEqual([(r["file"], r["failed"], r["tries"], r["same_code"]) for r in rows], [("a", 1, 1, 1), ("b", 1, 2, 1)])

    def test_the_run_beside_is_a_hint_only_with_the_same_test(self):
        tries = [tried(1, "s", {"a": True}), tried(2, "t", {"a": False}), tried(3, "u", {"a": False})]
        self.assertEqual([(r["same_code"], r["same_test"]) for r in history.tally(tries, same)], [(0, 1)])
        self.assertEqual(history.tally(tries, lambda wanted: {k: k[0] for k in wanted})[0]["same_test"], 0)
        self.assertEqual(history.tally(tries, lambda wanted: {})[0]["same_test"], 0)

    def test_many_at_once_have_one_cause(self):
        self.assertTrue(history.common(tried(1, "s", dict.fromkeys(map(str, range(11)), False))))
        self.assertFalse(history.common(tried(1, "s", dict.fromkeys(map(str, range(10)), False))))


if __name__ == "__main__":
    unittest.main()
