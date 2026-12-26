#!/usr/bin/env python3
"""The same place on a route more than once in Maps' window (#6015): there and back, one of the two moved or removed, and their
one mark on the map. Offscreen and without QtWebEngine, on stops_test.py's window."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stops_test  # noqa: E402
from stops_test import HERE, THERE, appkeys  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class RoundTrip(unittest.TestCase):
    open, route, found, card, by = (getattr(stops_test.Stops, n) for n in ("open", "route", "found", "card", "by"))

    def lats(self):
        """The places of the route asked for last, in their order"""
        return [p["lat"] for p in self.asked[-1][1]["locations"]]

    def back(self, app, parts=2):
        """Return to start, as its row in Add stop's menu does (addstop_test.py)"""
        app.call("maps", "back")
        return self.found(app, parts)

    def test_return_to_start(self):
        app = self.open()
        self.back(app)
        self.assertEqual(self.lats(), [HERE[0], THERE[0], HERE[0]])
        self.assertEqual(self.route(app)["marks"], ["A, C", "B"])
        self.assertIn("Returns to Testikatu 1", app.state()["texts"])
        app.call("maps", "back")
        self.assertEqual(self.route(app)["marks"], ["A, C", "B"], "it ends there already")
        app.press("ctrl+z")
        self.found(app)
        self.assertEqual(self.route(app)["marks"], ["A", "B"])

    def test_one_of_the_two_removed(self):
        app = self.open()
        self.by(app, ("Shop", 60.175, 24.93))
        self.back(app, 3)                               # A Shop B A
        self.assertEqual(self.route(app)["marks"], ["A, D", "B", "C"])
        app.press("Tab", "g", "g", "d")
        self.found(app, 2)
        self.assertEqual(self.lats(), [60.175, THERE[0], HERE[0]], "the start alone went, not the end at the same place")
        app.press("ctrl+z")
        self.found(app, 3)
        self.assertEqual(self.route(app)["marks"], ["A, D", "B", "C"])
        app.press("g", "g", "j", "j", "j", "d")
        self.found(app, 2)
        # Read from the disk, as it was asked for already: what is on the map tells
        self.assertEqual((self.route(app)["stops"], self.route(app)["marks"]), (["Shop"], ["A", "B", "C"]), "and the end alone")

    def test_what_was_between_the_two_removed(self):
        app = self.open()
        self.back(app)
        app.press("Tab", "g", "g", "j", "d")
        self.assertIn("Only Testikatu 1 would be left on the route", app.state()["texts"])
        self.assertEqual(self.route(app)["marks"], ["A, C", "B"])
        self.card(app, "Shop", 60.175, 24.93)
        app.press("n")
        self.found(app, 3)

    def test_moved(self):
        app = self.open()
        self.back(app)
        app.press("Tab", "g", "g", "alt+Down")
        self.assertEqual(self.route(app)["marks"], ["A, C", "B"], "beside itself or past its own end it stays")
        self.card(app, "Shop", 60.175, 24.93)
        app.press("n")                                  # A Shop B A, or A B Shop A
        self.found(app, 3)
        first = self.lats()
        self.assertEqual((first[0], first[3]), (HERE[0], HERE[0]))
        app.press("Tab", "g", "g", "alt+Down")
        self.found(app, 3)
        self.assertEqual(self.lats(), [first[1], HERE[0], first[2], HERE[0]], "the start alone went on")
        self.assertEqual(self.route(app)["marks"], ["A", "B, D", "C"])
        app.press("b")
        self.found(app, 3)
        self.assertEqual(self.lats(), [HERE[0], first[2], HERE[0], first[1]])

    def test_a_stop_at_the_start_again(self):
        app = self.open()
        self.by(app, ("Shop", 60.175, 24.93))
        self.card(app, "Start again", *HERE)
        app.press("n")
        self.found(app, 3)
        self.assertEqual(self.lats(), [HERE[0], 60.175, HERE[0], THERE[0]], "only where it isn't beside itself")
        app.press("ctrl+z")
        self.found(app, 2)
        self.assertEqual((self.route(app)["stops"], self.route(app)["marks"]), (["Shop"], ["A", "B", "C"]), "Undo takes the added one, not the start")

    def test_an_undo_after_the_end_was_given_another(self):
        app = self.open()
        self.back(app)
        app.press("Tab", "g", "g", "j", "j", "Return", *"60.172, 24.95", "Return")
        app.until(lambda s: not self.route(app)["picking"])
        self.found(app, 2)
        app.press("ctrl+z")
        r = self.route(app)
        self.assertEqual((r["from"], r["to"], r["marks"]), ("Testikatu 1", "60.17200, 24.95000", ["A", "B", "C"]), "the start stays")


if __name__ == "__main__":
    unittest.main()
