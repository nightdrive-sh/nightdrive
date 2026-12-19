"""The phone's recordings through a Hub (recorder_in_rule.py, #5511), the Hub in memory (testhub.py): an m4a the phone
put in `recorder-in` (DEVICE/NAME.m4a) is pulled by a computer with Recorder, taken in as NAME.wav (incoming.py,
started after the pull), and the next sync sends the WAV to `recorder` and the m4a's deletion to `recorder-in`, which
is how the phone knows, many at once too (not held as a mass deletion). A stray file isn't pulled, a computer
without Recorder gets nothing, and of two with it only the one that claimed it takes it in (#5515).

    .github/ci/check.py --test config/hub/lib/recorder_in_sync_test.py
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import devices  # noqa: E402
import testhub  # noqa: E402

NAME = "2026-12-20 09.14 iPhone 3f2a"


def m4a(seconds=1):
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "a.m4a")
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=330:d=%d" % seconds,
                        "-ac", "1", "-c:a", "aac", "-b:a", "64k", out], check=True)
        with open(out, "rb") as f:
            return f.read()


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg (ffmpeg-free)")
class RecorderInSyncTest(unittest.TestCase):
    def setUp(self):
        hub = testhub.TestHub()
        self.url, self.stop_hub = hub.url, hub.stop
        self.pc, self.other = devices.Device("pc"), devices.Device("other")
        self.rec = os.path.join(self.pc.home, "Recordings")
        os.makedirs(self.rec)                       # a recordings folder: this computer has Recorder
        self.pc.env["RECORDINGS_DIR"] = self.rec
        self.pc.env["XDG_RUNTIME_DIR"] = os.path.join(self.pc.home, "run")     # no bus there: no signal reaches one
        os.makedirs(self.pc.env["XDG_RUNTIME_DIR"])
        self.hub = hubclient.Client(self.url)

    def tearDown(self):
        self.hub.close()
        self.pc.close()
        self.other.close()
        self.stop_hub()

    def phone_put(self, path, body):
        self.hub.put("recorder-in", path, body, 0, hashlib.sha256(body).hexdigest())

    def live(self, collection):
        out = {}
        for changes, _ in self.hub.changes(collection, 0):
            for c in changes:
                out[c["path"]] = not c["deleted"]
        return sorted(p for p, alive in out.items() if alive)

    def test_taken_in_and_its_deletion_tells_the_phone(self):
        self.phone_put("iphone-1a2b/%s.m4a" % NAME, m4a())
        self.phone_put("loose.m4a", b"not in a device's folder")
        self.pc.run("join", self.url)
        self.other.run("join", self.url)
        self.pc.sync()
        wav = os.path.join(self.rec, NAME + ".wav")
        deadline = time.time() + 30
        while not os.path.exists(wav) and time.time() < deadline:
            time.sleep(0.2)
        self.assertTrue(os.path.exists(wav), "the import didn't make the WAV")
        incoming = os.path.join(self.pc.home, ".local/state/recorder/incoming")
        while os.path.exists(os.path.join(incoming, "iphone-1a2b", NAME + ".m4a")) and time.time() < deadline:
            time.sleep(0.2)
        self.pc.sync()
        self.assertEqual(["iphone-1a2b/%s.claim" % NAME, "loose.m4a"], self.live("recorder-in"))
        self.assertIn(NAME + ".wav", self.live("recorder"))
        # A computer without Recorder pulls nothing of it
        self.other.sync()
        self.assertFalse(os.path.exists(os.path.join(self.other.home, ".local/state/recorder/incoming")))

    def test_many_taken_in_at_once_arent_held(self):
        # A week of ideas with no computer on: more than the sync's guard on deletions (sync.DELETE_GUARD)
        sound = m4a()
        names = ["2026-12-%02d 09.00 iPhone" % d for d in range(1, 23)]
        for n in names:
            self.phone_put("iphone-1a2b/%s.m4a" % n, sound)
        self.pc.run("join", self.url)
        self.pc.sync()
        incoming = os.path.join(self.pc.home, ".local/state/recorder/incoming")
        deadline = time.time() + 60
        while os.path.isdir(incoming) and os.listdir(incoming) and time.time() < deadline:
            time.sleep(0.2)
        status = self.pc.sync()
        self.assertEqual([], [p for p in self.live("recorder-in") if p.endswith(".m4a")])
        self.assertFalse(status["collections"]["recorder-in"].get("held_deletes"))
        self.assertEqual(len(names), len([p for p in self.live("recorder") if p.endswith(".wav")]))

    def test_one_computer_takes_it_in(self):
        """Two computers with Recorder pull it within seconds: the one that claimed it on the Hub converts it, the
        other leaves its m4a to that one's deletion (#5515)."""
        other_rec = os.path.join(self.other.home, "Recordings")
        os.makedirs(other_rec)
        self.other.env.update(RECORDINGS_DIR=other_rec, XDG_RUNTIME_DIR=os.path.join(self.other.home, "run"))
        os.makedirs(self.other.env["XDG_RUNTIME_DIR"])
        self.pc.env["NIGHTDRIVE_HOST"], self.other.env["NIGHTDRIVE_HOST"] = "pc", "other"
        self.phone_put("iphone-1a2b/%s.m4a" % NAME, m4a())
        self.pc.run("join", self.url)
        self.other.run("join", self.url)
        self.pc.sync()
        self.other.sync()       # before the pc's next sync: the m4a is still on the Hub
        deadline = time.time() + 30
        logs = {d: os.path.join(d.home, ".local/state/recorder/incoming.log") for d in (self.pc, self.other)}

        def read(path):
            try:
                with open(path, encoding="utf-8") as f:
                    return f.read()
            except OSError:
                return ""

        def said(dev, what):
            return what in read(logs[dev])
        while not (said(self.pc, "Took in") and said(self.other, "takes in")) and time.time() < deadline:
            time.sleep(0.2)
        self.assertTrue(said(self.pc, "Took in " + NAME))
        self.assertTrue(said(self.other, "pc takes in " + NAME), read(logs[self.other]))
        # Never converted there: its WAV is the pc's, which may have come through the Hub already
        self.assertFalse(said(self.other, "Took in"), read(logs[self.other]))
        other_m4a = os.path.join(self.other.home, ".local/state/recorder/incoming/iphone-1a2b", NAME + ".m4a")
        self.pc.sync()
        self.other.sync()
        self.assertFalse(os.path.exists(other_m4a))
        self.assertEqual([NAME + ".wav"], os.listdir(other_rec))
        self.assertEqual([NAME + ".wav"], [p for p in self.live("recorder") if p.endswith(".wav")])
        self.assertEqual([], [p for p in self.live("recorder-in") if p.endswith(".m4a")])


if __name__ == "__main__":
    unittest.main()
