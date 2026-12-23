"""Photos Cloud's uploads by themselves: when one runs and when it waits, what the user is told of one that doesn't go well, how
far one is, and a run that outlives the window"""
import contextlib
import io
import json
import os
import signal
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import library  # noqa: E402
import photos  # noqa: E402
from cloud import Stop, auto, conf, progress, remote, run, state, tell, units  # noqa: E402
from cloud_case import Case, Server  # noqa: E402

T = 1_800_000_000


class Auto(Case):
    def setUp(self):
        super().setUp()
        self.said = []
        self.now = T
        for patch in (mock.patch.object(tell, "emit", lambda topic, data: self.said.append((topic.rpartition(".")[2], data))),
                      mock.patch.object(auto, "now", lambda: self.now),
                      mock.patch.object(auto, "_online", lambda: self.online), mock.patch.object(auto, "_metered", lambda: self.metered)):
            patch.start()
            self.addCleanup(patch.stop)
        self.online, self.metered = True, False

    def begin(self, remote_=None):
        self.add("a.jpg")
        self.set_up(remote_)
        self.id = conf.get(str(self.top))["id"]

    def command(self, *args):
        """photos cloud … in this process, where the time and the network are the test's"""
        out, err = io.TextIOWrapper(io.BytesIO(), write_through=True), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = photos.main(["cloud", *args])
        self.assertSafe()
        return code, out.buffer.getvalue().decode(), err.getvalue()

    def auto(self):
        code, out, _ = self.command("upload", "--auto")
        self.assertEqual((code, out), (0, ""))
        return set(self.cloud())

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

    def test_a_kept_photo_whose_fetch_was_cut_comes(self):
        self.begin()
        self.auto()
        with state.beside(self.id) as st:
            st.db.execute("UPDATE photos SET here = 0")
        (self.top / "a.jpg").unlink()
        conf.write(conf.states() / f"keep-{self.id}.json", {"a.jpg": ""})
        self.auto()
        self.assertTrue((self.top / "a.jpg").exists())

    def test_many_gone_are_on_record_until_said(self):
        self.begin()
        for n in range(60):
            self.add(f"many/{n}.jpg")
        self.auto()
        for n in range(60):
            (self.top / f"many/{n}.jpg").unlink()
        self.auto()
        self.assertEqual(self.photos("status")["held"], 60)
        self.photos("upload", "--deleted")
        self.assertEqual(self.photos("status")["held"], 0)


class Progress(Case):
    def test_a_copy_tells_how_far_it_is(self):
        for n in range(3):
            self.add(f"{n}.mov", os.urandom(2_000_000))
        Server(self, slow="1M")
        self.set_up("box:")
        self.photos("start", "upload")
        id_, seen = conf.get(str(self.top))["id"], []
        end = time.monotonic() + 40
        while time.monotonic() < end and not (seen and progress.read(id_) is None):
            got = progress.read(id_)
            if got and got != (seen or [None])[-1]:
                seen.append(got)
            time.sleep(0.1)
        between = [g["bytes"] for g in seen if 0 < g.get("bytes", 0) < 6_000_000]
        self.assertTrue(between, seen)
        self.assertEqual(between, sorted(between))
        self.assertEqual({(g["of"], g["all"]) for g in seen if "of" in g}, {(3, 6_000_000)})
        self.assertEqual(self.photos("status")["cloud"]["count"], 3)

    def test_sending_turned_off_ends_a_run_and_the_next_goes_on(self):
        for n in range(3):
            self.add(f"{n}.mov", os.urandom(2_000_000))
        Server(self, slow="500k")
        self.set_up("box:")
        self.photos("start", "upload")
        id_, end = conf.get(str(self.top))["id"], time.monotonic() + 20
        while not (progress.read(id_) or {}).get("bytes"):
            self.assertLess(time.monotonic(), end)
            time.sleep(0.1)
        self.assertFalse(self.photos("start", "upload", ok=False)["failed"])        # one at a time
        self.photos("auto", "off")
        while state.running(id_):
            self.assertLess(time.monotonic(), end)
            time.sleep(0.1)
        self.assertEqual(self.photos("status")["now"], None)
        # rclone's server still has the beginnings open for a moment, and won't have them moved: a later run's work
        while self.photos("upload")["failed"]:
            self.assertLess(time.monotonic(), end + 60)
        self.assertMirrored()

    def test_what_a_killed_run_left_is_not_one(self):
        self.set_up()
        id_ = conf.get(str(self.top))["id"]
        progress.file(id_).write_text(json.dumps({"what": "upload", "pid": 2 ** 22 + 1}))
        self.assertIsNone(progress.read(id_))
        progress.file(id_).write_text("{")
        self.assertIsNone(progress.read(id_))

    def test_stop_leaves_another_program_alone(self):
        """A run that was killed, whose number another program has now"""
        self.set_up()
        id_ = conf.get(str(self.top))["id"]
        progress.file(id_).write_text(json.dumps({"what": "upload", "pid": os.getpid()}))
        with mock.patch.object(Path, "read_bytes", return_value=b"python3\0something.py"), mock.patch.object(os, "kill") as kill:
            units.stop(id_)
        self.assertNotIn(signal.SIGTERM, [c.args[1] for c in kill.call_args_list])

    def test_a_look_does_not_stop_a_run(self):
        self.set_up()
        id_ = conf.get(str(self.top))["id"]
        self.assertFalse(state.running(id_))
        with state.locked(id_):
            self.assertTrue(state.running(id_))
            with self.assertRaises(Stop), state.locked(id_):
                pass


class Units(Case):
    def test_the_timer_follows_the_settings(self):
        did = []
        with mock.patch.object(units, "_systemctl", lambda *a: did.append(a[0])), mock.patch.object(units, "own_home", lambda: True):
            units.follow()
            self.assertEqual(did, ["disable"])
            self.set_up()
            did.clear()
            units.follow()
            conf.choose(str(library.root()), auto=False)
            units.follow()
            self.assertEqual(did, ["link", "enable", "disable"])
            with mock.patch.dict(os.environ, PHOTOS_DIR=str(self.top)):
                units.follow()
            self.assertEqual(len(did), 3)

    def test_a_throwaway_home_leaves_the_users_units_alone(self):
        with mock.patch.object(units.subprocess, "run", side_effect=AssertionError("systemctl")):
            self.assertFalse(units.own_home())
            units.follow()


if __name__ == "__main__":
    unittest.main()
