#!/usr/bin/env python3
"""The audio watchers outlive a PipeWire restart (#4745): bt-audio-follow, jack-volume, airplay-volume and ee-follow each
follow `pactl subscribe`, which ends when pipewire-pulse restarts; they used to end with it until the next login (the
volume caps are hearing safety). Here pactl is a stub whose subscribe prints one event and ends, as a restart does, and
`sleep` is quick: each watcher must subscribe again, and bt-audio-follow still makes a new headset the output after it.
A throwaway home and runtime dir; nothing of the desktop's PipeWire is asked."""

import os
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WATCHERS = ["bt-audio-follow", "jack-volume", "airplay-volume", "ee-follow"]

# pactl: subscribe logs itself and prints the event in $PACTL_EVENT, then ends (the server went away)
PACTL = """#!/bin/bash
echo "$*" >> "$STUB_LOG"
case "$1 $2" in
  "subscribe "*) printf '%s\\n' "$PACTL_EVENT" ;;
  "list sinks") [[ $3 == short ]] && printf '5\\tbluez_output.AA_BB_CC_DD_EE_FF.1\\tmodule\\ts16le 2ch\\tIDLE\\n' ;;
  "get-sink-volume "*) echo "Volume: front-left: 20000 /  30% / -31 dB" ;;
  "get-default-sink "*) echo "alsa_output.speakers" ;;
  "list cards") [[ -e $PACTL_DOWN ]] && exit 1   # the server away
                [[ -n $PACTL_JACK ]] && printf '\\t\\theadphones: Headphones (type: Headphones, priority: 100, available)\\n' ;;
esac
exit 0
"""
QUIET = "#!/bin/bash\nexit 0\n"
STUBS = {"pactl": PACTL, "sleep": "#!/bin/bash\nexec /usr/bin/sleep 0.05\n", "pgrep": QUIET, "pkill": QUIET,
         "easyeffects": QUIET, "pw-link": QUIET, "logger": QUIET, "notify-send": QUIET, "gdbus": QUIET,
         "setsid": QUIET}


class Reconnect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = os.path.join(self.tmp.name, "bin")
        self.run_dir = os.path.join(self.tmp.name, "run")
        os.makedirs(self.bin)
        os.makedirs(self.run_dir, mode=0o700)
        for name, body in STUBS.items():
            path = os.path.join(self.bin, name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o755)
        self.log = os.path.join(self.tmp.name, "pactl.log")

    def tearDown(self):
        self.tmp.cleanup()

    def run_watcher(self, name, event, seconds=1.5, during=None, **env):
        """The pactl calls of NAME run for SECONDS with subscribe ending at once each time. during(): called meanwhile,
        instead of the sleep."""
        env = {"HOME": self.tmp.name, "PATH": self.bin + ":/usr/bin:/bin", "XDG_RUNTIME_DIR": self.run_dir,
               "STUB_LOG": self.log, "PACTL_EVENT": event, "PACTL_DOWN": os.path.join(self.tmp.name, "down"), **env}
        p = subprocess.Popen(["bash", os.path.join(HERE, name)], env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        (during or (lambda: time.sleep(seconds)))()
        alive = p.poll() is None
        os.killpg(p.pid, 9)
        p.wait()
        try:
            with open(self.log) as f:
                return alive, f.read().splitlines()
        except OSError:
            return alive, []

    def test_each_watcher_subscribes_again(self):
        for name in WATCHERS:
            with self.subTest(name):
                if os.path.exists(self.log):
                    os.remove(self.log)
                alive, calls = self.run_watcher(name, "Event 'change' on server #0")
                self.assertTrue(alive, f"{name} ended with pactl")
                self.assertGreaterEqual(sum(c.startswith("subscribe") for c in calls), 3, calls[:20])

    def test_bt_headset_becomes_the_output_after_a_restart(self):
        alive, calls = self.run_watcher("bt-audio-follow", "Event 'new' on sink #5")
        self.assertTrue(alive)
        subs = [i for i, c in enumerate(calls) if c.startswith("subscribe")]
        self.assertGreaterEqual(len(subs), 2)
        after = calls[subs[1]:]                   # the second connection's: the server came back
        self.assertIn("set-default-sink bluez_output.AA_BB_CC_DD_EE_FF.1", after)

    def test_jack_kept_while_the_server_is_away(self):
        # Headphones in the jack, PipeWire away for a while: not an unplug, which would forget what is in it, turn
        # it down to SAFE and ask again once the server is back
        state = os.path.join(self.tmp.name, ".local/state/nightdrive/jack")
        os.makedirs(state)
        with open(os.path.join(state, "current"), "w") as f:
            f.write("headphones\n")
        down = os.path.join(self.tmp.name, "down")

        def outage():
            time.sleep(0.6)
            open(down, "w").close()
            time.sleep(0.6)
            os.remove(down)
            time.sleep(0.6)
        alive, calls = self.run_watcher("jack-volume", "Event 'change' on card #1", during=outage, PACTL_JACK="1")
        self.assertTrue(alive)
        with open(os.path.join(state, "current")) as f:
            self.assertEqual(f.read().strip(), "headphones")
        self.assertFalse([c for c in calls if c.startswith("set-sink-volume")])


if __name__ == "__main__":
    unittest.main()
