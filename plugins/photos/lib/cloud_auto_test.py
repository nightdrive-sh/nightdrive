"""Photos Cloud's uploads by themselves: when one runs and when it waits, and what the user is told of one that doesn't go well"""
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud import Stop, auto, rebuild, remote, run, state, units  # noqa: E402
from cloud_auto_case import Auto, T  # noqa: E402
from cloud_case import Server  # noqa: E402


class When(Auto):
    def test_sends_what_is_new_only_when_it_may(self):
        self.assertEqual(self.command("upload", "--auto")[0], 0)        # no cloud yet: nothing, and no failure
        self.begin()
        self.assertEqual(self.auto(), {"a.jpg"})
        self.add("b.jpg")
        self.command("auto", "off")
        self.assertEqual(self.auto(), {"a.jpg"})
        self.set_up()                                                   # the choice is kept
        self.assertEqual(self.auto(), {"a.jpg"})
        self.command("auto", "on")
        self.assertEqual(self.auto(), {"a.jpg", "b.jpg"})

    def test_the_window_is_told_how_often_the_timer_runs(self):
        """"Starts within 15 min" follows the timer's own file, as another interval there would show"""
        self.begin()
        self.assertEqual(self.photos("status")["every"], 15)
        (self.home / f"{units.UNIT}.timer").write_text("[Timer]\nOnBootSec=5min\nOnUnitInactiveSec=40min\n")
        with mock.patch.object(units, "SYSTEMD", self.home):
            self.assertEqual(units.every(), 40)         # `photos` is a process of its own, which has the real one

    def test_asks_nothing_of_the_cloud_when_nothing_is_new(self):
        self.begin()
        self.auto()
        with mock.patch.object(remote.Remote, "_rclone", side_effect=AssertionError("the cloud was asked")):
            self.auto()
        self.assertIsNone(auto.failing(self.id))

    def test_waits_for_the_network(self):
        Server(self)
        self.begin("box:")
        self.online = False
        self.assertEqual(self.auto(), set())
        self.online, self.metered = True, True
        self.assertEqual(self.auto(), set())
        self.assertIsNone(auto.failing(self.id))        # it hasn't failed
        self.metered = False
        self.assertEqual(self.auto(), {"a.jpg"})

    def test_a_phones_network_midway_ends_it(self):
        Server(self)
        self.begin("box:")
        for n in range(3):
            self.add(f"{n}.jpg")
        real = remote.Remote.copy

        def copy(there, *args):
            real(there, *args)
            self.metered = True
        with mock.patch.object(run, "BATCH", 1), mock.patch.object(remote.Remote, "copy", copy):
            self.assertEqual(len(self.auto()), 1)
        self.assertIsNone(auto.failing(self.id))
        with state.beside(self.id) as st:
            self.assertIsNone(st["error"])
        self.metered = False
        self.assertEqual(len(self.auto()), 4)

    def test_tries_less_often_while_it_fails_and_tells_after_a_day(self):
        self.begin()
        away = self.home / "away"
        self.box.rename(away)
        tries = []
        for _ in range(4 * 30):         # 30 hours of the timer's
            before = auto.failing(self.id)
            self.command("upload", "--auto")
            if auto.failing(self.id) != before:
                tries.append(self.now - T)
            self.now += 900
        self.assertEqual(tries[:6], [0, 900, 2700, 6300, 13500, 20700])
        self.assertEqual([k for k, _ in self.said], ["error"])
        self.assertGreaterEqual(auto.failing(self.id)["until"] - T, 86400)
        away.rename(self.box)
        self.now += 7200
        self.assertEqual(self.auto(), {"a.jpg"})
        self.assertIsNone(auto.failing(self.id))

    def test_a_night_asleep_after_one_failure_is_not_a_day_of_them(self):
        self.begin()
        self.box.rename(self.home / "away")
        self.auto()
        self.now += 2 * 86400
        self.auto()
        self.assertEqual(self.said, [])

    def test_a_photo_that_never_goes_is_told_of(self):
        self.begin()
        self.add("b.jpg")
        (self.box / "b.jpg").write_bytes(b"somebody else's")
        for _ in range(16):
            self.auto()
            self.now += 7200
        self.assertEqual([k for k, _ in self.said], ["error"])
        self.assertIn("b.jpg", self.said[0][1]["text"])
        self.assertEqual(self.said[0][1]["count"], 1)

    def test_a_photo_that_never_goes_does_not_hold_up_the_others(self):
        self.begin()
        (self.box / "a.jpg").write_bytes(b"somebody else's")
        for _ in range(6):
            self.auto()
            self.now += 7200
        self.auto()
        runs = auto.failing(self.id, "some")["runs"]
        self.add("new.jpg")
        self.now += 900
        self.assertIn("new.jpg", self.auto())
        self.assertEqual(auto.failing(self.id, "some")["runs"], runs)           # a.jpg hasn't been tried again
        self.assertIn("a.jpg", [p["file"] for p in self.photos("status")["problems"]])
        (self.box / "a.jpg").unlink()
        self.auto()
        self.assertFalse((self.box / "a.jpg").exists())
        self.now += 7200
        self.assertIn("a.jpg", self.auto())
        self.assertIsNone(auto.failing(self.id, "some"))

    def test_a_photo_that_never_goes_does_not_hide_that_nothing_does(self):
        self.begin()
        (self.box / "a.jpg").write_bytes(b"somebody else's")
        for _ in range(16):
            self.auto()
            self.now += 7200
        self.assertEqual([k for k, _ in self.said], ["error"])
        self.box.rename(self.home / "away")
        self.add("b.jpg")
        self.auto()
        self.assertEqual(auto.failing(self.id)["until"], self.now + 900)        # a first failure, tried again soon
        for _ in range(16):
            self.auto()
            self.now += 7200
        self.assertEqual([k for k, _ in self.said], ["error"] * 2)
        (self.home / "away").rename(self.box)
        self.assertIn("b.jpg", self.auto())
        self.assertIsNone(auto.failing(self.id))

    def test_a_full_cloud_is_told_of_at_once_and_once(self):
        self.begin()
        self.add("b.jpg")
        for _ in range(3):
            self.fault.write_text("copy full\n")
            self.auto()
            self.now += 7200
        self.assertEqual([k for k, _ in self.said], ["full"])

    def test_a_broken_record_is_told_of_after_a_day(self):
        self.begin()
        self.record().unlink()
        for _ in range(16):
            self.auto()
            self.now += 7200
        self.assertEqual([k for k, _ in self.said], ["error"])
        self.assertIn("rebuild", self.said[0][1]["text"])

    def test_a_clock_set_back_does_not_hold_it_up(self):
        self.begin()
        self.box.rename(self.home / "away")
        self.now = T + 10 * 365 * 86400
        self.auto()
        self.now = T
        self.assertTrue(auto.due(self.id))

    def test_a_mismatch_is_told_of(self):
        self.begin()
        self.add("b.jpg")
        self.auto()
        self.had.clear()
        (self.box / "a.jpg").write_bytes(b"rotten")
        with mock.patch.object(self, "assertSafe"):
            self.assertEqual(self.command("verify")[0], 1)
        self.assertEqual([(k, d["count"], d["lost"]) for k, d in self.said], [("mismatch", 1, 0)])

    def test_one_started_in_the_window_stops_at_a_phones_network_too(self):
        Server(self)
        self.begin("box:")
        for n in range(3):
            self.add(f"{n}.jpg")
        real = remote.Remote.copy

        def copy(there, *args):
            real(there, *args)
            self.metered = True
        with mock.patch.object(run, "BATCH", 1), mock.patch.object(remote.Remote, "copy", copy):
            self.assertEqual(self.command("upload")[0], 1)
            self.assertEqual(len(self.cloud()), 1)
            self.assertEqual(self.command("upload")[0], 0)      # there already, and asked for: all of it
        self.assertEqual(len(self.cloud()), 4)

    def test_how_a_run_ended_that_the_record_does_not_know(self):
        self.begin()
        with mock.patch.object(run, "upload", side_effect=Stop("setup", "rclone isn't there")):
            self.auto()
        self.assertEqual(self.photos("status")["ended"], {"what": "upload", "kind": "setup", "text": "rclone isn't there"})
        self.now += 900
        self.auto()
        self.assertIsNone(self.photos("status")["ended"])
        self.record().unlink()
        self.box.rename(self.home / "away")
        with mock.patch.object(self, "assertSafe"):
            self.photos("rebuild", ok=False)
            got = self.photos("status", ok=False)
            self.assertEqual((got["ended"]["what"], got["error"]["kind"]), ("rebuild", "state"))
        (self.home / "away").rename(self.box)
        with mock.patch.object(rebuild, "_found", side_effect=sqlite3.OperationalError("database or disk is full")):
            self.assertEqual(self.command("rebuild")[0], 1)
        self.assertIn("disk is full", self.photos("status", ok=False)["ended"]["text"])
        self.photos("rebuild")
        self.assertIsNone(self.photos("status")["ended"])


if __name__ == "__main__":
    unittest.main()
