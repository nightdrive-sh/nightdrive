"""The Hub's rules with Home Assistant out of reach (#5735; homecase.py says with what): a time that comes meanwhile is
told on the phone and never made up for late, a change found after a short loss counts and after a long one doesn't,
Home Assistant's own restart changes nothing, and a refused token or a long quiet is told once.

    .github/ci/check.py --test config/hub/rules/home_away_test.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from homecase import HomeCase, home, light  # noqa: E402


class AwayTest(HomeCase):
    def test_a_time_with_home_assistant_away(self):
        self.add("clock", "--at", self.at(2), *light(), "--label", "Evening")
        self.go()
        self.house.drop()
        self.go(3, lambda: self.relay.sent)
        self.assertEqual("A rule failed: Evening", self.told()[0][0])
        self.assertIn("doesn't answer", self.told()[0][1])
        self.assertEqual([3, 10], self.waits, "tried again within seconds, then given up")
        self.house.back()
        self.go(3600)
        self.assertEqual(([], 1), (self.house.calls, len(self.relay.sent)), "neither switched late nor told twice")

    def test_back_after_long(self):
        self.add("home_assistant.state", "--if", "entity eq binary_sensor.door", "--if", "state eq on", *light())
        self.go(until=lambda: self.home.home.known)
        self.house.drop()
        self.go(until=lambda: not self.home.home.conn)
        self.house.set("binary_sensor.door", "on")
        self.house.back()
        self.home.again = 0
        self.go(3600, lambda: self.home.home.known)
        self.go()
        self.assertEqual([], self.house.calls, "opened long ago, as far as is known")
        self.house.set("binary_sensor.door", "off")
        self.house.drop()
        self.go(until=lambda: not self.home.home.conn)
        self.house.set("binary_sensor.door", "on")
        self.house.back()
        self.home.again = 0
        self.go(20, lambda: self.house.calls)

    def test_a_restart_of_home_assistant_changes_nothing(self):
        self.add("home_assistant.state", "--if", "entity eq binary_sensor.door", "--if", "state eq on", *light())
        self.house.set("binary_sensor.door", "on")
        self.go(until=lambda: self.home.home.known)
        for s in ("unavailable", "unknown", "on"):
            self.house.set("binary_sensor.door", s)
        self.go()
        self.assertEqual([], self.house.calls)

    def test_a_refused_token_is_told_once(self):
        self.add("home_assistant.state", "--if", "entity eq binary_sensor.door", *light())
        self.home = self.start(token="wrong")
        self.go(until=lambda: self.relay.sent)
        self.home.again = 0
        self.go(5)
        self.assertEqual(1, len(self.relay.sent))
        self.assertIn("token", self.told()[0][1])
        self.assertNotIn("wrong", self.told()[0][1])

    def test_quiet_for_long_is_told_once(self):
        self.add("home_assistant.state", "--if", "entity eq binary_sensor.door", *light())
        self.house.drop()
        self.go()
        self.assertEqual([], self.relay.sent)
        self.home.away -= home.QUIET
        for _ in range(2):
            self.home.again = 0
            self.go()
        self.assertEqual(["The Hub's rules don't get Home Assistant"], [t for t, _ in self.told()])


if __name__ == "__main__":
    unittest.main()
