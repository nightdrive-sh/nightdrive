"""The claim that lets one computer take a phone's recording in (recorder_claim.py, #5515), against the Hub in memory
(testhub.py): the first claim wins and the others are told whose it is, a computer's own claim is its own again but
not renewed, a claim older than STALE is taken over once while its m4a is on the Hub and left once it was taken in, a
removed one is free, and with no Hub joined every recording is this computer's.

    .github/ci/check.py --test config/hub/lib/recorder_claim_test.py
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import recorder_claim as rc  # noqa: E402
import testhub  # noqa: E402

DEV, NAME = "iphone-1a2b", "2026-12-20 09.14 iPhone 3f2a"


class ClaimTest(unittest.TestCase):
    def setUp(self):
        hub = testhub.TestHub()
        self.stop_hub = hub.stop
        self.a, self.b = hubclient.Client(hub.url), hubclient.Client(hub.url)
        os.environ["NIGHTDRIVE_HOST"] = "pc"

    def tearDown(self):
        os.environ.pop("NIGHTDRIVE_HOST", None)
        self.a.close()
        self.b.close()
        self.stop_hub()

    def test_first_wins(self):
        self.assertEqual((rc.MINE, ""), rc.claim(self.a, DEV, NAME, "aaa"))
        self.assertEqual((rc.ELSEWHERE, "pc"), rc.claim(self.b, DEV, NAME, "bbb"))
        # Tried again (ffmpeg failed on it): still its own, and still not the other's
        self.assertEqual((rc.MINE, ""), rc.claim(self.a, DEV, NAME, "aaa"))
        self.assertEqual(rc.ELSEWHERE, rc.claim(self.b, DEV, NAME, "bbb")[0])
        # Another recording is a claim of its own
        self.assertEqual((rc.MINE, ""), rc.claim(self.b, DEV, NAME + " 2", "bbb"))

    def put_m4a(self):
        body = b"the phone's recording"
        return self.a.put(rc.COLLECTION, "%s/%s.m4a" % (DEV, NAME), body, 0, hashlib.sha256(body).hexdigest())

    def test_stale_claim_taken_over_once(self):
        self.put_m4a()
        old = time.time() - rc.STALE - 60
        self.assertEqual(rc.MINE, rc.claim(self.a, DEV, NAME, "aaa", now=old)[0])
        # Tried again on the computer that keeps failing: its claim isn't renewed, so it still runs out
        self.assertEqual(rc.MINE, rc.claim(self.a, DEV, NAME, "aaa")[0])
        self.assertEqual(rc.MINE, rc.claim(self.b, DEV, NAME, "bbb")[0])
        self.assertEqual(rc.ELSEWHERE, rc.claim(self.a, DEV, NAME, "aaa")[0])
        self.assertEqual("bbb", json.loads(self.a.get(rc.COLLECTION, "%s/%s.claim" % (DEV, NAME)).body)["by"])

    def test_stale_claim_on_one_taken_in_is_left(self):
        # The winner's deletion reached the Hub while this computer slept, and it imports before its sync
        v = self.put_m4a()["version"]
        self.a.delete(rc.COLLECTION, "%s/%s.m4a" % (DEV, NAME), v)
        self.assertEqual(rc.MINE, rc.claim(self.a, DEV, NAME, "aaa", now=time.time() - rc.STALE - 60)[0])
        self.assertEqual((rc.ELSEWHERE, "pc"), rc.claim(self.b, DEV, NAME, "bbb"))

    def test_removed_claim_is_free(self):
        self.assertEqual(rc.MINE, rc.claim(self.a, DEV, NAME, "aaa")[0])
        st = self.a.get(rc.COLLECTION, "%s/%s.claim" % (DEV, NAME))
        self.a.delete(rc.COLLECTION, "%s/%s.claim" % (DEV, NAME), st.version)
        self.assertEqual(rc.MINE, rc.claim(self.b, DEV, NAME, "bbb")[0])

    def test_no_hub_is_this_computers(self):
        with tempfile.TemporaryDirectory() as home:
            env = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                   "XDG_CONFIG_HOME": os.path.join(home, ".config"),
                   "XDG_STATE_HOME": os.path.join(home, ".local/state")}
            done = subprocess.run([sys.executable, "-I", rc.__file__, DEV, NAME], env=env, capture_output=True,
                                  text=True, timeout=30)
            self.assertEqual(0, done.returncode, done.stderr)


if __name__ == "__main__":
    unittest.main()
