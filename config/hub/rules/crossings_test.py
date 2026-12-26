"""The phone's coming and going as the Hub's services take it (crossings.py, #5736): a reminder on a location told with
the computer off and not again once it wakes (real computers against the Hub in memory: rulescase.py), and the rules on a
location, each crossing once whoever tells it. Made-up locations.

    .github/ci/check.py --test config/hub/rules/crossings_test.py
"""
import json
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rulescase import REPO, SIGNALS, Case  # noqa: E402  first: it puts phones.py on the path
from runnercase import House, RunnerCase, ts  # noqa: E402
import crossings  # noqa: E402
import due  # noqa: E402
import rules_hub_check as check  # noqa: E402

HOME = [{"field": "place", "op": "eq", "value": "Home"}]
HELLO = {"type": "notify", "title": "At {place}"}
LIGHT = {"type": "tool", "tool": "home_assistant_set", "args": {"entity": "light.hall", "state": "on"}}
HOUR = 3600


class Reminders(Case):
    def setUp(self):
        super().setUp()
        p = os.path.join(self.a.home, ".config/nightdrive/places.json")
        with open(p, "w") as f:
            json.dump({"places": [{"name": "home", "wifi": ["Den"]}]}, f)

    def add(self, when="arrive home", ago=2 * HOUR):
        """A reminder made `ago` seconds ago."""
        r = self.a.remind("add", when, "Oven", "--json")
        p = os.path.join(self.a.home, ".local/state/nightdrive/rules.json")
        with open(p) as f:
            rules = json.load(f)
        rules["rules"][-1]["row"]["added"] -= ago
        with open(p, "w") as f:
            json.dump(rules, f)
        self.a.only()       # mended after this sync, sent with the next
        self.a.only()
        return r["id"]

    def phone(self, event="arrive", ago=60, left=HOUR, place="home"):
        """The phone's word left on the Hub, the computer off."""
        made = int(time.time()) - ago
        self.svc.follow()
        self.svc.write("places/%s/phone-1.json" % self.host, {"device": "phone-1", "places": {
            place: {"event": event, "made": made, **({"left": made - left} if left else {})}}})
        return made

    def past(self, s=61):
        self.rounds()
        self.now += s
        self.rounds()

    def bodies(self):
        return [d["body"] for _, d in self.relay.sent]

    def test_told_by_the_hub_once(self):
        rid = self.add()
        self.phone()
        self.rounds()
        self.assertEqual([], self.relay.sent, "a computer that is on has a minute to take it")
        self.past()
        self.assertEqual(["Oven"], self.bodies())
        self.assertEqual((rid, self.host), (self.relay.sent[0][1]["remind"], self.relay.sent[0][1]["host"]))
        self.phone(ago=10)          # out and back again, the computer still off
        self.past()
        self.assertEqual(1, len(self.relay.sent))
        self.svc = self.service()   # started again
        self.past()
        self.assertEqual(1, len(self.relay.sent))

    def test_the_computer_that_wakes_doesnt_push_it_again(self):
        rid = self.add()
        self.phone()
        self.past()
        self.a.fire(rid)
        self.assertEqual({rid}, set(self.a.lists()[0]), "it shows until Done")
        self.assertEqual(["hub"], [c.get("told_by") for c in self.a.came()])
        self.a.only()
        self.past()
        self.assertEqual(([], 1), (self.on_hub("waiting"), len(self.relay.sent)))

    def test_done_and_later_on_the_phone(self):
        rid = self.add()
        self.phone()
        self.past()
        self.answer(rid, "done")
        self.a.fire(rid)
        self.assertEqual((({}, {}), []), (self.a.lists(), self.a.came()), "done there: it never shows here")
        rid = self.add()
        self.phone()
        self.past()
        at = int(self.now) + 900
        self.answer(rid, "later", at)
        self.past()
        self.assertEqual(2, len(self.relay.sent), "it waits for Later's time")
        self.now = at + 61
        self.rounds()
        self.assertEqual(3, len(self.relay.sent), "and the computer is still off")
        self.answer(rid, "done", made=self.now)
        self.a.only()
        self.assertEqual(({}, {}), self.a.lists())

    def test_done_straight_to_the_computer_that_just_woke(self):
        rid = self.add()
        self.assertIn("No open reminder", self.a.remind("done", rid, ok=False).stderr, "it hasn't come anywhere")
        self.phone()
        self.past()                     # the computer hasn't synced since: only the Hub knows
        self.assertEqual({}, self.a.folder("sent"))
        self.a.remind("done", rid)
        self.assertEqual((({}, {}), []), (self.a.lists(), self.a.came()))

    def test_the_phone_left_again_before_the_computer_woke(self):
        """This computer never hears of the coming: what the Hub told shows here all the same, once."""
        rid = self.add()
        self.phone()
        self.past()
        self.phone("leave", ago=0, left=None)
        self.a.only()
        self.assertEqual({rid}, set(self.a.lists()[1]), "no session's bus yet")
        os.makedirs(os.path.join(self.a.env["XDG_RUNTIME_DIR"], "nightdrive"))
        with open(os.path.join(self.a.env["XDG_RUNTIME_DIR"], "nightdrive/signals.sock"), "w"):
            pass
        self.a.only()
        end = time.time() + 20
        while not self.a.came() and time.time() < end:
            time.sleep(0.2)
        self.assertEqual(["hub"], [c.get("told_by") for c in self.a.came()])
        self.assertEqual(({rid}, set()), tuple(map(set, self.a.lists())))

    def test_the_login_shows_what_the_hub_told(self):
        rid = self.add()
        self.phone()
        self.past()
        self.a.only()
        self.a.remind("restore")
        self.assertEqual({rid}, set(self.a.lists()[0]))
        self.assertEqual(["hub"], [c.get("told_by") for c in self.a.came()])

    def test_what_doesnt_count(self):
        self.add()
        for word in ({"event": "leave"}, {"place": "work"}, {"left": 300}, {"ago": 3 * HOUR}, {"ago": 13 * HOUR}):
            self.phone(**word)
            self.past()
            self.assertEqual([], self.relay.sent, word)
        self.phone(place="HOME", left=None)
        self.past()
        self.assertEqual(1, len(self.relay.sent))

    def test_told_here_or_cancelled_the_hub_sends_nothing(self):
        for end in ("fire", "cancel"):
            rid = self.add()
            self.phone()
            self.rounds()
            self.a.remind(end, rid)
            self.a.only()
            self.past()
            self.assertEqual([], self.relay.sent, end)

    def test_one_not_seen_in_a_week_goes_from_the_hub_as_it_is_told(self):
        rid = self.add(ago=8 * 24 * HOUR)
        self.phone()
        self.past()
        self.a.remind("restore")
        self.assertEqual(["hub"], [c.get("told_by") for c in self.a.came()])
        self.assertEqual({rid}, set(self.a.lists()[0]))

    def test_the_computer_passes_on_what_it_heard_for_a_rule_there(self):
        """The phone tells the Hub nothing when the computer answers."""
        heard = ("import sys; sys.path.insert(0, %r); import remind_hub, rules_hub; "
                 "print(rules_hub.pass_on('home', {'event': 'arrive', 'made': 1.5}))" % SIGNALS)

        def says():
            return subprocess.run([sys.executable, "-I", "-c", heard], env=self.a.env, capture_output=True, text=True,
                                  check=True).stdout.strip()
        rules = [sys.executable, "-I", os.path.join(REPO, "config/hypr/scripts/rules")]
        self.assertEqual("False", says(), "no rule there waits for it")
        add = ["add", "place.arrive", "--if", "place eq home", "--hub", "--notify", "Hello", "--json"]
        r = subprocess.run([*rules, *add], env=self.a.env, capture_output=True, text=True)
        self.assertIn("rules update", r.stderr, "the service set up here is from before")
        with open(self.a.path("service.json")) as f:
            self.a.put("service.json", dict(json.load(f), rules=2))
        r = subprocess.run([*rules, *add], env=self.a.env, capture_output=True, text=True)
        self.assertIn("places notice", r.stderr, "nobody tells of the phone there")
        with open(os.path.join(self.a.home, ".local/state/nightdrive/places-seen.json"), "w") as f:
            json.dump({"phones": {"p": {"name": "iPhone", "places": {"home": {"here": True}}}}}, f)
        r = subprocess.run([*rules, *add], env=self.a.env, capture_output=True, text=True, check=True)
        self.assertEqual("True", says())
        self.a.only()
        self.assertEqual(["came/%s.json" % self.host], self.on_hub("came"))
        rid = json.loads(r.stdout)["id"]
        subprocess.run([*rules, "remove", rid], env=self.a.env, capture_output=True, check=True)
        self.a.only()
        self.assertEqual([], self.on_hub("came"))


