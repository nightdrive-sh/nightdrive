#!/usr/bin/env python3
"""The phone's arriving and leaving (place_phone.py, place_report.py, #5790): the rules beside the computer's Wi-Fi, the
signals with `by`, what a phone may say, and `places centre` and `places phone`. A throwaway HOME, no bus.

    .github/ci/check.py --test config/hypr/scripts/place_phone_test.py
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = tempfile.mkdtemp(prefix="place-phone-test-")
os.environ["HOME"] = HOME
os.environ["XDG_RUNTIME_DIR"] = HOME   # no signal reaches the real bus
sys.path.insert(0, HERE)
import events  # noqa: E402
import place_check  # noqa: E402
import place_phone  # noqa: E402
import place_report  # noqa: E402
import places  # noqa: E402

PLACES = os.path.join(HOME, ".config/nightdrive/places.json")
CENTRE = {"lat": 60.17, "lon": 24.94, "radius": 150}
HOUR = 3600
T = 1_800_000_000
VECTOR = "30713cf1afbd5f104b73b7b03bb6860e5347da4d1ef505fef54eccd2ad741621"
VECTOR_LEAVE = "bab57afb96fabf3b71ea7672ba6822dc820983da03dff9cdf9e23647aa2b12c8"


class Base(unittest.TestCase):
    def setUp(self):
        for p in (PLACES, place_check.state_path(), place_report.key_path()):
            if os.path.exists(p):
                os.remove(p)
        os.makedirs(os.path.dirname(PLACES), exist_ok=True)
        with open(PLACES, "w") as f:
            json.dump({"places": [{"name": "work", "wifi": ["Office"], "centre": CENTRE},
                                  {"name": "home", "wifi": ["Koti"], "centre": CENTRE},
                                  {"name": "cafe", "wifi": ["Guest"]}]}, f)
        self.signals = []

    def send(self, topic, data, kind="event", ts=None):
        self.signals.append((topic, data, ts))

    def wifi(self, ssids, now, event=None):
        place_check.check(event, now=now, wifi=ssids, arm=lambda at: "u", disarm=lambda u: None,
                          bus=lambda *a: place_check.tell_bus(*a, send=self.send, started=0))

    def watch(self, now, here=(), device="p1", names=("home", "work")):
        return place_report.watch({"device": device, "name": "iPhone",
                                   "places": [{"place": n, "here": n in here} for n in names]}, now, self.send)

    def says(self, event, made, place="home", now=None, device="p1", **more):
        return place_report.event({"device": device, "place": place, "event": event, "made": made, **more},
                                  now or made, self.send)["told"]

    def told(self):
        """The events so far as (arrive home, by); taken away."""
        out = [(t[6:] + " " + d["place"], d["by"]) for t, d, _ in self.signals if "by" in d]
        self.signals.clear()
        return out


class Phone(Base):
    def test_home_after_an_errand_with_the_computer_there_all_along(self):
        self.wifi(["Koti"], T)
        self.watch(T, here=["home"])
        self.assertTrue(self.says("leave", T + 60))
        self.wifi(["Koti"], T + 1800)
        self.assertTrue(self.says("arrive", T + 60 + HOUR))
        self.assertEqual(self.told(), [("leave home", "phone"), ("arrive home", "phone")])

    def test_at_the_edge_it_stays_quiet(self):
        self.watch(T, here=["home"])
        self.assertTrue(self.says("leave", T + 60))
        self.assertFalse(self.says("arrive", T + 200))
        self.assertFalse(self.says("leave", T + 300))       # its leaving was told already
        self.assertFalse(self.says("arrive", T + 400))
        self.assertTrue(self.says("leave", T + 400 + HOUR))  # it stayed an hour: this is a leaving
        self.assertTrue(self.says("arrive", T + 400 + 2 * HOUR))

    def test_the_same_twice_or_late_does_nothing(self):
        self.assertTrue(self.says("arrive", T))
        self.assertFalse(self.says("arrive", T))
        self.assertFalse(self.says("leave", T - 60))
        self.assertEqual(self.told(), [("arrive home", "phone")])

    def test_a_leaving_the_computer_never_heard_of(self):
        """It was off meanwhile: the arrival says when the phone went."""
        self.watch(T, here=["home"])
        self.assertFalse(self.says("arrive", T + HOUR))
        self.assertTrue(self.says("arrive", T + 2 * HOUR, left=T + 60 + HOUR))
        self.assertFalse(self.says("arrive", T + 3 * HOUR, left=T + 3 * HOUR - 60), "a minute away")

    def test_over_a_day_old_only_changes_where_it_is(self):
        self.assertFalse(self.says("arrive", T, now=T + 25 * HOUR))
        self.assertEqual(self.signals, [("place.phone", {"place": "home", "was": ""}, None)])

    def test_its_time_is_the_crossings_but_never_ahead(self):
        self.says("arrive", T, now=T + 500)
        self.assertEqual(self.signals[0], ("place.arrive", {"place": "home", "by": "phone"}, T))
        self.signals.clear()
        self.says("arrive", T + 9000, now=T + 8000, place="work")
        self.assertEqual(self.signals[0][2], T + 8000)


class Together(Base):
    """The same arrival or leaving by the phone and the Wi-Fi: told once, whichever is first."""

    def setUp(self):
        super().setUp()
        self.wifi(["Koti"], T)
        self.watch(T, here=["home"])
        self.signals.clear()

    def test_the_phone_first(self):
        self.says("leave", T + 60)
        self.wifi([], T + 120)
        self.wifi([], T + 400)
        self.assertEqual(self.told(), [("leave home", "phone")])
        self.says("arrive", T + 4 * HOUR, place="work")
        self.wifi(["Office"], T + 7 * HOUR)                 # opened after a long meeting
        self.assertEqual(self.told(), [("arrive work", "phone")])

    def test_the_wifi_first(self):
        self.wifi([], T + 60)
        self.wifi([], T + 300)
        self.says("leave", T + 400)
        self.wifi(["Office"], T + 4 * HOUR)
        self.says("arrive", T + 4 * HOUR + 300, place="work")
        self.assertEqual(self.told(), [("leave home", "wifi"), ("arrive work", "wifi")])

    def test_only_the_computer_goes(self):
        """The phone stays at home, watching: the computer's own coming and going still counts."""
        self.wifi([], T + HOUR)
        self.wifi([], T + HOUR + 300)
        self.wifi(["Koti"], T + 9 * HOUR)
        self.assertEqual(self.told(), [("leave home", "wifi"), ("arrive home", "wifi")])

    def test_two_tellers_of_the_phone_far_apart(self):
        """The app's circle and the computer that notices the phone (#5736): in the yard an hour before the Wi-Fi."""
        self.watch(T, here=["home"], device="near-iphone", names=("home",))
        self.says("leave", T + 60)
        self.assertFalse(self.says("leave", T + 60 + HOUR, device="near-iphone"), "in the garden, on the Wi-Fi")
        self.says("arrive", T + 5 * HOUR)
        self.assertFalse(self.says("arrive", T + 6 * HOUR, device="near-iphone"))
        self.assertEqual(self.told(), [("leave home", "phone"), ("arrive home", "phone")])
        # The next day the Wi-Fi is first; the app, not run since, tells only in the evening
        self.assertTrue(self.says("leave", T + 20 * HOUR, device="near-iphone"))
        self.assertTrue(self.says("arrive", T + 28 * HOUR, device="near-iphone"))
        self.assertFalse(self.says("arrive", T + 30 * HOUR, left=T + 20 * HOUR + 60))
        # One of them deaf to a whole day doesn't silence the other
        self.assertTrue(self.says("leave", T + 44 * HOUR, device="near-iphone"))
        self.assertTrue(self.says("arrive", T + 50 * HOUR, device="near-iphone"))

    def test_current_is_the_computers_and_phone_the_phones(self):
        self.says("leave", T + 60)
        self.says("arrive", T + HOUR, place="work")
        self.wifi(["Koti"], T + HOUR + 60)
        self.wifi([], T + 2 * HOUR)
        self.wifi([], T + 2 * HOUR + 300)
        states = [(t, d["place"], d["was"]) for t, d, _ in self.signals if "by" not in d]
        self.assertEqual(states, [("place.phone", "", "home"), ("place.phone", "work", ""), ("place.current", "", "home")])


