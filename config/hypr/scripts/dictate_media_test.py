"""Tests for dictate-media (#3812): what plays while you dictate is paused, lowered or muted, and after it only what it
changed goes back.

playerctl and pactl are stand-ins on PATH: they answer from files in the throwaway home and log how they were called,
so no real player or sound stream is touched. dictate's key-down mark (dictate-held) is made by hand.
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "dictate-media")
MIC = os.path.join(HERE, "dictate-mic")

STREAMS = [
    {"index": 7, "corked": False, "mute": False,
     "volume": {"front-left": {"value": 65536}, "front-right": {"value": 32768}}},
    {"index": 8, "corked": True, "mute": False, "volume": {"mono": {"value": 65536}}},   # paused: left alone
    {"index": 9, "corked": False, "mute": True, "volume": {"mono": {"value": 65536}}},   # muted before: stays so
]


class DictateMedia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, "bin")
        os.mkdir(self.bin)
        self.log = os.path.join(self.tmp, "calls.log")
        self.tool("playerctl", f'''echo "playerctl $*" >> {self.log}
[[ $1 == -a ]] && cat {self.tmp}/players''')
        self.tool("pactl", f'''echo "pactl $*" >> {self.log}
[[ $1 == -f ]] && cat {self.tmp}/streams.json''')
        self.players("deck Playing", "firefox.instance12 Paused", "spotify Playing")
        with open(os.path.join(self.tmp, "streams.json"), "w") as f:
            json.dump(STREAMS, f)
        self.held(True)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def tool(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write("#!/bin/bash\n" + body + "\n")
        os.chmod(path, 0o755)

    def players(self, *lines):
        with open(os.path.join(self.tmp, "players"), "w") as f:
            f.write("".join(line + "\n" for line in lines))

    def held(self, down):
        path = os.path.join(self.tmp, "dictate-held")
        if down:
            open(path, "w").close()
        elif os.path.exists(path):
            os.remove(path)

    def run_cmd(self, *args, script=SCRIPT):
        env = {"PATH": self.bin + ":/usr/bin:/bin", "HOME": self.tmp, "XDG_RUNTIME_DIR": self.tmp}
        return subprocess.run([script, *args], capture_output=True, text=True, env=env, timeout=10)

    def calls(self):
        """The calls that change something (not the listings), and empties the log"""
        try:
            with open(self.log) as f:
                lines = f.read().splitlines()
        except OSError:
            return []
        os.remove(self.log)
        return [c for c in lines if " -a status" not in c and " -f json" not in c]

    def use(self, mode):
        self.assertEqual(self.run_cmd("set", mode).returncode, 0)

    def test_pause_is_the_default_and_plays_back_only_what_played(self):
        self.assertEqual(json.loads(self.run_cmd("--json").stdout)["mode"], "pause")
        self.run_cmd("hold")
        self.assertEqual(self.calls(), ["playerctl -p deck pause", "playerctl -p spotify pause"])
        self.held(False)
        self.run_cmd("release")
        self.assertEqual(self.calls(), ["playerctl -p deck play", "playerctl -p spotify play"])
        self.run_cmd("release")   # a second stop has nothing left to give back
        self.assertEqual(self.calls(), [])

    def test_a_second_hold_adds_to_the_first(self):
        self.run_cmd("hold")
        self.players("deck Paused", "mpv Playing")   # started during the dictation, by hand
        self.run_cmd("hold")
        self.calls()
        self.run_cmd("release")
        self.assertEqual(self.calls(), ["playerctl -p deck play", "playerctl -p spotify play", "playerctl -p mpv play"])

    def test_hold_after_the_key_is_let_go_does_nothing(self):
        # A quick tap: the stop's release ran before the hold got to it
        self.held(False)
        self.run_cmd("hold")
        self.assertEqual(self.calls(), [])
        self.run_cmd("release")
        self.assertEqual(self.calls(), [])

    def test_lower_takes_playing_streams_to_a_tenth_of_their_loudness_and_back(self):
        self.use("lower")
        self.run_cmd("hold")
        # 10 % of the amplitude is the cube root on PulseAudio's raw scale: 0.464 of it
        self.assertEqual(self.calls(), ["pactl set-sink-input-volume 7 30419 15209",
                                        "pactl set-sink-input-volume 9 30419"])
        self.run_cmd("release")
        self.assertEqual(self.calls(), ["pactl set-sink-input-volume 7 65536 32768",
                                        "pactl set-sink-input-volume 9 65536"])

    def test_mute_leaves_what_was_muted_before(self):
        self.use("mute")
        self.run_cmd("hold")
        self.assertEqual(self.calls(), ["pactl set-sink-input-mute 7 1"])
        self.run_cmd("release")
        self.assertEqual(self.calls(), ["pactl set-sink-input-mute 7 0"])

    def test_lower_leaves_it_to_a_daemon_that_still_ducks(self):
        # A Voxtype daemon started before #3812 ducks by itself: lowering twice would restore the wrong volume
        with open(os.path.join(self.tmp, "voxtype-config.toml"), "w") as f:
            f.write("[audio]\nduck_media = true\n")
        self.use("lower")
        self.run_cmd("hold")
        self.assertEqual(self.calls(), [])

    def test_keep_changes_nothing(self):
        self.use("keep")
        self.run_cmd("hold")
        self.run_cmd("release")
        self.assertEqual(self.calls(), [])

    def test_an_unknown_mode_is_refused(self):
        self.assertEqual(self.run_cmd("set", "loud").returncode, 2)
        self.assertEqual(json.loads(self.run_cmd("--json").stdout)["mode"], "pause")

    def test_dictate_mic_keeps_the_choice_when_it_saves(self):
        self.use("mute")
        self.assertEqual(self.run_cmd("off", "usb", script=MIC).returncode, 0)
        with open(os.path.join(self.tmp, ".config/nightdrive/dictation.json")) as f:
            s = json.load(f)
        self.assertEqual(s["media"], "mute")
        self.assertIn("usb", s["off"])


if __name__ == "__main__":
    unittest.main()
