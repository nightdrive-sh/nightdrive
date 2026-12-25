"""The Hub's rules that need Home Assistant (home.py, ha.py, runner.py; #5735), whole: a computer makes a rule with its
real commands, syncs it to the Hub in memory and is off from then on; the service runs it against a made-up Home
Assistant (fakehome.py) and a relay that notes what it is sent. By a time and by a state, a device switched and the
phone told; the computer's bus leaves the rule alone; a lock's opening, a script and a command refused, on the computer
and, from a file put on the Hub by hand, there too (home_away_test.py: Home
Assistant out of reach).

    .github/ci/check.py --test config/hub/rules/home_test.py
"""
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from homecase import REPO, HomeCase, light  # noqa: E402


class RunTest(HomeCase):
    def test_by_a_time(self):
        at = self.at(2)
        r = self.add("clock", "--at", at, *light(), "--notify", "Hall on", "--body", "at {at}", "--label", "Evening")
        self.go()
        self.assertEqual([], self.house.calls)
        self.assertEqual(set(), self.house.asked, "no state asked for: no connection held")
        self.go(2, lambda: self.relay.sent)
        self.assertEqual([("light.turn_on", {"entity_id": "light.hall"})], self.house.calls)
        self.assertEqual([("Hall on", "at " + at)], self.told())
        self.go(30)
        self.home = self.start()        # started again within the time it may be late: noted on the Hub as run
        self.go(5)
        self.assertEqual(1, len(self.house.calls))
        self.a.only()
        self.assertEqual(int(self.now) // 60, self.rules("list", "--json")["rules"][0]["on_hub"]["at"] // 60)
        self.go(24 * 3600 - 37)
        self.go(2, lambda: len(self.house.calls) == 2)
        self.assertEqual("Evening", r["label"])

    def test_by_a_state(self):
        self.add("home_assistant.state", "--if", "entity eq binary_sensor.door", "--if", "state eq on", "--while",
                 "home_assistant.state@sun.sun state eq below_horizon", *light(), "--notify", "{name} opened")
        self.go(until=lambda: self.home.home.known)
        self.assertEqual({"binary_sensor.door", "sun.sun"}, self.house.asked, "only the named ones")
        self.house.set("binary_sensor.door", "on")
        self.go()
        self.assertEqual([], self.house.calls, "the sun is up")
        self.house.set("sun.sun", "below_horizon")
        self.house.set("binary_sensor.door", "off")
        self.house.set("binary_sensor.door", "on")
        self.go(until=lambda: self.relay.sent)
        self.assertEqual([("light.turn_on", {"entity_id": "light.hall"})], self.house.calls)
        self.assertEqual([("Front door opened", "")], self.told())

    def test_once_leaves_the_computer(self):
        r = self.add("home_assistant.state", "--if", "entity eq binary_sensor.door", "--notify", "Moved", "--once")
        self.go(until=lambda: self.home.home.known)
        for s in ("on", "off"):
            self.house.set("binary_sensor.door", s)
        self.go(until=lambda: self.relay.sent)
        self.go()
        self.assertEqual(1, len(self.relay.sent))
        self.a.only()
        self.assertEqual([], self.rules("list", "--json")["rules"])
        self.a.only()
        self.rounds()
        self.assertEqual([], self.on_hub("rules") + self.on_hub("ran"), "nothing of %s left" % r["id"])

    def test_the_computer_leaves_it_alone(self):
        r = self.add("home_assistant.state", "--if", "entity eq binary_sensor.door", *light())
        script = ("import sys; sys.path[:0] = [%r, %r]; import rules_engine, watched\n"
                  "e = rules_engine.Engine(lambda m: None, lambda t, k='': None, print)\n"
                  "m = {'t': 'home_assistant.state', 'kind': 'event', 'data': {'entity': 'binary_sensor.door'}}\n"
                  "e.start = lambda *a: None\n"
                  "print(len(e.rules), len(e.on_signal(m)), watched.entities(watched.read_rules()))" % (
                      os.path.join(REPO, "config/signals"), os.path.join(REPO, "plugins/home-assistant/lib")))

        def bus():
            return subprocess.run([sys.executable, "-I", "-c", script], env=self.a.env, capture_output=True, text=True,
                                  timeout=60).stdout.strip()
        self.assertEqual("1 0 ([], [])", bus())
        self.assertNotIn("hub", self.rules("hub", r["id"], "off", "--json"))
        self.assertEqual("1 1 (['binary_sensor.door'], [])", bus())
        self.a.only()
        self.assertEqual([], self.on_hub("rules"))

    def test_only_the_named_service(self):
        self.add("clock", "--at", self.at(2), *light())
        self.home = self.start("another")
        self.go()
        self.go(3)
        self.assertEqual([], self.house.calls)


class RefusedTest(HomeCase):
    def test_on_the_computer(self):
        for args, why in ((light("unlock", "lock.front"), "only locks and closes"),
                          (light("open", "cover.garage"), "only locks and closes"),
                          (light("run", "script.night"), "runs no script"),
                          (light("off", "automation.leak"), "runs no automation"),
                          (["--run", "rm -r x"], "no run action"), (["--claude", "Hi"], "no claude action"),
                          (["--tool", "home_assistant_service", "--args", '{"service": "lock.unlock"}'], "doesn't run there")):
            self.assertIn(why, self.rules("add", "clock", "--at", "22:00", "--hub", *args, code=2))
        self.assertEqual([], self.on_hub("rules"))

    def test_a_file_put_on_the_hub_by_hand(self):
        r = self.add("clock", "--at", self.at(2), *light())
        for do in ([{"type": "tool", "tool": "home_assistant_set", "args": {"entity": "lock.front", "state": "unlock"}}],
                   [{"type": "run", "argv": ["touch", "/tmp/x"]}], ["x"], [], "x"):
            self.on_hub_now(r["id"], do=do)
            self.go()
            self.assertEqual({}, self.home.runner.rules, do)
        self.go(3)
        self.assertEqual([], self.house.calls)

    def test_by_what_the_device_is(self):
        """A scene that sets a lock, a device that says whether anyone is home, one that is unavailable: not done, and
        the phone says why. A scene of lights is."""
        self.add("clock", "--at", self.at(2), *light("run", "scene.leaving"), *light("off", "input_boolean.someone_home"),
                 *light("on", "switch.heater"), *light("run", "scene.evening"), "--label", "Night")
        self.go()
        self.go(3, lambda: self.relay.sent)
        self.assertEqual([("scene.turn_on", {"entity_id": "scene.evening"})], self.house.calls)
        (title, body), = self.told()
        self.assertEqual("A rule failed: Night", title)
        for w in ("Leaving sets lock.front", "whether anyone is home", "Heater is unavailable"):
            self.assertIn(w, body)
        self.a.only()
        self.assertIn("Heater", self.rules("list", "--json")["rules"][0]["on_hub"]["error"])


if __name__ == "__main__":
    unittest.main()