class Watching(Base):
    def test_the_start_tells_nothing_and_a_known_place_keeps_its_own(self):
        self.assertEqual(self.watch(T, here=["home"], names=("Home", "cafe", "gone")), {"watching": ["home"]})
        self.assertEqual(self.told(), [])
        self.says("leave", T + 60)
        self.watch(T + HOUR, here=["home"])       # it is back, and its arrival still on the way
        self.assertTrue(self.says("arrive", T + HOUR - 5, now=T + HOUR + 5))

    def test_a_leaving_that_never_came_is_put_right(self):
        self.watch(T, here=["home"])
        self.watch(T + HOUR)                                # out by now, says the app as it is opened
        self.assertEqual(self.told(), [])
        self.assertEqual(place_phone.here(place_check.read_state(), ["home"]), [])
        self.assertTrue(self.says("arrive", T + 3 * HOUR))
        self.watch(T + 4 * HOUR)
        self.assertTrue(self.says("leave", T + 4 * HOUR - 60, now=T + 4 * HOUR + 5), "late, but it came")

    def test_an_old_phone_isnt_at_home_for_ever(self):
        self.says("arrive", T, device="old")
        self.watch(T + HOUR, here=["home"], device="new")   # the app installed again
        self.says("leave", T + 2 * HOUR, device="new")
        self.assertEqual(place_phone.here(place_check.read_state(), ["home"]), [])
        self.wifi([], T + place_phone.GONE + HOUR)
        self.assertEqual(list(place_check.read_state()["phones"]), ["new"])

    def test_nobody_to_tell_it_to(self):
        """The bus isn't up: nothing is kept, so the same report tells it later."""
        self.watch(T, here=["home"])
        event = {"device": "p1", "place": "home", "event": "leave", "made": T + 60}
        with self.assertRaises(place_report.NoBus):
            place_report.event(event, T + 60, lambda *a: False)
        self.assertTrue(place_report.event(event, T + 90, self.send)["told"])

    def test_off_forgets_the_phone(self):
        self.watch(T, here=["home"])
        self.signals.clear()
        self.watch(T + 1, names=())
        self.assertEqual(place_check.read_state()["phones"], {})
        self.assertEqual(self.signals, [("place.phone", {"place": "", "was": "home"}, None)])

    def hub(self, crossings, device="p1"):
        """What came through the Hub, done: the events told"""
        self.file = os.path.join(HOME, ".local/share/nightdrive/remind-hub/places", place_report.hub_side().phones.host(), device + ".json")
        os.makedirs(os.path.dirname(self.file), exist_ok=True)
        with open(self.file, "w") as f:
            f.write(crossings if isinstance(crossings, str) else json.dumps({"device": device, "places": crossings}))
        return place_report.from_hub(T + HOUR, self.send)["events"]

    def signed(self, event, made, place="home", device="p1", left=None):
        more = {} if left is None else {"left": left}
        return {"event": event, "made": made, "mac": place_report.mac(place_report.key(make=True), device, place, event, made, left), **more}

    def test_through_the_hub_only_what_the_phone_signed(self):
        """The Hub and every device that syncs can write there, and an arrival sets off the user's rules"""
        self.watch(T, here=["work"])
        self.signals.clear()
        good = self.signed("arrive", T + 60, left=T - HOUR)
        for forged in ({"event": "arrive", "made": T + 60}, {**good, "mac": "0" * 64}, {**good, "mac": None}, {**good, "mac": "ä"},
                       {**good, "made": T + 61}, {**good, "left": T - 2 * HOUR}, {k: v for k, v in good.items() if k != "left"},
                       {**good, "event": "leave"}, self.signed("arrive", T + 60, place="work"), self.signed("arrive", T + 60, device="p2")):
            self.assertEqual(self.hub({"home": forged}), [], forged)
            self.assertFalse(os.path.exists(self.file), "taken away all the same")
        self.assertEqual(self.signals, [])
        self.assertEqual([(e["place"], e["told"]) for e in self.hub({"home": good})], [("home", True)])
        os.remove(place_report.key_path())
        self.assertEqual(self.hub({"home": {**good, "made": T + 70}}), [], "no key given yet: nobody can have signed")

    def test_one_from_the_hub_goes_back_for_the_rules_there(self):
        """Its file leaves the Hub as it is done here, maybe before a rule there has had it (#5736)."""
        on, real = [], place_report.pass_on
        place_report.pass_on = lambda *a: on.append(a)
        self.addCleanup(setattr, place_report, "pass_on", real)
        self.watch(T, here=["work"])
        self.hub({"home": self.signed("arrive", T + 60, left=T - HOUR), "work": {"event": "leave", "made": T + 70}})
        self.assertEqual(on, [("home", {"event": "arrive", "made": T + 60, "left": T - HOUR})], "the unsigned one doesn't")

    def test_a_kept_file_isnt_done_again(self):
        """Signed as it is: the phone's own entry, with the time of its last crossing, goes as it stops watching"""
        self.watch(T, here=["work"])
        good = {"home": self.signed("arrive", T + 60)}
        self.assertTrue(self.hub(good)[0]["told"])
        place_report.watch({"device": "p1", "places": []}, T + HOUR, self.send)
        self.assertFalse(self.hub(good)[0]["told"])
        self.assertTrue(self.hub({"home": self.signed("arrive", T + 120)})[0]["told"], "a newer one is")

    def test_one_that_came_straight_isnt_done_from_the_hub(self):
        self.watch(T, here=["work"])
        self.assertTrue(self.says("arrive", T + 60))
        place_report.watch({"device": "p1", "places": []}, T + 90, self.send)
        self.assertFalse(self.hub({"home": self.signed("arrive", T + 60)})[0]["told"])

    def test_the_key(self):
        first = place_report.for_phone()["key"]
        self.assertRegex(first, "^[0-9a-f]{64}$")
        self.assertEqual(place_report.for_phone()["key"], first)
        self.assertEqual(stat.S_IMODE(os.stat(place_report.key_path()).st_mode), 0o600)
        self.assertNotIn(first, json.dumps(self.run_list()))

    def run_list(self):
        return subprocess.run([sys.executable, "-I", os.path.join(HERE, "places"), "list", "--json"], capture_output=True, text=True,
                              env={"HOME": HOME, "PATH": "/usr/bin:/bin", "NIGHTDRIVE_PLACES_WIFI": ""}).stdout

    def test_the_signature_is_the_phones(self):
        """The same as in the app's tests (nightdrive-companion, PlacesOnHubTests)"""
        self.assertEqual(place_report.mac("0123456789abcdef" * 4, "phone-1", "Mökki", "arrive", 1798000200, 1797996600), VECTOR)
        self.assertEqual(place_report.mac("0123456789abcdef" * 4, "phone-1", "home", "leave", 1798000200, None), VECTOR_LEAVE)

    def test_a_number_too_big_holds_up_nobody(self):
        """JSON's integers have any length, and one too big for a float raised"""
        self.watch(T, device="p2")
        big = '{"places": {"home": {"event": "arrive", "made": 1' + "0" * 400 + ', "left": 1}}}'
        self.assertEqual(self.hub(big, device="p1"), [])
        self.assertFalse(os.path.exists(self.file))
        self.assertTrue(self.hub({"home": self.signed("arrive", T + 60, device="p2")}, device="p2")[0]["told"])
        with self.assertRaises(places.PlaceError):
            self.says("arrive", int("1" + "0" * 400), now=T)

    def test_a_removed_place_goes(self):
        self.watch(T, here=["home"])
        with places.editing() as rows:
            places.remove(rows, "home")
        self.wifi([], T + 60)
        self.assertEqual(place_phone.watched(place_check.read_state()), {"work"})

    def test_refused(self):
        for bad in ({"device": "../x"}, {"device": 1}, {"event": "enter"}, {"made": "now"}, {"made": True}, {"made": None},
                    {"place": "cafe"}, {"place": "nowhere"}, {"place": ["home"]}):
            with self.assertRaises(places.PlaceError, msg=bad):
                place_report.event({"device": "p1", "place": "home", "event": "arrive", "made": T, **bad}, T, self.send)
        for bad in ({"device": ""}, {"places": None}, {"places": ["home"]}, {"places": [{}] * 101}):
            with self.assertRaises(places.PlaceError, msg=bad):
                place_report.watch({"device": "p1", "places": [], **bad}, T, self.send)
        self.assertEqual(self.signals, [])


