"""webreturn_test.py at an iPad's widths (#6129): upright, where Tasks has its sidebar beside the list and what is open
in Notes, Inbox and the others is over theirs, and on its side, where the two stand beside one another with one step in
the history.

    .github/ci/check.py --test config/companion/lib/webreturnipad_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webreturn_drive as base  # noqa: E402


class IpadTest(base.Return):
    def test_tasks(self):
        self.same(820, 500, ("home", "session", "tasks", "task", "thread", "pm", "todaytask"))

    def test_views(self):
        self.same(820, 500, ("inbox", "notes", "writing", "deck", "podcasts", "reader", "recorder", "today", "ask"))

    def test_across(self):
        self.same(1180, 460, ("inbox", "notes", "reader", "recorder", "task", "pm"))


if __name__ == "__main__":
    unittest.main()