class Rules(RunnerCase):
    NOW = ts(2026, 12, 25, 18, 0)

    def rule(self, do=HELLO, on="place.arrive", **more):
        return {"on": on, "if": HOME, "do": [do], **more}

    def phone(self, r, event="arrive", ago=20, place="home", path="places/a/p1.json", **more):
        c = {"event": event, "made": self.now - ago, **more}
        self.files = {**self.files, path: {"places": {place: c}}}
        r.load(self.files)
        r.tick()

    def test_once_whoever_tells_it(self):
        r = self.runner(self.rule(), now=self.NOW)
        self.phone(r, left=self.NOW - HOUR)
        self.assertEqual(["At home"], self.titles())
        self.assertEqual(int(self.NOW - 20), self.wrote["ran/a/r0.json"]["at"])
        self.now += 3 * HOUR        # the computer wakes, and finds the phone on its network
        self.phone(r, path="came/a.json", left=self.NOW - HOUR + 90)
        self.assertEqual(1, len(self.titles()))
        self.now += HOUR
        self.phone(r, path="came/a.json", left=self.now - 1800)
        self.assertEqual(2, len(self.titles()), "a new coming")

    def test_a_restart_doesnt_run_it_again(self):
        r = self.runner(self.rule(), now=self.NOW)
        self.phone(r, left=self.NOW - HOUR)
        files = {k: v for k, v in self.files.items() if not k.startswith("push")}
        r = self.runner(self.rule(), now=self.NOW + 60, ran={**files, **self.wrote})
        r.tick()
        self.assertEqual([], self.titles())

    def test_a_rule_made_at_home_waits_for_the_next(self):
        r = self.runner(self.rule(on="place.leave"), now=self.NOW)
        self.phone(r, left=self.NOW - HOUR)
        self.files["rules/a/new.json"] = dict(self.files["rules/a/r0.json"], id="new", on="place.arrive")
        r.load(self.files)
        r.tick()
        self.assertEqual([], self.titles())

    def test_leaving(self):
        r = self.runner(self.rule(on="place.leave"), now=self.NOW)
        self.phone(r, "leave")
        self.phone(r, "leave", ago=0, path="came/a.json", arrived=self.NOW - 9 * HOUR)
        self.assertEqual(1, len(self.titles()), "the same one, by the network")
        self.now += 5 * HOUR
        self.phone(r, "leave", path="came/a.json", arrived=self.now - HOUR)
        self.assertEqual(2, len(self.titles()))

    def test_two_words_of_one_at_once(self):
        r = self.runner(self.rule(), now=self.NOW)
        self.files["came/a.json"] = {"places": {"home": {"event": "arrive", "made": self.NOW - 5, "left": self.NOW - HOUR}}}
        self.phone(r, left=self.NOW - HOUR - 90)
        self.assertEqual(1, len(self.titles()))

    def test_leaving_told_again_much_later_and_a_real_one_soon(self):
        r = self.runner(self.rule(on="place.leave"), now=self.NOW)
        self.phone(r, "leave", path="came/a.json", arrived=self.NOW - 9 * HOUR)
        self.now += 1800
        self.phone(r, "leave", ago=600)
        self.assertEqual(1, len(self.titles()), "the phone doesn't say when it came")
        self.phone(r, "leave", ago=0, path="came/a.json", arrived=self.now - 700)
        self.assertEqual(2, len(self.titles()), "it came between: another leaving")

    def test_what_came_while_the_hub_was_away_or_the_service_down(self):
        r = self.runner(self.rule(), now=self.NOW)
        r.stop("gone")
        r.take_in()
        self.phone(r, ago=60)
        self.assertEqual(1, self.titles().count("At home"))
        dark = {"topic": check.TOPIC, "key": "sun.sun", "field": "state", "op": "eq", "value": "on"}
        came = {"places/a/p.json": {"places": {"home": {"event": "arrive", "made": self.NOW - 1800}}}}
        r = self.runner(self.rule(), now=self.NOW, ran=came)
        r.tick()
        self.assertEqual(["At home"], self.titles())
        house = House()
        r = self.runner(self.rule(LIGHT, **{"while": [dark]}), home=house, now=self.NOW, ran=came)
        self.came(r, "on", "sun.sun")
        r.tick()
        self.assertEqual(([], []), (house.done, self.titles()), "its condition may not have held then")

    def test_nothing_is_switched_late(self):
        house = House()
        r = self.runner(self.rule(LIGHT), self.rule(), home=house, now=self.NOW)    # the second is the other service's
        self.phone(r, ago=300)
        self.assertEqual((["on"], []), (house.done, self.titles()))
        self.now += HOUR
        self.phone(r, ago=1200, left=self.now - 1800)
        self.assertEqual((["on"], ["A rule failed: place.arrive"]), (house.done, self.titles()))
        self.now += 5 * HOUR
        self.phone(r, ago=2 * HOUR, left=self.now - 3 * HOUR)
        self.assertEqual(1, len(self.titles()), "hours late: let go")

    def test_a_condition_waits_for_home_assistant(self):
        house = House()
        dark = {"topic": check.TOPIC, "key": "sun.sun", "field": "state", "op": "eq", "value": "below_horizon"}
        r = self.runner(self.rule(LIGHT, **{"while": [dark]}), home=house, now=self.NOW)
        self.phone(r, ago=5)
        self.assertEqual([], house.done)
        self.assertLessEqual(r.next_in(), 120)
        self.came(r, "below_horizon", "sun.sun")
        self.at(r, 10)
        self.assertEqual(["on"], house.done)

    def test_once_and_another_computers(self):
        r = self.runner(self.rule(once=True), now=self.NOW)
        self.phone(r, path="places/b/p1.json")
        self.assertEqual([], self.titles(), "another computer's phone")
        self.phone(r, left=self.NOW - HOUR)
        self.now += 5 * HOUR
        self.phone(r, left=self.now - HOUR)
        self.assertEqual(1, len(self.titles()))


