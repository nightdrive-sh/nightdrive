"""The computer's side of the Hub's rules where it could go wrong (config/signals/rules_hub.py, #5735; homecase.py says
with what): what isn't taken, a computer that got a new name or is no more, and a scene that doesn't tell what it sets.

    .github/ci/check.py --test config/hub/rules/home_computer_test.py
"""
import json
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from homecase import HomeCase, light  # noqa: E402

DOOR = ("home_assistant.state", "--if", "entity eq binary_sensor.door")


class ComputerTest(HomeCase):
    def folder(self, *path):
        return os.path.join(self.a.home, ".local/share/nightdrive/remind-hub", *path)

    def test_what_would_run_nowhere(self):
        rule = {"id": "evening lights", "hub": True, "on": "clock", "at": "22:00", "do": [{"type": "notify", "title": "x"}]}
        self.assertIn("name of its file", self.rules("add", "--rule", json.dumps(rule), code=2))
        os.unlink(self.folder("push", self.host + ".json"))
        self.assertIn("No phone", self.rules("add", *DOOR, "--notify", "Door", "--hub", code=2))
        self.add(*DOOR, *light())

    def test_a_new_name(self):
        """What was under the old one goes: twice there, each rule would run twice."""
        r = self.add(*DOOR, *light())
        self.a.only()
        with open(os.path.join(self.a.home, ".local/state/nightdrive/remind-host.json")) as f:
            self.assertEqual({"host": self.host}, json.load(f))
        old = self.folder("rules", "before-12345678")
        os.rename(self.folder("rules", self.host), old)
        with open(os.path.join(self.a.home, ".local/state/nightdrive/remind-host.json"), "w") as f:
            json.dump({"host": "before-12345678"}, f)
        self.a.only()
        self.a.only()
        self.rounds()
        self.assertEqual(["rules/%s/%s.json" % (self.host, r["id"])], self.on_hub("rules"))

    def test_a_new_name_after_a_once_rule_ran(self):
        """It ran under the old name: it goes, rather than running again under the new one."""
        self.add(*DOOR, *light(), "--once")
        self.go(until=lambda: self.home.home.known)
        self.house.set("binary_sensor.door", "on")
        self.go(until=lambda: self.house.calls)
        self.a.only()
        old = "before-12345678"
        rule = os.listdir(self.folder("rules", self.host)) if os.path.isdir(self.folder("rules", self.host)) else []
        if not rule:        # the sync above may have removed it already: then as it was before that
            self.rules("restore", self.rules("list", "--removed", "--json")["rules"][0]["id"])
            rule = os.listdir(self.folder("rules", self.host))
        for kind in ("rules", "ran"):
            os.makedirs(self.folder(kind, old), exist_ok=True)
            with open(self.folder(kind, old, rule[0]), "w") as f:
                json.dump({"id": rule[0][:-5], "at": 5}, f)
        shutil.rmtree(self.folder("ran", self.host), ignore_errors=True)
        with open(os.path.join(self.a.home, ".local/state/nightdrive/remind-host.json"), "w") as f:
            json.dump({"host": old}, f)
        self.a.only()
        self.assertEqual([], self.rules("list", "--json")["rules"])

    def test_a_computer_that_is_no_more(self):
        r = self.add(*DOOR, *light())
        for kind in ("rules", "waiting"):
            os.makedirs(self.folder(kind, "lost-12345678"))
            with open(self.folder(kind, "lost-12345678", "r1.json"), "w") as f:
                json.dump(dict(r, id="r1"), f)
        self.a.only()
        self.rounds()
        self.assertEqual(2, len(self.on_hub("rules")))
        self.assertIn("lost-12345678 (1)", self.rules("hub", "forget", code=1))
        self.assertIn("lost-12345678 (1)", self.rules("hub", "forget", "../rules", code=1))
        self.rules("hub", "forget", "lost-12345678")
        self.a.only()
        self.rounds()
        self.assertEqual((1, []), (len(self.on_hub("rules")), self.on_hub("waiting")))
        self.assertIn("no other", self.rules("hub", "forget", self.host, code=1))

    def test_a_scene_that_doesnt_tell(self):
        self.house.states["scene.hub"] = {"state": "unknown", "attributes": {"friendly_name": "Shutters"}}
        self.add("clock", "--at", self.at(2), *light("run", "scene.hub"), "--label", "Night")
        self.go()
        self.go(3, lambda: self.relay.sent)
        self.assertEqual([], self.house.calls)
        self.assertIn("doesn't tell what Shutters sets", self.told()[0][1])


if __name__ == "__main__":
    unittest.main()
