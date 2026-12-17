"""A file changed here while the sync is fetching the Hub's version of it (#4678): neither side's change is lost.

- Recorder: a recording saved under the name of one being downloaded is kept as "NAME (host).wav" (sync_big.place
  looks again just before the fetched file goes in place, and takes an empty name only with a link, which never
  replaces a file come in the meantime), not replaced.
- Inbox: a message archived here while the sync brings its sender's update: the archive holds Inbox's lock from its
  read to its write, and the sync takes it to write (InboxRule.locked), so the message has both on every computer.

    .github/ci/check.py --test config/hub/lib/during_sync_test.py
"""
import os
import socket
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))    # python3 -I leaves the script's folder out

import devices  # noqa: E402
import testhub  # noqa: E402
from inbox_sync_test import M1, Inbox  # noqa: E402
from recorder_sync_test import Recordings, wav  # noqa: E402

INBOX_LIB = os.path.join(devices.LIB, "..", "..", "inbox")

# B's sync, a recording saved under the name it fetches once the download is done and before it is put in place
SAVED_DURING = """
import os, sys
sys.path.insert(0, sys.argv[1])
import cli, transfer
was = transfer.download
def download(*a, **k):
    out = was(*a, **k)
    with open(os.environ["SAVE_AS"], "wb") as f:
        f.write(bytes.fromhex(os.environ["SAVE_DATA"]))
    return out
transfer.download = download
sys.exit(cli.main(["sync", "--json"]))
"""

# B's archive of a message, stopped between its read and its write
STOPPED = """
import os, sys, time
sys.path.insert(0, sys.argv[1])
import store
was = store.save
def save(*a, **k):
    open(os.environ["GATE"], "w").close()
    while not os.path.exists(os.environ["GATE"] + ".go"):
        time.sleep(0.01)
    return was(*a, **k)
store.save = save
store.set_archived(sys.argv[2])
"""

# B's sync, the recording saved in the moment between the sync's last look and its move
SAVED_AT_THE_MOVE = """
import os, sys
sys.path.insert(0, sys.argv[1])
import cli
real, came = os.link, []
def link(src, dst):
    if dst == os.environ["SAVE_AS"] and not came:
        came.append(dst)
        with open(dst, "wb") as f:
            f.write(bytes.fromhex(os.environ["SAVE_DATA"]))
    return real(src, dst)
os.link = link
sys.exit(cli.main(["sync", "--json"]))
"""


class DuringSync(unittest.TestCase):
    def setUp(self):
        self.hub = testhub.TestHub()
        self.addCleanup(self.hub.stop)
        self.a, self.b = devices.Device("a"), devices.Device("b")
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)

    def join_both(self):
        for d in (self.a, self.b):
            d.run("join", self.hub.url)

    def test_a_recording_saved_while_one_of_its_name_is_fetched_is_kept(self):
        self.saved_during(SAVED_DURING)

    def test_a_recording_saved_as_the_fetched_one_goes_in_is_kept(self):
        self.saved_during(SAVED_AT_THE_MOVE)

    def saved_during(self, script):
        ra, rb = Recordings(self.a), Recordings(self.b)
        self.join_both()
        ra.save("Meeting", wav("a's"))
        self.a.sync()
        env = dict(self.b.env, SAVE_AS=os.path.join(rb.root, "Meeting.wav"), SAVE_DATA=wav("b's").hex())
        r = subprocess.run([sys.executable, "-I", "-c", script, devices.LIB], env=env, capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        mine = "Meeting (%s).wav" % socket.gethostname().split(".")[0]
        self.assertEqual(rb.names(), sorted(["Meeting.wav", mine]))
        self.b.sync()
        self.a.sync()
        for rec in (ra, rb):
            self.assertEqual(rec.read("Meeting.wav"), wav("a's"))
            self.assertEqual(rec.read(mine), wav("b's"))

    def test_a_message_archived_while_its_update_comes_keeps_both(self):
        ia, ib = Inbox(self.a), Inbox(self.b)
        ia.post(M1, "Title 1")
        self.join_both()
        ia.change(M1, title="Title 2", updated="2026-12-02T14:00:00+02:00")
        self.a.sync()
        gate = os.path.join(self.b.home, "gate")
        p = subprocess.Popen([sys.executable, "-I", "-c", STOPPED, INBOX_LIB, M1], env=dict(self.b.env, GATE=gate),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(p.kill)
        until = time.time() + 30
        while not os.path.exists(gate):
            self.assertIsNone(p.poll(), "it ended before its write")
            self.assertLess(time.time(), until)
            time.sleep(0.01)
        sync = subprocess.Popen([sys.executable, "-I", devices.CLI, "sync", "--json"], env=self.b.env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(sync.kill)
        try:
            sync.wait(2)        # what it did before the lock: wrote A's update, which the archive then wrote over
        except subprocess.TimeoutExpired:
            pass
        open(gate + ".go", "w").close()
        _, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 0, err)
        _, err = sync.communicate(timeout=60)
        self.assertEqual(sync.returncode, 0, err)
        self.b.sync()
        self.a.sync()
        for i, name in ((ia, "a"), (ib, "b")):
            msg = i.msg(M1)
            self.assertEqual(msg["title"], "Title 2", name)
            self.assertTrue(msg["archived_at"], name)


if __name__ == "__main__":
    unittest.main()
