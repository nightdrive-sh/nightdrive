"""The Hub's rules without Home Assistant (server.py's runner.py) and what runner.py does with states, with no network:
a time and a notification beside the reminders, in the rule's own zone, a while after a restart, a phone that couldn't be
reached; a `for` over Home Assistant's restart and over its absence; the Hub away as a rule runs; a rule firing too often.

    .github/ci/check.py --test config/hub/rules/runner_test.py
"""
import datetime
import os
import sys
import unittest
import zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rulescase import Relay, server  # noqa: E402  first: it puts phones.py on the path
import runner  # noqa: E402

T = "home_assistant.state"
PHONE = {"key": "PEM", "subs": {"phone": {"endpoint": "https://notify.nightdrive.sh/a", "at": 1}}}
DOOR = [{"field": "entity", "op": "eq", "value": "binary_sensor.door"}, {"field": "state", "op": "eq", "value": "on"}]
NOTIFY = {"type": "notify", "title": "Door {state}"}
LIGHT = {"type": "tool", "tool": "home_assistant_set", "args": {"entity": "light.hall", "state": "on"}}


def ts(*a, zone="Europe/Helsinki"):
    return datetime.datetime(*a, tzinfo=zoneinfo.ZoneInfo(zone)).timestamp()


class House:
    def __init__(self):
        self.done = []

    def act(self, a):
        self.done.append(a["args"]["state"])


