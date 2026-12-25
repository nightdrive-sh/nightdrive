"""The Hub's rules started again, stopped, or held up (runner.py, #5735): a count that has fired doesn't fire again with
the service and Home Assistant both started anew, a condition whose entity is away is told, what is late by its own time
switches nothing but its notification still goes, and rules stopped with their Hub say so.

    .github/ci/check.py --test config/hub/rules/runner_again_test.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from runnercase import DOOR, LIGHT, NOTIFY, House, RunnerCase, T, runner  # noqa: E402
from runner_doubt_test import CLOCK, SUN, Slow  # noqa: E402

LONG = {"on": T, "if": DOOR, "for": 600, "do": [LIGHT]}


class AgainTest(RunnerCase):
    def restart(self, home, *rules):
        """A new service, with what the Hub has of the old one's notes."""
        return self.runner(*rules, home=home, now=self.now, ran=dict(self.wrote))

    def test_a_finished_count_over_a_restart(self):
        home = House()
        r = self.runner(LONG, home=home)
        self.came(r, "off")
        self.came(r, "on")
        self.at(r, 601)
        self.assertEqual(["binary_sensor.door"], self.wrote["ran/a/r0.json"]["holds"])
        r = self.restart(home, LONG)
        self.came(r, "unavailable")
        self.at(r, 20)
        self.assertEqual({}, self.wrote, "nothing new to note")
        self.wrote = {"ran/a/r0.json": self.files["ran/a/r0.json"]}
        self.came(r, "on", since=self.now)
        self.at(r, 601)
        self.assertEqual(["on"], home.done, "the door never moved")
        self.came(r, "off")
        self.at(r, 1)
        self.assertNotIn("holds", self.wrote["ran/a/r0.json"])
        self.came(r, "on")
        self.at(r, 601)
        self.assertEqual(["on", "on"], home.done)

    def test_a_finished_count_with_a_while_over_a_restart(self):
        home, rule = House(), dict(LONG, **{"while": [SUN]})
        r = self.runner(rule, home=home)
        self.came(r, "below_horizon", "sun.sun")
        self.came(r, "off")
        self.came(r, "on")
        self.at(r, 601)
        for later in (["sun.sun", "below_horizon", "binary_sensor.door", "on"],
                      ["binary_sensor.door", "on", "sun.sun", "below_horizon"]):
            r = self.restart(home, rule)
            r.came([(later[i], later[i + 1], None, self.now) for i in (0, 2)])
            self.at(r, 601)
            self.assertEqual(["on"], home.done, later)
            self.wrote = {"ran/a/r0.json": self.files["ran/a/r0.json"]}

    def test_a_condition_whose_entity_is_away(self):
        rule = dict(CLOCK, do=[LIGHT], **{"while": [SUN]})
        for rows, said in (([], "isn't there"), ([("sun.sun", "unavailable", None, None)], "is unavailable")):
            home = House()
            r = self.runner(rule, home=home)
            r.came(rows)
            self.at(r, 61)
            self.assertEqual([], self.relay.sent)
            self.at(r, 121)
            self.assertIn("sun.sun " + said, self.relay.sent[0][1]["body"])
            r = self.runner(rule, home=home)
            r.came(rows)
            self.at(r, 61)
            self.came(r, "below_horizon", "sun.sun")
            self.at(r, 1)
            self.assertEqual((["on"], []), (home.done, self.titles()), "it came in time")
        gone = dict(rule, **{"while": [dict(SUN, value="unavailable")]})
        home = House()
        r = self.runner(gone, home=home)
        r.came([("sun.sun", "unavailable", None, None)])
        self.at(r, 61)
        self.assertEqual(["on"], home.done, "waited for as unavailable")

    def test_late_by_its_own_time(self):
        """Counted from when it became so, not from when it was noticed."""
        home = Slow()
        home.test = self
        r = self.runner(dict(LONG, do=[LIGHT] * 4 + [NOTIFY]), {"on": T, "if": DOOR, "do": [LIGHT]}, home=home)
        self.came(r, "off")
        self.came(r, "on", since=self.now - 300)
        self.assertEqual([], home.done, "told five minutes late")
        self.assertEqual(["A rule failed: " + T], self.titles())
        self.at(r, 600 + 115)
        self.assertEqual(1, len(home.done), "at 115 s and not at 152")
        self.assertEqual(["Door on", "A rule failed: " + T], self.titles()[1:], "its own text goes too")

    def test_a_loss_noticed_late(self):
        home = House()
        r = self.runner({"on": T, "if": DOOR, "do": [LIGHT]}, home=home)
        self.came(r, "off")
        r.lose(60)
        self.at(r, 70)
        self.came(r, "on")
        self.assertEqual([], home.done)

    def test_a_while_that_broke_unseen(self):
        home = House()
        r = self.runner(dict(LONG, **{"while": [SUN]}), home=home)
        self.came(r, "below_horizon", "sun.sun")
        self.came(r, "off")
        self.came(r, "on")
        r.lose()
        self.now += 500
        r.came([("binary_sensor.door", "on", None, None), ("sun.sun", "below_horizon", None, self.now - 5)])
        self.at(r, 200)
        self.assertEqual([], home.done)
        self.at(r, 400)
        self.assertEqual(["on"], home.done)

    def test_stopped_with_the_hub(self):
        r = self.runner(dict(CLOCK, do=[NOTIFY], label="Bed", once=True), dict(CLOCK, at="23:55", do=[NOTIFY], label="Late"))
        r.stop("It hasn't answered.")
        r.take_in()
        self.assertEqual((["The Hub's rules stopped"], {}), (self.titles(), r.rules))
        self.at(r, 7200)
        r.give(self.files)
        r.take_in()
        self.at(r, 0)
        self.assertEqual(["A rule failed: Bed", "Door"], self.titles()[1:],
                         "one too old to tell as itself, one a few minutes late")
        self.assertEqual({"r0", "r1"}, {self.wrote[p]["id"] for p in self.wrote})
        self.at(r, 24 * 3600)
        self.assertEqual(2, self.titles().count("Door"), "the once rule doesn't come a day late")
        r.stop("Again.")
        r.take_in()
        r.stop("And again.")
        r.take_in()
        self.assertEqual(2, self.titles().count("The Hub's rules stopped"), "once a stop")


if __name__ == "__main__":
    unittest.main()
