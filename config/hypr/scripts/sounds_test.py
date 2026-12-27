"""Tests for sounds' loudness (#4547): every sound plays apart from the volume WirePlumber remembers for the Notification
role, at the level chosen in Settings › Notifications.

pw-play and pactl are stand-ins on PATH: they log how they were called, so nothing is heard.
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "sounds")
FILES = os.path.join(HERE, "../../../sounds")


class Sounds(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.log = os.path.join(self.tmp, "calls.log")
        os.mkdir(os.path.join(self.tmp, "bin"))
        for name, body in (("pw-play", f'printf "%s\\n" "$@" > {self.log}'), ("pactl", "echo '[]'")):
            path = os.path.join(self.tmp, "bin", name)
            with open(path, "w") as f:
                f.write("#!/bin/bash\n" + body + "\n")
            os.chmod(path, 0o755)
        share = os.path.join(self.tmp, ".local/share/nightdrive")
        os.makedirs(share)
        os.symlink(os.path.realpath(FILES), os.path.join(share, "sounds"))

    def sounds(self, *args):
        env = {**os.environ, "HOME": self.tmp, "PATH": os.path.join(self.tmp, "bin") + ":" + os.environ["PATH"]}
        return subprocess.run([SCRIPT, *args], env=env, capture_output=True, text=True)

    def played(self, *args):
        """pw-play's arguments for `sounds ARGS`"""
        r = self.sounds(*args)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        with open(self.log) as f:
            return f.read().splitlines()

    def volume(self, *args):
        a = self.played(*args)
        return float(a[a.index("--volume") + 1])

    def test_no_sound_takes_the_remembered_volume(self):
        for args in (["play", "regular"], ["play", "urgent"], ["alarm"], ["event", "volume"], ["event", "lock"],
                     ["session", "done"], ["file", "/x.wav"]):
            with self.subTest(args):
                a = self.played(*args)
                self.assertIn("--media-role=Notification", a)
                self.assertEqual(a[a.index("-P") + 1], "{ state.restore-props = false }")
                self.assertEqual(a[a.index("--volume") + 1], "1.0000")

    def target(self, default, *names):
        """The output a sound is sent to, None for the current one"""
        path = os.path.join(self.tmp, "bin", "pactl")
        with open(path, "w") as f:
            f.write(f'#!/bin/bash\n[[ $1 == get-default-sink ]] && echo {default} || echo \'{json.dumps([{"name": n} for n in names])}\'\n')
        a = self.played("event", "lock")
        return a[a.index("--target") + 1] if "--target" in a else None

    def test_a_mac_s_speakers(self):
        room = "raop_sink.living-room"
        for speakers in ("audio_effect.j414-convolver", "sgv2.voicing.j716"):       # Asahi's, Aurora's
            with self.subTest(speakers):
                self.assertEqual(self.target(room, room, speakers), speakers)
                self.assertIsNone(self.target(speakers, room, speakers))
        # Aurora's inner nodes aren't one to play on
        self.assertIsNone(self.target(room, room, "sgv2.speaker.j716", "sgv2.hold.j716"))

    def test_level(self):
        self.assertEqual(self.sounds("level").stdout, "100\n")
        self.sounds("system", "on")
        self.assertEqual(self.sounds("level", "40").returncode, 0)
        self.assertEqual(self.sounds("level").stdout, "40\n")
        self.assertEqual(self.sounds("system").stdout, "on\n")   # the file's other lines stay
        for args in (["play", "regular"], ["event", "volume"], ["session", "done"], ["file", "/x.wav"]):
            self.assertEqual(self.volume(*args), 0.064)
        self.assertEqual(self.volume("alarm"), 1)   # an alarm must be heard

    def test_a_wrong_level_is_refused_or_ignored(self):
        for v in ("0", "101", "40%", "-5", "loud"):
            self.assertEqual(self.sounds("level", v).returncode, 2)
        os.makedirs(os.path.join(self.tmp, ".local/state/nightdrive"))
        with open(os.path.join(self.tmp, ".local/state/nightdrive/sounds"), "w") as f:
            f.write("level 900\n")
        self.assertEqual(self.sounds("level").stdout, "100\n")

    def test_choices_from_before_move_into_the_shared_settings(self):
        os.makedirs(os.path.join(self.tmp, ".local/state/nightdrive"))
        with open(os.path.join(self.tmp, ".local/state/nightdrive/sounds"), "w") as f:
            f.write("regular none\nlevel 40\nsystem off\n")
        self.assertEqual(self.sounds("level").stdout, "40\n")
        self.assertEqual(self.sounds("regular").stdout, "none\n")
        self.assertEqual(self.sounds("system").stdout, "off\n")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, ".local/state/nightdrive/sounds")))
        self.sounds("urgent", "none")
        with open(os.path.join(self.tmp, ".config/nightdrive/settings/notifications.json")) as f:
            self.assertEqual(json.load(f), {"sound_level": 40, "sound_regular": "none", "sound_system": "off",
                                            "sound_urgent": "none"})


if __name__ == "__main__":
    unittest.main()