class RunnerTest(unittest.TestCase):
    def runner(self, *rules, home=None, now=None, ran=None):
        self.now, self.wrote, self.relay = now or ts(2026, 12, 25, 21, 59), {}, Relay()
        self.offline = False

        def write(path, data):
            if self.offline:
                raise server.hubclient.Offline("no Hub")
            self.wrote[path] = data
        r = runner.Runner(write, self.relay, home, lambda: self.now)
        r.pushes.key = lambda pem: pem
        self.files = {"push/a.json": PHONE, **(ran or {})}
        for i, rule in enumerate(rules):
            self.files["rules/a/r%d.json" % i] = {"id": "r%d" % i, "hub": True, "created": 1, "zone": "Europe/Helsinki",
                                                  **rule}
        r.load(self.files)
        return r

    def at(self, r, seconds):
        self.now += seconds
        r.tick()

    def titles(self):
        return [d["title"] for _, d in self.relay.sent]

    def test_a_time_in_the_rules_zone(self):
        rule = {"on": "clock", "at": "22:00", "do": [{"type": "notify", "title": "Bed"}]}
        r = self.runner(rule, dict(rule, zone="Europe/London", do=[{"type": "notify", "title": "Tea"}]),
                        dict(rule, days=["sat"], do=[{"type": "notify", "title": "Saturday"}]))
        self.at(r, 30)
        self.assertEqual([], self.titles())
        self.at(r, 31)
        self.assertEqual(["Bed"], self.titles())
        self.assertEqual({"id": "r0", "at": ts(2026, 12, 25, 22, 0)}, self.wrote["ran/a/r0.json"])
        self.at(r, 2 * 3600)
        self.assertEqual(["Bed", "Tea"], self.titles())

    def test_started_as_the_time_passes(self):
        rule = {"on": "clock", "at": "22:00", "do": [{"type": "notify", "title": "Bed"}]}
        late = ts(2026, 12, 25, 22, 1)
        r = self.runner(rule, now=late)
        self.at(r, 0)
        self.assertEqual(["Bed"], self.titles())
        for more in ({"now": late, "ran": {"ran/a/r0.json": {"id": "r0", "at": ts(2026, 12, 25, 22, 0)}}},
                     {"now": late + 120}):
            r = self.runner(rule, **more)
            self.at(r, 0)
            self.assertEqual([], self.titles(), more)
        r = self.runner(dict(rule, created=late - 10), now=late)
        self.at(r, 0)
        self.assertEqual([], self.titles(), "made after its time today")
        r = self.runner(now=late)
        r.load({**self.files, "rules/a/r0.json": dict(rule, id="r0", hub=True, zone="Europe/Helsinki")})
        self.at(r, 0)
        self.assertEqual([], self.titles(), "moved to the Hub after its time today")

    def test_the_hub_and_the_phone_away(self):
        r = self.runner({"on": "clock", "at": "22:00", "do": [{"type": "notify", "title": "Bed"}]})
        self.offline, self.relay.code = True, 500
        self.at(r, 61)
        self.assertEqual({}, self.wrote)
        self.offline, self.relay.code = False, 201
        self.assertLessEqual(r.next_in(), 60)
        self.at(r, 61)
        self.assertEqual(["Bed", "Bed"], self.titles(), "tried again, once it went no more")
        self.assertIn("ran/a/r0.json", self.wrote)
        self.at(r, 600)
        self.assertEqual(2, len(self.relay.sent))

    def test_whose_rule_it_is(self):
        """Without Home Assistant here, a rule that needs it isn't this service's; nor one whose file says no hub."""
        clock = {"on": "clock", "at": "22:00"}
        r = self.runner(dict(clock, do=[LIGHT]), dict(clock, do=[NOTIFY], hub=False), dict(clock, do=[NOTIFY], id="x"))
        self.assertEqual({}, r.rules)
        self.assertEqual({}, self.runner(dict(clock, do=[NOTIFY]), home=House()).rules)
        self.assertEqual(["ran/a/r1.json"], runner.stale({"rules/a/r0.json": {}, "ran/a/r0.json": {}, "ran/a/r1.json": {}}))

    def came(self, r, state, eid="binary_sensor.door", since=None):
        r.came([(eid, state, "Door", since)])

    def test_for(self):
        home = House()
        r = self.runner({"on": T, "if": DOOR, "for": 600, "do": [LIGHT, NOTIFY]}, home=home)
        self.came(r, "off")
        self.came(r, "on")
        self.at(r, 300)
        for s in ("unavailable", "on"):     # Home Assistant started again: the count goes on
            self.came(r, s)
        self.at(r, 301)
        self.assertEqual((["on"], ["Door on"]), (home.done, self.titles()))
        for s in ("unavailable", "on"):
            self.came(r, s)
        self.at(r, 700)
        self.assertEqual(["on"], home.done, "once a stretch")
        self.came(r, "off")
        self.came(r, "on")
        self.at(r, 601)
        self.assertEqual(["on", "on"], home.done)

    def test_for_with_home_assistant_away(self):
        home = House()
        r = self.runner({"on": T, "if": DOOR, "for": 600, "do": [LIGHT]}, {"on": T, "if": DOOR, "for": 600, "do": [NOTIFY]},
                        home=home)
        self.came(r, "off")
        self.came(r, "on")
        r.lose()
        self.at(r, 3600)
        self.assertEqual([], self.titles(), "whether it still holds isn't known")
        self.came(r, "on")
        self.at(r, 1)
        self.assertEqual([], home.done, "a light doesn't come on late")
        self.assertEqual(["A rule failed: home_assistant.state", "Door on"], sorted(self.titles()))

    def test_unavailable_may_be_waited_for(self):
        r = self.runner({"on": T, "if": [DOOR[0], {"field": "state", "op": "eq", "value": "unavailable"}], "do": [NOTIFY]},
                        home=House())
        self.came(r, "on")
        self.came(r, "unavailable")
        self.assertEqual(["Door unavailable"], self.titles())

    def test_a_while_nobody_can_answer(self):
        r = self.runner({"on": "clock", "at": "22:00", "do": [LIGHT], "while": [
            {"topic": T, "key": "sun.sun", "field": "state", "op": "eq", "value": "below_horizon"}]}, home=House())
        self.at(r, 61)
        self.assertIn("couldn't be checked", self.relay.sent[0][1]["body"])

    def test_too_often(self):
        home = House()
        r = self.runner({"on": T, "if": DOOR, "do": [LIGHT]}, home=home)
        self.came(r, "off")
        for _ in range(30):
            self.came(r, "on")
            self.came(r, "off")
        self.assertEqual(runner.rules_rate.RULE_BURST, len(home.done))

    def test_a_fault_doesnt_end_it(self):
        r = self.runner()
        turns = []

        def turn():
            turns.append(1)
            if len(turns) == 1:
                raise RuntimeError("odd")
            raise KeyboardInterrupt
        runner.FAULT = 0
        self.assertRaises(KeyboardInterrupt, r.run, turn)
        self.assertEqual(2, len(turns))


if __name__ == "__main__":
    unittest.main()
