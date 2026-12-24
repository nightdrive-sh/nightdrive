#!/usr/bin/env python3
"""The Podcasts window's player on the session bus (mpris.py, #5869): what it tells of what plays, and what it passes on.

    .github/ci/check.py --test plugins/podcasts/lib/mpris_test.py
"""
import json
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mprisbus  # noqa: E402

HELPER = Path(__file__).resolve().parent / "mpris.py"


class HelperTest(mprisbus.BusCase):
    EP = {"id": "a/1", "title": "The Moon", "podcast": "Night", "cover": "/c/a b.png", "secs": 100, "at": 10, "playing": False, "moving": True}

    def setUp(self):
        super().setUp()
        self.p = subprocess.Popen([sys.executable, str(HELPER)], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.p.stdout.close)
        self.addCleanup(self.p.wait)
        self.addCleanup(self.p.kill)
        self.addCleanup(self.p.stdin.close)

    def tell(self, **how):
        self.p.stdin.write(json.dumps({**self.EP, **how} if how.get("id", 1) else None) + "\n")
        self.p.stdin.flush()

    def name(self):
        return "org.mpris.MediaPlayer2.podcasts.instance%d" % self.p.pid

    def gdbus(self, method, *args):
        return subprocess.run(["gdbus", "call", "--address", self.address, "--dest", self.name(), "--object-path", "/org/mpris/MediaPlayer2",
                               "--method", "org.freedesktop.DBus.Properties." + method, *args], capture_output=True, text=True, timeout=30).stdout

    def place(self):
        """What it says itself: playerctl counts on from what it heard."""
        got = re.search(r"int64 (\d+)", self.gdbus("Get", "org.mpris.MediaPlayer2.Player", "Position"))
        return got and int(got[1]) / 1e6

    def test_what_plays(self):
        self.tell()
        self.wait(lambda: self.ctl("status") == "Paused")
        self.assertEqual(self.ctl("metadata", "--format", "{{title}}|{{artist}}|{{mpris:length}}|{{mpris:artUrl}}"),
                         "The Moon|Night|100000000|file:///c/a%20b.png")
        self.assertEqual(float(self.ctl("position")), 10)
        self.tell(playing=True)
        self.wait(lambda: self.ctl("status") == "Playing")
        self.wait(lambda: float(self.ctl("position")) > 10.3)       # it goes on by itself
        self.tell(playing=True, moving=False, at=50)
        self.wait(lambda: self.place() == 50)       # but not before its first sound
        time.sleep(0.5)
        self.assertEqual(self.place(), 50)
        self.tell(id="")
        self.wait(lambda: not self.ctl("-l"))

    def test_paused_it_keeps_quiet(self):
        """Each word would make it the one F8 plays, over the player that was really used last."""
        self.tell()
        self.wait(lambda: self.ctl("status") == "Paused")
        watch = subprocess.Popen(["gdbus", "monitor", "--address", self.address, "--dest", self.name()], stdout=subprocess.PIPE, text=True)
        self.addCleanup(watch.stdout.close)
        self.addCleanup(watch.wait)
        self.addCleanup(watch.kill)
        while "is owned by" not in watch.stdout.readline():
            pass
        self.tell(title="Another", at=70)
        self.wait(lambda: self.place() == 70)
        self.assertEqual(self.ctl("metadata", "title"), "Another")
        self.tell(title="Another", at=70, playing=True)
        said = watch.stdout.readline()          # the first word, and all of it
        self.assertIn("'Playing'", said)
        self.assertIn("Another", said)

    def test_types(self):
        self.tell()
        self.wait(lambda: self.ctl("status"))
        r = self.gdbus("GetAll", "org.mpris.MediaPlayer2")
        self.assertIn("'SupportedMimeTypes': <@as []>", r)

    def test_what_is_asked(self):
        self.tell()
        self.wait(lambda: self.ctl("status"))
        for args, said in ((["play"], "play"), (["pause"], "pause"), (["stop"], "pause"), (["play-pause"], "toggle"), (["next"], "next"),
                           (["previous"], "previous"), (["position", "5+"], "seek 5.000"), (["position", "42"], "to 42.000")):
            self.ctl(*args)
            self.assertEqual(self.p.stdout.readline().strip(), said)

    def test_goes_with_the_window(self):
        self.tell()
        self.wait(lambda: self.ctl("status"))
        self.p.stdin.close()
        self.assertEqual(self.p.wait(10), 0)

    def test_no_bus(self):
        env = {k: v for k, v in self.env.items() if k != "DBUS_SESSION_BUS_ADDRESS"}
        env["XDG_RUNTIME_DIR"] = self.dir + "/none"
        r = subprocess.run([sys.executable, str(HELPER)], env=env, stdin=subprocess.PIPE, capture_output=True, text=True, timeout=20)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