class Command(Base):
    def run_cmd(self, *args, given=None, code=0):
        env = {"HOME": HOME, "PATH": "/usr/bin:/bin", "NIGHTDRIVE_PLACES_WIFI": "Koti"}
        p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "places"), *args], capture_output=True, text=True,
                           env=env, input=json.dumps(given) if given is not None else "")
        self.assertEqual(p.returncode, code, p.stderr)
        return json.loads(p.stdout) if p.stdout.startswith("{") else p.stdout + p.stderr

    def test_centre(self):
        got = self.run_cmd("centre", "Home", "-33.5", "-70.25", "300", "--json")
        self.assertEqual(got, {"place": "home", "centre": {"lat": -33.5, "lon": -70.25, "radius": 300}, "created": False})
        self.assertEqual(self.run_cmd("centre", "home", "60", "24", "--json")["centre"]["radius"], 300, "kept")
        self.assertTrue(self.run_cmd("centre", "cottage", "61.5", "24.1", "--json")["created"])
        self.assertIn("cottage: no networks, 150 m around 61.5, 24.1", self.run_cmd())
        self.assertIsNone(self.run_cmd("centre", "cottage", "none", "--json")["centre"])
        for bad in (("91", "0"), ("0", "181"), ("0", "0", "10"), ("nan", "0"), ("here", "0")):
            self.run_cmd("centre", "home", *bad, code=1)

    def test_a_moved_circle_is_watched_anew(self):
        self.watch(T, here=["home"])
        self.run_cmd("centre", "home", "61", "25")
        self.assertEqual(place_phone.watched(place_check.read_state()), {"work"})

    def test_claude_gets_no_position(self):
        self.watch(T)
        whole, claude = self.run_cmd("list", "--json"), self.run_cmd("list", "--json", "--for-claude")
        self.assertEqual(whole["places"][1]["centre"], CENTRE)
        self.assertEqual(claude["places"][1], {"name": "home", "wifi": ["Koti"], "here": True, "phone": True})
        self.assertNotIn("60.17", json.dumps(claude))

    def test_phone(self):
        self.assertEqual(self.run_cmd("phone", "watch", given={"device": "p1", "places": [{"place": "home"}]}),
                         {"watching": ["home"]})
        now = int(time.time())
        arrive = {"device": "p2", "place": "home", "event": "arrive", "made": now}
        self.assertIn("bus isn't up", self.run_cmd("phone", "event", given=arrive, code=3))
        self.assertEqual(list(place_check.read_state()["phones"]), ["p1"], "nothing of it kept, so it can come again")
        got = self.run_cmd("phone", "event", given={**arrive, "made": now - 2 * 86400})
        self.assertEqual(got, {"place": "home", "event": "arrive", "told": False})
        got = self.run_cmd("phone", "list")
        self.assertEqual(got["places"][1:], [{"place": "home", "centre": CENTRE}, {"place": "cafe", "centre": None}])
        self.assertIsNone(got["hub"])
        self.assertIn("one JSON object", self.run_cmd("phone", "event", given=[1], code=1))

    def test_the_card_says_both(self):
        row = {"on": "arrive", "place": "home"}
        self.assertEqual(events.card_when(row, T), "When I next arrive at home (Wi-Fi Koti, or your phone within 150 m)")


if __name__ == "__main__":
    unittest.main()