class Check(unittest.TestCase):
    def test_what_a_rule_on_a_location_may_be(self):
        ok = {"on": "place.arrive", "if": HOME, "do": [HELLO]}
        by = {"field": "by", "op": "eq"}
        for more in ({}, {"on": "place.leave"}, {"if": HOME + [dict(by, value="phone")]}):
            self.assertEqual([], check.whole({**ok, **more}), more)
        for more in ({"if": []}, {"if": HOME + HOME}, {"if": [dict(HOME[0], op="ne")]}, {"if": [dict(HOME[0], value=" ")]},
                     {"if": HOME + [dict(by, value="wifi")]}, {"if": HOME + [dict(by, field="ssid", value="x")]},
                     {"on": "place.current"}, {"on": "place.*"}, {"for": 60}):
            self.assertNotEqual([], check.whole({**ok, **more}), more)

    def test_anything_in_the_files(self):
        for d in (None, [], {}, {"places": []}, {"places": {"home": 1}}, {"places": {"home": {"event": "x", "made": 5}}},
                  {"places": {"home": {"event": "arrive", "made": True}}}):
            self.assertEqual({}, crossings.read({"places/a/p.json": d, "came/a.json": d}), d)
        for w in ({"on": "arrive"}, {"on": "arrive", "place": 5}, {"on": ["arrive"], "place": "home"}):
            self.assertEqual(([], None), due.plan({"waiting/a/x.json": w}, 1000))


if __name__ == "__main__":
    unittest.main()
