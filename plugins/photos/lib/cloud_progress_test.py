"""Photos Cloud's runs outside the window: how far one is, one that is stopped or killed, and the timer that starts them"""
import json
import os
import signal
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))
import library  # noqa: E402
from cloud import Stop, conf, progress, state, units  # noqa: E402
from cloud_case import Case, Server  # noqa: E402
from waituntil import until  # noqa: E402

SIZE = 6_000_000        # of each of three files: together well over what a slow Server lets through at once


class Progress(Case):
    def slow_upload(self):
        """An upload begun that takes minutes, unless the server is told to hurry: (the server, the cloud's id)"""
        for n in range(3):
            self.add(f"{n}.mov", os.urandom(SIZE))
        server = Server(self, slow="100k")
        self.set_up("box:")
        self.photos("start", "upload")
        return server, conf.get(str(self.top))["id"]

    def test_a_copy_tells_how_far_it_is(self):
        server, id_ = self.slow_upload()
        seen = []

        def look():
            got = progress.read(id_)
            if got and got not in seen[-1:]:
                seen.append(got)
            return got

        def between():
            return [g["bytes"] for g in seen if 0 < g.get("bytes", 0) < 3 * SIZE]
        until(lambda: look() and len(between()) > 1, "two looks at a copy half way", said=lambda: str(seen))
        server.hurry()
        until(lambda: not look(), "the upload's end", said=lambda: str(seen))
        self.assertEqual(between(), sorted(between()))
        self.assertEqual({(g["of"], g["all"]) for g in seen if "of" in g}, {(3, 3 * SIZE)})
        self.assertEqual(self.photos("status")["cloud"]["count"], 3)

    def test_sending_turned_off_ends_a_run_and_the_next_goes_on(self):
        server, id_ = self.slow_upload()
        until(lambda: (progress.read(id_) or {}).get("bytes"), "a copy on its way")
        self.photos("start", "upload")                                              # it is on its way already
        self.assertIn("at work", self.photos("start", "verify", ok=False)["error"]["text"])
        self.photos("auto", "off")
        until(lambda: not state.running(id_), "the run's end")
        self.assertEqual(self.photos("status")["now"], None)
        server.hurry()
        # rclone's server still has the beginnings open for a moment, and won't have them moved: a later run's work
        until(lambda: not self.photos("upload")["failed"], "an upload with nothing failed")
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
