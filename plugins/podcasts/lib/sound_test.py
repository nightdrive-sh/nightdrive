#!/usr/bin/env python3
"""An episode heard (#5740): lib/play.py's own sound, from the made-up server into a null sink of a PipeWire of the
test's own (the kit's audio_test.py), so nothing comes from the speakers. To its end, from a place on, and silent at once
when the window ends it.

    .github/ci/check.py --test plugins/podcasts/lib/sound_test.py
"""
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path[:0] = [str(LIB), str(LIB.parents[2] / "config/quickshell/kit")]
import audio_test  # noqa: E402
import testfeeds  # noqa: E402

SECS = 5
SLACK = 0.25        # s: an MP3's own edges


@unittest.skipUnless(not audio_test.MISSING, "needs " + ", ".join(audio_test.MISSING))
class SoundTest(unittest.TestCase):
    tearDownClass = classmethod(audio_test.PlaysToTheEnd.tearDownClass.__func__)

    @classmethod
    def setUpClass(cls):
        audio_test.PlaysToTheEnd.setUpClass.__func__(cls)       # its PipeWire
        cls.feeds = testfeeds.Feeds()
        cls.addClassCleanup(cls.feeds.close)
        sound = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=440:d=%d" % SECS, "-f", "mp3", "-"], capture_output=True, check=True).stdout
        cls.feeds.files["/tone.mp3"] = sound
        address = cls.feeds.put("tone", testfeeds.item("t1", secs=SECS, url=cls.feeds.url + "/tone.mp3"))
        home = tempfile.mkdtemp(dir=cls.tmp)
        cls.pod = testfeeds.Listener({**cls.env, "HOME": home}, cls.feeds)
        for name in ("XDG_DATA_HOME", "XDG_CACHE_HOME", "NIGHTDRIVE_PODCASTS_SILENT"):
            cls.pod.env.pop(name, None)
        cls.pod("subscribe", address)
        cls.ep = cls.pod("new")[0]["id"]

    def heard(self, start, stop_at=None):
        """(seconds of tone heard, the player's last words)"""
        rec = self.files / "rec.wav"
        r = subprocess.Popen(["parec", "-d", "test.monitor", "--file-format=wav", "--format=s16le", "--rate=48000", "--channels=2", str(rec)], env=self.env)
        try:
            time.sleep(0.5)
            p = subprocess.Popen([sys.executable, str(LIB / "play.py"), self.ep, str(start)], env=self.pod.env, stdout=subprocess.PIPE, text=True)
            last = {}
            for line in p.stdout:
                last = json.loads(line)
                if stop_at and last.get("at", 0) >= stop_at:
                    p.kill()
                    break
            p.stdout.close()
            p.wait(20)
            time.sleep(3)           # parec's own buffer
        finally:
            r.terminate()
            r.wait(5)
        return audio_test.heard(str(rec)), last

    def test_to_its_end(self):
        secs, last = self.heard(0)
        self.assertAlmostEqual(secs, SECS, delta=SLACK)
        self.assertTrue(last.get("end"), last)

    def test_from_a_place_on(self):
        self.assertAlmostEqual(self.heard(3)[0], SECS - 3, delta=SLACK)

    def test_paused(self):
        secs, last = self.heard(0, stop_at=2)
        self.assertAlmostEqual(secs, last["at"], delta=0.6)       # what was heard is where it goes on from


if __name__ == "__main__":
    unittest.main()
