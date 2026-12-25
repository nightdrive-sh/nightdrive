"""That the Hub's rules switch nothing late or twice (runner.py, #5735): Home Assistant back after a while with its
entities unavailable, missing or changed meanwhile, a house that answers slowly, a notification nobody got.

    .github/ci/check.py --test config/hub/rules/runner_doubt_test.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from runnercase import DOOR, LIGHT, NOTIFY, House, RunnerCase, T, runner  # noqa: E402

SUN = {"topic": T, "key": "sun.sun", "field": "state", "op": "eq", "value": "below_horizon"}
CLOCK = {"on": "clock", "at": "22:00"}


class Slow(House):
    """Each device takes 37 s, as one that doesn't answer."""
    test = None

    def act(self, a):
        super().act(a)
        self.test.now += 37


class DoubtTest(RunnerCase):
    def away(self, r, seconds):
        r.lose()
        self.now += seconds

    def test_a_change_in_a_long_loss(self):
        """Home Assistant starts with the entity unavailable, or without it, and only then tells how it is."""
        for first in ([("binary_sensor.door", "unavailable", None, None)], []):
            home = House()
            r = self.runner({"on": T, "if": DOOR, "do": [LIGHT]}, home=home)
            self.came(r, "off")
            self.away(r, 3600)
            r.came(first)
            self.at(r, 20)
            self.came(r, "on", since=self.now - 1800)
            self.at(r, 1)
            self.assertEqual([], home.done, first)
            self.came(r, "off")
            self.came(r, "on")
            self.assertEqual(["on"], home.done, "from here on as always")

    def test_a_change_in_a_short_loss(self):
        home = House()
        r = self.runner({"on": T, "if": DOOR, "do": [LIGHT]}, home=home)
        self.came(r, "off")
        self.away(r, 30)
        self.came(r, "unavailable")
        self.at(r, 20)
        self.came(r, "on")
        self.assertEqual(["on"], home.done)

    def test_a_finished_count_stays_finished(self):
        home = House()
        r = self.runner({"on": T, "if": DOOR, "for": 600, "do": [LIGHT]}, home=home)
        self.came(r, "off")
        self.came(r, "on")
        self.at(r, 601)
        for gone in (30, 300, 7200):
            self.away(r, gone)
            self.came(r, "unavailable")
            self.at(r, 20)
            self.came(r, "on", since=self.now)
            self.at(r, 601)
            self.assertEqual(["on"], home.done, "the door never moved")
        self.came(r, "off")
        self.came(r, "on")
        self.at(r, 601)
        self.assertEqual(["on", "on"], home.done)

    def test_a_finished_count_of_a_sensor(self):
        """Another value that still matches is no new stretch; one that doesn't ends it."""
        home = House()
        warm = [DOOR[0], {"field": "state", "op": "in", "value": ["26", "27"]}]
        r = self.runner({"on": T, "if": warm, "for": 600, "do": [LIGHT]}, home=home)
        self.came(r, "20")
        self.came(r, "26")
        self.at(r, 300)
        self.came(r, "27")
        self.at(r, 301)
        self.assertEqual(["on"], home.done, "counted over the change")
        self.away(r, 300)
        self.came(r, "unavailable")
        self.came(r, "26")
        self.at(r, 601)
        self.assertEqual(["on"], home.done)
        self.came(r, "unavailable")
        self.came(r, "20")
        self.came(r, "26")
        self.at(r, 601)
        self.assertEqual(["on", "on"], home.done)

    def test_a_finished_count_with_a_while(self):
        """Two entities that go and come one at a time."""
        home = House()
        r = self.runner({"on": T, "if": DOOR, "while": [SUN], "for": 600, "do": [LIGHT]}, home=home)

        def both(door, sun):
            for eid, state in (("binary_sensor.door", door), ("sun.sun", sun)):
                self.came(r, state, eid)
        both("off", "below_horizon")
        self.came(r, "on")
        self.at(r, 601)
        self.assertEqual(["on"], home.done)
        both("unavailable", "unavailable")
        both("on", "below_horizon")
        self.at(r, 601)
        self.assertEqual(["on"], home.done)
        both("unavailable", "unavailable")
        both("off", "below_horizon")
        self.came(r, "on")
        self.at(r, 601)
        self.assertEqual(["on", "on"], home.done)

    def test_a_break_nobody_saw(self):
        """Closed and opened again in a long loss: the count starts from then."""
        home = House()
        r = self.runner({"on": T, "if": DOOR, "for": 3600, "do": [LIGHT]}, home=home)
        self.came(r, "off")
        self.came(r, "on")
        self.away(r, 1800)
        self.came(r, "on", since=self.now - 5)
        self.at(r, 1801)
        self.assertEqual([], home.done)
        self.at(r, 1795)
        self.assertEqual(["on"], home.done)

    def test_a_house_that_answers_slowly(self):
        home = Slow()
        home.test = self
        r = self.runner(*[dict(CLOCK, do=[LIGHT], label="L%d" % i) for i in range(8)], home=home)
        self.at(r, 60)
        self.assertEqual(4, len(home.done), "at 0, 37, 74 and 111 s")
        self.assertEqual(["A rule failed: L%d" % i for i in range(4, 8)], self.titles())
        self.assertEqual({runner.TOO_LATE}, {d["body"] for _, d in self.relay.sent})
        home.done.clear()
        r = self.runner(dict(CLOCK, do=[LIGHT] * 6), home=home)
        self.at(r, 60)
        self.assertEqual((4, 1), (len(home.done), len(self.relay.sent)), "one rule's actions too")

    def test_a_condition_waits_for_the_connection(self):
        home = House()
        r = self.runner(dict(CLOCK, do=[LIGHT], **{"while": [SUN]}), home=home)
        self.at(r, 61)
        self.came(r, "below_horizon", "sun.sun")
        self.at(r, 1)
        self.assertEqual((["on"], []), (home.done, self.titles()))

    def test_no_phone(self):
        r = self.runner(dict(CLOCK, do=[NOTIFY]))
        del self.files["push/a.json"]
        r.load(self.files)
        self.at(r, 61)
        self.assertEqual(runner.NO_PHONE, self.wrote["ran/a/r0.json"]["error"])

    def test_a_relay_away_for_an_hour(self):
        r = self.runner(dict(CLOCK, do=[NOTIFY]), dict(CLOCK, do=[NOTIFY]))
        self.relay.code = 500
        self.at(r, 60)
        self.assertNotIn("error", self.wrote["ran/a/r0.json"])
        sent = len(self.relay.sent)
        self.at(r, 61)
        self.assertEqual(sent + 1, len(self.relay.sent), "one that doesn't go holds no other up")
        for _ in range(4):
            self.at(r, 3600)
        self.assertEqual([runner.NOT_SENT] * 2, [self.wrote["ran/a/r%d.json" % i]["error"] for i in (0, 1)])
        self.assertEqual([], r.unsent)

    def test_a_once_rule_the_hub_hasnt_heard_of(self):
        """It ran with the Hub away, whose rules then stopped (shelf.LEFT): it doesn't run again as they come back."""
        r = self.runner(dict(CLOCK, do=[NOTIFY], once=True))
        self.offline = True
        self.at(r, 61)
        r.load({})
        r.load(self.files)
        self.assertEqual({}, r.rules)

    def test_the_day(self):
        r = self.runner(dict(CLOCK, do=[{"type": "notify", "title": "{day} {at}"}]))
        self.at(r, 61)
        self.assertEqual(["fri 22:00"], self.titles())


if __name__ == "__main__":
    unittest.main()
