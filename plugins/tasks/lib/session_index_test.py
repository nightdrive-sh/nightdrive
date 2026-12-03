#!/usr/bin/env python3
"""The sessions' transcript index (#4381): `.github/ci/check.py --test plugins/tasks/lib/session_index_test.py`.
work.transcript() finds a session's .jsonl through one scandir per process instead of a glob per task: the same answer
as the glob (the first account's), a new session found once the index is older than FRESH, a moved one followed."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import session_index  # noqa: E402


def touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}\n")
    return str(path)


class SessionIndex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a, self.b = Path(self.tmp.name, ".claude"), Path(self.tmp.name, ".claude-work")
        self.confs = [str(self.a), str(self.b)]
        session_index._built = None

    def age(self):
        # The index as if built FRESH seconds ago, so a miss may build it again
        confs, at = session_index._built
        session_index._built = (confs, at - session_index.FRESH - 1)

    def test_finds_across_projects_and_accounts(self):
        one = touch(self.a / "projects/-home-x/s1.jsonl")
        two = touch(self.b / "projects/-home-y/s2.jsonl")
        touch(self.a / "projects/-home-x/s1/subagents/agent.jsonl")     # a session's own folder isn't a project
        self.assertEqual(session_index.find("s1", self.confs), one)
        self.assertEqual(session_index.find("s2", self.confs), two)
        self.assertEqual(session_index.find("agent", self.confs), "")

    def test_first_account_wins(self):
        first = touch(self.a / "projects/p/s.jsonl")
        touch(self.b / "projects/p/s.jsonl")
        self.assertEqual(session_index.find("s", self.confs), first)

    def test_missing_folders(self):
        self.assertEqual(session_index.find("s", self.confs), "")
        touch(self.a / "projects/stray.jsonl")      # a file where a project folder would be
        session_index._built = None
        self.assertEqual(session_index.find("stray", self.confs), "")

    def test_built_once_while_fresh(self):
        touch(self.a / "projects/p/old.jsonl")
        with mock.patch.object(session_index, "build", wraps=session_index.build) as build:
            for _ in range(50):
                session_index.find("old", self.confs)
                session_index.find("none", self.confs)
            self.assertEqual(build.call_count, 1)

    def test_new_session_found_once_stale(self):
        session_index.find("x", self.confs)
        new = touch(self.a / "projects/p/new.jsonl")
        self.assertEqual(session_index.find("new", self.confs), "")     # newer than a fresh index
        self.age()
        self.assertEqual(session_index.find("new", self.confs), new)

    def test_moved_session_followed(self):
        old = touch(self.a / "projects/p/s.jsonl")
        self.assertEqual(session_index.find("s", self.confs), old)
        Path(old).unlink()
        moved = touch(self.a / "projects/q/s.jsonl")
        self.age()
        self.assertEqual(session_index.find("s", self.confs), moved)

    def test_other_home_builds_its_own(self):
        touch(self.a / "projects/p/s.jsonl")
        self.assertTrue(session_index.find("s", self.confs))
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(session_index.find("s", [other]), "")

    def test_fresh_is_short(self):
        # Long-lived callers (the app's server) must see a run's new session soon
        self.assertLessEqual(session_index.FRESH, 5)


if __name__ == "__main__":
    unittest.main()
