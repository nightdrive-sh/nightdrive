"""Photos from iCloud by themselves: when a run goes, when it waits, and what the user is told (lib/icloud/auto.py, tell.py, units.py)"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud import units as cloud_units  # noqa: E402
from icloud import auto, onward, session, tell, units  # noqa: E402
from icloud_case import DAY, Case  # noqa: E402

HOUR = 3600


class When(Case):
    def test_only_when_it_is_on_and_the_network_is_fit(self):
        self.auto()                                     # nothing set up: nothing, and no failure
        self.begin()
        self.icloud.add("IMG_1.HEIC")
        self.auto()
        self.assertEqual(self.icloud.asked, [])
        self.photos("auto", "on")
        self.online = False
        self.auto()
        self.online, self.metered = True, True
        self.auto()
        self.assertEqual(self.icloud.asked, [])
        self.metered = False
        self.auto()
        self.assertEqual(len(self.files()), 1)
        self.assertEqual(self.photos("status")["last"]["photos"], 1)

    def test_a_phones_network_midway_ends_it_and_it_hasnt_failed(self):
        self.begin(auto_=True)
        first = self.icloud.add("IMG_1.HEIC", "2027-01-11 12:00")
        self.icloud.add("IMG_2.HEIC")
        self.icloud.broken[first, "original"] = lambda: setattr(self, "metered", True)
        with mock.patch.object(auto, "ASK", 0):
            self.auto()
        self.assertEqual(self.files(), ["iCloud/2027/01/IMG_1.HEIC"])
        self.assertNotIn("stop", auto.state())
        self.metered = False
        self.auto()
        self.assertEqual(len(self.files()), 2)

    def test_the_status_says_what_it_waits_for(self):
        self.metered = True
        self.begin()
        self.assertEqual(self.photos("status")["hold"], "")             # the user's own fetches wait for nothing
        self.photos("auto", "on")
        self.assertEqual(self.photos("status")["hold"], "metered")

    def test_a_new_choice_doesnt_wait_for_an_old_failure(self):
        self.begin(auto_=True)
        self.icloud.broken["open"] = "network"
        self.auto()
        self.icloud.broken = {}
        self.icloud.add("IMG_1.HEIC")
        self.auto()
        self.assertEqual(self.files(), [])
        self.photos("setup", "--all")
        self.auto()
        self.assertEqual(len(self.files()), 1)

    def test_setup_again_keeps_the_choice(self):
        self.begin(auto_=True)
        self.photos("setup", "--all")
        self.assertTrue(self.photos("status")["auto"])

    def test_a_computer_that_only_looks_at_anothers_cloud(self):
        p = self.home / ".config/nightdrive/photos-cloud.json"
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({str(self.top): {"remote": "box:Photos", "id": "0" * 32, "reads": True, "host": "other"}}))
        self.signed_in()
        for command in (("setup", "--all"), ("signin", "--stdin"), ("fetch",)):
            self.assertEqual(self.photos(*command, ok=False)["error"]["kind"], "writer")


class HowOften(Case):
    def fetches(self, ticks):
        """The ticks of the timer, 15 minutes apart, at which it fetched"""
        did = []
        for n in range(ticks):
            self.icloud.asked = []
            self.command("fetch", "--auto", "--timer")
            if self.icloud.asked:
                did.append(n)
            self.now += auto.TICK
        return did

    def test_the_timer_fetches_as_often_as_the_user_wants(self):
        self.begin(auto_=True)
        self.assertEqual(self.photos("status")["every"], 30)
        self.assertEqual(self.fetches(7), [0, 2, 4, 6])
        self.now += DAY
        self.assertEqual(self.photos("every", "15")["every"], 15)
        self.assertEqual(self.fetches(3), [0, 1, 2])
        self.now += DAY
        self.photos("every", "60")
        self.assertEqual(self.fetches(9), [0, 4, 8])
        self.photos("setup", "--all")                               # kept through other choices
        self.photos("auto", "off")
        self.assertEqual(self.photos("every")["every"], 60)
        self.assertIn("once an hour", self.command("every")[1])

    def test_one_asked_for_between_two_ticks(self):
        self.begin(auto_=True)
        self.fetches(1)
        self.now -= 600                                             # 5 min after the first
        self.photos("fetch")
        self.now += 600
        self.assertEqual(self.fetches(3), [1])

    def test_a_clock_set_back(self):
        self.begin(auto_=True)
        self.fetches(1)
        self.now -= 10 * DAY
        self.assertEqual(self.fetches(1), [0])

    def test_less_often_while_apple_asks_to_slow_down_and_as_before_after(self):
        self.begin(auto_=True)
        self.icloud.broken["page"] = "apple"
        self.assertEqual(self.fetches(63), [0, 2, 6, 14, 30, 54])   # after 30 min, 1, 2, 4, and at most 6 hours
        self.icloud.broken = {}
        self.assertEqual(self.fetches(20), [15, 17, 19])            # the 6 hours that had begun, and then as always
        self.assertEqual(self.said, [])

    def test_each_run_that_ended_is_counted(self):
        self.begin()
        self.photos("fetch")
        self.icloud.broken["open"] = "network"
        self.photos("fetch", ok=False)
        self.icloud.broken["open"] = "signin"
        self.photos("fetch", ok=False)
        self.assertEqual(self.photos("status")["ended"], 3)


class Onward(Case):
    def setUp(self):
        super().setUp()
        self.began, self.at_work = [], []
        for patch in (mock.patch.object(onward.uploads, "start", lambda root, args: self.began.append(args)),
                      mock.patch.object(onward.state, "running", lambda _: bool(self.at_work) and self.at_work.pop()), mock.patch.object(onward, "LOOK", 0)):
            patch.start()
            self.addCleanup(patch.stop)

    def cloud(self, **more):
        p = self.home / ".config/nightdrive/photos-cloud.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({str(self.top): {"remote": "box:Photos", "id": "0" * 32, **more}}))
        record = onward.state.path("0" * 32)
        if not record.exists():
            onward.state.State.make(record, "0" * 32, str(self.top)).close()

    def test_what_came_goes_to_the_cloud_at_once(self):
        self.begin(auto_=True)
        self.icloud.add("IMG_1.HEIC")
        self.auto()
        self.assertEqual(self.began, [])                            # no cloud
        self.cloud()
        self.auto()
        self.assertEqual(self.began, [])                            # nothing new
        self.icloud.add("IMG_2.HEIC")
        self.at_work = [True, True]                                 # one that had looked before it came
        self.auto()
        self.assertEqual((self.began, self.at_work), ([["upload", "--auto"]], []))
        self.cloud(auto=False)
        self.icloud.add("IMG_3.HEIC")
        self.auto()
        self.assertEqual(len(self.began), 1)

    def test_what_came_before_it_was_cut_short_too(self):
        self.begin(auto_=True)
        self.cloud()
        older = self.icloud.add("IMG_1.HEIC", "2027-01-09 12:00")
        self.icloud.add("IMG_2.HEIC")
        self.icloud.broken[older, "original"] = "apple"
        self.auto()
        self.assertEqual((len(self.files()), self.photos("status")["came"]), (1, 1))
        self.assertEqual(self.began, [["upload", "--auto"]])


class Told(Case):
    def test_an_expired_session_is_told_of_once(self):
        self.begin(auto_=True)
        self.icloud.add("IMG_1.HEIC")
        self.icloud.broken["open"] = "signin"
        for _ in range(30):
            self.auto()
            self.now += HOUR
        self.assertEqual([topic for topic, _ in self.said], ["signin"])
        self.assertEqual(self.icloud.asked, ["open"] * 2)               # once a day whether it is taken again, which asks for no code
        self.assertEqual(self.photos("status")["signed"], "expired")
        self.icloud.broken = {}
        auto.signed()
        self.auto()
        self.assertEqual((len(self.files()), self.photos("status")["signed"]), (1, "yes"))

    def test_expiring_in_the_middle(self):
        self.begin(auto_=True)
        self.icloud.broken["page"] = "signin"
        self.auto()
        self.assertEqual([topic for topic, _ in self.said], ["signin"])

    def test_a_day_of_failures_is_told_of_once_until_it_goes_well(self):
        self.begin(auto_=True)
        self.icloud.broken["open"] = "network"
        for _ in range(23):
            self.auto()
            self.now += HOUR
        self.assertEqual(self.said, [])
        for _ in range(40):
            self.auto()
            self.now += HOUR
        self.assertEqual([topic for topic, _ in self.said], ["error"])
        self.assertLess(len(self.icloud.asked), 16)                     # less often each time
        self.assertEqual(self.photos("status")["trouble"]["kind"], "network")
        self.icloud.broken = {}
        self.now += DAY
        self.auto()
        self.assertIsNone(self.photos("status")["trouble"])

    def test_a_photo_that_never_comes(self):
        self.begin(auto_=True)
        id = self.icloud.add("IMG_1.HEIC")
        self.icloud.add("IMG_2.HEIC")
        self.icloud.broken[id, "original"] = "part"
        for _ in range(60):
            self.auto()
            self.now += HOUR
        self.assertEqual([(topic, d["count"]) for topic, d in self.said], [("error", 1)])
        self.assertIn("IMG_1.HEIC", self.said[0][1]["text"])
        self.assertEqual(self.files(), ["iCloud/2027/01/IMG_2.HEIC"])

    def test_what_the_user_saw_isnt_told_again(self):
        self.begin(auto_=True)
        self.icloud.broken["open"] = "signin"
        self.assertEqual(self.photos("fetch", ok=False)["error"]["kind"], "signin")
        self.now += 2 * DAY
        self.auto()
        self.assertEqual(self.said, [])

    def test_what_a_closed_window_didnt_see_is_told(self):
        self.begin(auto_=True)
        self.icloud.broken["open"] = "signin"
        self.photos("fetch", "--apart", ok=False)
        self.assertEqual([topic for topic, _ in self.said], ["signin"])

    def test_the_signals_are_in_the_catalogue(self):
        known = {s["name"]: s["data"].keys() for s in json.loads((Path(__file__).resolve().parents[1] / "signals.json").read_text())["signals"]}
        tell.signin(self.now)
        tell.error(self.now, "why", 1)
        for topic, data in self.said:
            self.assertEqual(data.keys(), known[f"photos.icloud.{topic}"])


class Timer(Case):
    def test_follows_the_choice_and_the_session(self):
        did = []
        with mock.patch.object(cloud_units, "own_home", return_value=True), mock.patch.object(cloud_units, "_systemctl", lambda *a: did.append(a[0])):
            self.begin()
            self.photos("auto")
            self.assertEqual(did, ["disable"])
            self.photos("auto", "on")
            self.assertEqual(did[1:], ["link", "enable"])
            self.photos("signout")
            self.assertEqual(did[3:], ["disable"])
        self.assertFalse(session.folder().exists())
        self.assertEqual([self.photos("status")[k] for k in ("signed", "auto", "setUp")], ["no", False, True])

    def test_off_ends_the_timers_fetch_and_not_the_users(self):
        self.begin(auto_=True)
        for what, ended in ((units.AUTO, 1), ("fetch", 0)):
            with mock.patch.object(units.progress, "read", return_value={"what": what, "pid": 4242}), \
                    mock.patch.object(units.Path, "read_bytes", return_value=b"python3 photos.py"), mock.patch.object(units.os, "kill") as kill:
                units.stop(by_itself=True)
            self.assertEqual(kill.call_count, ended)

    def test_started_for_the_window(self):
        began = []
        with mock.patch.object(cloud_units, "apart", lambda root, args, *_: began.append(args)):
            self.assertEqual(self.photos("start", ok=False)["error"]["kind"], "setup")
            self.begin()
            self.photos("start", "--auto")
            self.photos("start")
            self.assertEqual(began, [["icloud", "fetch", "--auto"], ["icloud", "fetch", "--apart"]])
            with units.progress.Now("icloud", units.AUTO):
                self.photos("start")                                    # one that goes on will do
            with units.progress.Now("icloud", "look"):
                self.assertEqual(self.photos("start", ok=False)["error"]["kind"], "busy")
            self.photos("signout")
            self.assertEqual(self.photos("start", ok=False)["error"]["kind"], "signin")
        self.assertEqual(len(began), 2)

    def test_stopped_whoever_began_it(self):
        for what in (units.AUTO, "fetch"):
            with mock.patch.object(units.progress, "read", return_value={"what": what, "pid": 4242}), \
                    mock.patch.object(units.Path, "read_bytes", return_value=b"python3 photos.py"), mock.patch.object(units.os, "kill") as kill:
                self.photos("stop")
            self.assertEqual(kill.call_count, 1)

    def test_never_from_a_throwaway_home(self):
        with mock.patch.object(cloud_units, "_systemctl", side_effect=AssertionError("the user's units")):
            self.begin(auto_=True)
            units.follow()

    def test_the_units_name_what_there_is(self):
        folder = Path(__file__).resolve().parents[1] / "systemd"
        self.assertIn("photos icloud fetch --auto --timer\n", (folder / f"{units.UNIT}.service").read_text())
        self.assertIn(f"OnUnitInactiveSec={auto.TICK // 60}min\n", (folder / f"{units.UNIT}.timer").read_text())


if __name__ == "__main__":
    unittest.main()
