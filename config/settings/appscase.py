"""What the tests of Settings' Apps page share (apps_test.py, apps_login_test.py, #5875): its window with one of the page's
rows opened."""
import unittest

from moved_test import Window


def names(s):
    return [r["text"].split(" | ")[0] for r in s["rows"]]


class Apps(unittest.TestCase):
    def open(self, row, count, w=None):
        w = w or Window(self)
        w.go("apps", row)
        w.app.press("Return")
        s = w.app.until(lambda s: len(s["rows"]) >= count)
        self.assertGreaterEqual(len(s["rows"]), count, s)
        return w, s

    def comes(self, w, test):
        """The state once test holds: a list and the text by it may come one after the other, and seconds apart on a slow
        machine (#6018)."""
        s = w.app.until(test)
        self.assertTrue(s and test(s), s and (names(s), s["texts"]))
        return s
