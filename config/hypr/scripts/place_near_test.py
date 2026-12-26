#!/usr/bin/env python3
"""The phone noticed on the home network (#6003): the rules over a night, an errand and the computer's own sleep
(place_near.py), what is asked of the network (place_near_net.py), and the watcher's signals and state
(place_near_watch.py). A throwaway HOME, no bus, made-up tailscale, ip and ping (near_stubs.py).

    .github/ci/check.py --test config/hypr/scripts/place_near_test.py
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = tempfile.mkdtemp(prefix="place-near-test-")
os.environ["HOME"] = HOME
os.environ["XDG_RUNTIME_DIR"] = HOME   # no signal reaches the real bus
os.environ["NIGHTDRIVE_PLACES_WIFI"] = "Koti"
sys.path.insert(0, HERE)
import near_stubs  # noqa: E402
os.environ["PATH"] = near_stubs.path(HOME)
import place_check  # noqa: E402
import place_near  # noqa: E402
import place_near_net as net  # noqa: E402
import place_near_watch as watch  # noqa: E402
import places  # noqa: E402
import rules_match  # noqa: E402  config/signals, by place_check's net_signals
import rules_rows  # noqa: E402

T = 1_800_000_000
MIN, HOUR = 60, 3600


def tearDownModule():
    shutil.rmtree(HOME, ignore_errors=True)


class Rules(unittest.TestCase):
    """step() round by round: where the phone is (home, silent: at home but asleep, off, out) → the events."""

    def setUp(self):
        self.now, self.n, self.asks, self.pings = T, place_near.fresh(T, True), 0, 0

    def go(self, where, minutes):
        events = []

        def ping():
            self.pings += 1
            return where == "home"

        def ask():
            self.asks += 1
            return {"home": "here", "silent": "here", "moved": "here", "out": "elsewhere", "off": None}[where]
        for _ in range(round(minutes)):
            self.now += MIN
            e = place_near.step(self.n, self.now, ping, ask)
            if e:
                events.append((e[0], round((self.now - T) / MIN)))
        return events

    def test_a_night_at_home_fires_nothing(self):
        for where in ("home", "silent", "off", "home"):
            self.assertEqual(self.go(where, 8 * 60), [], where)

    def test_asked_seldom(self):
        self.go("home", 60)
        self.assertEqual((self.pings, self.asks), (30, 0))
        self.go("off", 8 * 60)
        self.assertLess(self.asks, 65)          # every 10 min after the first half hour

    def test_an_errand(self):
        self.go("home", 10)
        left = self.go("out", 60)
        self.assertEqual([e for e, _ in left], ["leave"])
        self.assertLessEqual(left[0][1], 10 + 9)
        self.assertEqual(self.go("home", 5), [("arrive", 71)])

    def test_one_answer_from_elsewhere_is_not_leaving(self):
        self.go("silent", 6)
        self.n["seen"] = self.now - HOUR
        self.n["missed"] = self.now
        self.go("out", 1)
        self.assertEqual(self.go("silent", 60), [])

    def test_leaving_has_the_time_it_was_first_missed(self):
        self.go("home", 10)
        last = self.now
        seen = self.n["seen"]
        for _ in range(12):
            self.now += MIN
            e = place_near.step(self.n, self.now, lambda: False, lambda: "elsewhere")
            if e:
                break
        self.assertGreater(e[1], seen)
        self.assertLessEqual(e[1], last + 2 * MIN)

    def test_back_at_another_address(self):
        self.go("out", 60)
        self.assertEqual([e for e, _ in self.go("moved", 12)], ["arrive"])

    def test_what_is_found_first_is_no_crossing(self):
        for where in ("home", "out"):
            self.n = place_near.fresh(self.now)
            self.assertEqual(self.go(where, 5), [])
            self.assertIs(self.n["here"], where == "home")

    def test_a_relays_first_answer_is_not_away(self):
        self.n = place_near.fresh(self.now)
        self.go("out", 1)
        self.assertIsNone(self.n["here"])
        self.assertEqual(self.go("home", 30), [])

    def test_after_the_computers_sleep_the_silence_counts_anew(self):
        self.go("home", 10)
        self.now += 8 * HOUR
        place_near.resume(self.n, self.now)
        self.assertEqual(self.go("silent", 4), [])
        self.assertEqual(self.asks, 0)
        self.assertEqual([e for e, _ in self.go("out", 10)], ["leave"])


class Network(unittest.TestCase):
    def setUp(self):
        near_stubs.write(HOME)

    def test_only_the_users_own_phones(self):
        self.assertEqual(net.phones(), ["ipad", "iphone"])
        self.assertEqual(net.phones({"BackendState": "Stopped"}), [])

    def test_ask(self):
        self.assertEqual(net.ask("iphone"), ("here", "192.168.7.20", near_stubs.MAC))
        near_stubs.write(HOME, via="10.9.9.9")
        self.assertEqual(net.ask("iphone")[0], "elsewhere")         # straight, but past the router
        near_stubs.write(HOME, via="DERP(hel)")
        self.assertEqual(net.ask("iphone")[0], "elsewhere")
        near_stubs.write(HOME, via=None)
        self.assertIsNone(net.ask("iphone")[0])

    def test_a_route_that_cannot_be_read_tells_nothing(self):
        with mock.patch.object(net, "link", lambda ip: None):
            self.assertEqual(net.ask("iphone"), (None, None, None))

    def test_ping_wants_the_same_device(self):
        self.assertTrue(net.ping("192.168.7.20", near_stubs.MAC))
        near_stubs.write(HOME, mac="da:00:00:00:00:99")
        self.assertFalse(net.ping("192.168.7.20", near_stubs.MAC))
        near_stubs.write(HOME, answers=False)
        self.assertFalse(net.ping("192.168.7.20", near_stubs.MAC))
        self.assertFalse(net.ping("10.9.9.9", near_stubs.MAC))
        self.assertFalse(net.ping(None, None))


class Watching(unittest.TestCase):
    def setUp(self):
        for p in (places.path(), place_check.state_path(), watch.path()):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if os.path.exists(p):
                os.remove(p)
        with open(places.path(), "w") as f:
            json.dump({"places": [{"name": "home", "wifi": ["Koti"]}, {"name": "work", "wifi": ["Office"]}]}, f)
        # The network in this process: hours of rounds, each a few commands otherwise (Network tries those)
        self.phone = dict(self.IN)
        for name, fake in {"phones": lambda: ["ipad", "iphone"], "routers": lambda: [near_stubs.ROUTER], "ask": self.ask}.items():
            patch = mock.patch.object(net, name, fake)
            patch.start()
            self.addCleanup(patch.stop)
        self.signals, self.now, self.bus = [], T, True
        self.made()

    def made(self):
        self.w = watch.Watcher(send=self.send, ask=self.ask, ping=lambda ip, mac: (
            self.phone["answers"] and (ip, mac) == ("192.168.7.20", near_stubs.MAC)))

    def ask(self, phone, tries=8):
        via = self.phone["via"]
        return ("here", via, near_stubs.MAC) if via == "192.168.7.20" else ("elsewhere" if via else None, None, None)

    def send(self, topic, data, kind="event", ts=None):
        if not self.bus:
            return False
        if kind == "event":
            self.signals.append((topic, data, ts))
        return True

    def go(self, minutes, **where):
        """The minutes with the phone so; → the events' names since."""
        if where:
            self.phone.update(where)
        self.signals.clear()
        for _ in range(minutes):
            self.now += MIN
            self.w.round(self.now)
        return [t for t, _, _ in self.signals]

    def choose(self):
        return watch.choose("Home", "iphone", self.now)

    OUT = {"via": "DERP(hel)", "answers": False}
    IN = {"via": "192.168.7.20", "answers": True}

    def test_home_after_an_errand_with_the_computer_there_all_along(self):
        self.assertEqual(self.choose()["here"], True)
        self.assertEqual(self.go(10), [])
        self.assertEqual(self.go(60, **self.OUT), ["phone.away", "place.leave"])
        row = {"id": "r1", "on": "arrive", "place": "home", "added": self.now, "message": "Dishwasher"}
        self.assertEqual(self.go(3, **self.IN), ["phone.home", "place.arrive"])
        self.assertEqual([d for _, d, _ in self.signals],
                         [{"phone": "iphone", "place": "home"}, {"place": "home", "by": "phone"}])
        topic, data, ts = self.signals[1]
        rule = rules_rows.as_rule("remind", row)       # the reminder "when I come home" hears it
        self.assertEqual(rule["on"], topic)
        self.assertTrue(rules_match.matches(rule, {"t": topic, "data": data, "ts": ts, "kind": "event"}, {}))

    def test_a_night_off_or_asleep_fires_nothing(self):
        self.choose()
        self.go(10)
        self.assertEqual(self.go(8 * 60, via=None, answers=False), [])
        self.assertEqual(self.go(30, **self.IN), [])

    def test_the_computer_elsewhere_watches_nothing(self):
        self.choose()
        self.go(10)
        with mock.patch.object(net, "routers", lambda: ["aa"]), mock.patch.object(places, "current_wifi", lambda: ["Cafe"]):
            self.assertEqual(self.go(60, **self.OUT), [])
        self.assertEqual(self.go(4), [])                # back: the silence counts from now
        self.assertEqual(self.go(10), ["phone.away", "place.leave"])

    def test_turned_on_at_home_as_a_relay_answers_first(self):
        self.phone.update(self.OUT)
        self.assertIs(self.choose()["here"], False)
        self.assertEqual(self.go(10, **self.IN), [])

    def test_a_laptop_that_leaves_with_the_phone_tells_its_own_arrival(self):
        def wifi(ssids):
            place_check.check(None, now=self.now, wifi=ssids, arm=lambda at: "u", disarm=lambda u: None,
                              bus=lambda *a: place_check.tell_bus(*a, send=self.send, started=0))
        wifi(["Koti"])
        self.choose()
        self.go(30, **self.OUT)
        self.assertEqual(self.go(2, **self.IN), ["phone.home", "place.arrive"])
        self.go(5)
        wifi(["Koti"])
        with mock.patch.object(net, "routers", lambda: ["aa"]), mock.patch.object(places, "current_wifi", lambda: ["Cafe"]):
            wifi(["Cafe"])
            self.go(5 * 60)
            wifi(["Cafe"])
            self.assertEqual(place_check.read_state().get("phones"), {})
        self.signals.clear()
        wifi(["Koti"])
        self.assertEqual([(t, d["by"]) for t, d, _ in self.signals if t == "place.arrive"], [("place.arrive", "wifi")])
        self.assertEqual(self.go(5), [])
        self.assertIs(place_check.read_state()["phones"]["near-iphone"]["places"]["home"]["here"], True)

    def test_on_a_cable_the_router_tells_the_network(self):
        self.choose()
        with mock.patch.object(places, "current_wifi", lambda: []):
            self.go(2)
            self.assertEqual(self.go(20, **self.OUT), ["phone.away", "place.leave"])

    def test_a_restart_remembers_it_was_away(self):
        self.choose()
        self.go(20, **self.OUT)
        self.made()
        self.assertEqual(self.go(3, **self.IN), ["phone.home", "place.arrive"])

    def test_the_bus_down_is_tried_again(self):
        self.choose()
        self.go(20, **self.OUT)
        self.bus = False
        self.assertEqual(self.go(5, **self.IN), [])
        self.bus = True
        self.assertEqual(self.go(1), ["phone.home", "place.arrive"])

    def test_off_and_back_by_undo(self):
        self.choose()
        self.go(5)
        was = watch.saved()
        watch.off()
        self.assertIsNone(watch.now_is())
        self.assertEqual(place_check.read_state().get("phones"), {})
        watch.put(was)
        self.assertEqual(self.go(5), [])
        self.assertEqual(self.go(20, **self.OUT), ["phone.away", "place.leave"])

    def test_the_place_gone_or_none_chosen(self):
        self.assertEqual(self.go(3), [])
        self.choose()
        with places.editing() as rows:
            places.remove(rows, "home")
        self.assertEqual(self.go(20, **self.OUT), [])
        self.assertIsNone(watch.now_is())

    def test_what_cannot_be_chosen(self):
        for args, why in ((("gym",), "No location"), (("home",), "Which phone: ipad, iphone"), (("home", "sams-iphone"), "isn't a phone of yours"),
                          (("work", "iphone"), "isn't at work now")):
            with self.assertRaisesRegex(places.PlaceError, why):
                watch.choose(*args)
        self.assertIsNone(watch.saved())

    def test_the_state_is_written_only_as_it_changes(self):
        self.choose()
        self.go(4)
        before = os.stat(place_check.state_path()).st_mtime_ns
        self.go(60)
        self.assertEqual(os.stat(place_check.state_path()).st_mtime_ns, before)


if __name__ == "__main__":
    unittest.main()
