"""The page's own Reload comes back where it was pressed (#6129, web/returnto.js): each view with something open in it
and scrolled, at a phone's width (an iPad's: webreturnipad_test.py). The page looks the same after it, the words half
written too, and every step Back leads where it led without the reload; an ordinary reload after it brings the home.

    .github/ci/check.py --test config/companion/lib/webreturn_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webreturn_drive as base  # noqa: E402


class PhoneTest(base.Return):
    def test_tasks(self):
        self.same(390, 400, ("home", "sessions", "session", "tasks", "task", "thread", "pm", "todaytask"))

    def test_views(self):
        self.same(390, 400, ("inbox", "archive", "notes", "writing", "search", "deck", "podcasts", "reader"))

    def test_more(self):
        self.same(390, 400, ("recorder", "studio", "forge", "today", "ask", "maps"))


if __name__ == "__main__":
    unittest.main()
