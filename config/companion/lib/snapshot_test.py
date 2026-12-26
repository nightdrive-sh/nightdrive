"""The sessions' snapshot on the Hub (snapshot.py, #4073): what goes in it and what not, when it is written, against
the Hub in memory (config/hub/lib/testhub.py).

    .github/ci/check.py --test config/companion/lib/snapshot_test.py
"""
import json
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snapshot  # noqa: E402
import testhub  # noqa: E402  (config/hub/lib, on the path through snapshot)

ASKING = {
    "id": "0xa1", "dir": "/home/u/Projects/ferry", "project": "ferry", "name": "Relay port", "topic": "Relay port",
    "state": "waiting", "wants": True, "since": 100, "started": 90, "done": False, "asks": "input needed",
    "last": "x" * 5000,
    "question": {"request": "abc123", "questions": [
        {"question": "Keep the old port?", "header": "Port", "multiSelect": False,
         "options": [{"label": "Keep", "description": "as a fallback"}, {"label": "Drop", "description": ""}]}]},
}
PERMISSION = {
    "id": "run-77", "project": "Nightdrive", "name": "#4073 Snapshot", "run": True, "task": 4073, "pm": False,
    "parentTask": 4072, "parentTitle": "Hub",
    "state": "permission", "last": "Bash: ls",
    "permission": {"tool": "Bash", "what": "nightdrive sandbox check", "request": "r9", "allow": True, "review": False},
}
LONG = {"id": "0xb2", "project": "mail", "state": "permission",
        "permission": {"tool": "Write", "what": "", "request": "r1", "allow": False, "review": True}}


class PublicTest(unittest.TestCase):
    def test_only_what_the_page_shows(self):
        got = snapshot.public([ASKING, PERMISSION, LONG])
        a, p, w = got
        for s in got:
            self.assertNotIn("dir", s)
            self.assertNotIn("wants", s)
        self.assertEqual(len(a["last"]), snapshot.MAX_LAST)
        self.assertNotIn("request", a["question"])          # the id that answers it stays on the computer
        self.assertEqual(a["question"]["questions"][0]["options"][1]["label"], "Drop")
        self.assertEqual(p["permission"], {"tool": "Bash", "what": "nightdrive sandbox check"})
        self.assertEqual((p["task"], p["run"]), (4073, True))
        self.assertEqual((p["parentTask"], p["parentTitle"]), (4072, "Hub"))   # the task it is inside (#4501)
        # a request shown only after Review: neither its text nor the Review's
        self.assertEqual(w["permission"], {"tool": "Write", "what": ""})

    def test_the_document(self):
        d = json.loads(snapshot.document(snapshot.public([PERMISSION]), "desk", 1700000000.5))
        self.assertEqual((d["format"], d["host"], d["at"]), (1, "desk", 1700000000500))


class WriterTest(unittest.TestCase):
    def setUp(self):
        self.hub = testhub.TestHub()
        self.cfg = {"url": self.hub.url}
        self.addCleanup(self.hub.stop)
        for name, value in (("MIN_GAP", 0.3), ("HEARTBEAT", 30)):
            p = mock.patch.object(snapshot, name, value)
            p.start()
            self.addCleanup(p.stop)

    def writer(self):
        return snapshot.Writer(name="desk", config=lambda: self.cfg)

    def on_hub(self):
        body = self.hub.live("companion").get("desk/sessions.json")
        return json.loads(body) if body else None

    def wait_for(self, check, seconds=3):
        end = time.time() + seconds
        while time.time() < end:
            if check():
                return True
            time.sleep(0.02)
        return False

    def test_written_when_changed_at_most_once_a_gap(self):
        w = self.writer()
        w.offer([ASKING])
        self.assertTrue(self.wait_for(lambda: self.on_hub()))
        self.assertEqual(self.on_hub()["sessions"][0]["question"]["questions"][0]["question"], "Keep the old port?")
        first_at = time.time()
        w.offer([ASKING, PERMISSION])           # changed at once: it waits for the gap since the last write
        self.assertTrue(self.wait_for(lambda: len(self.on_hub()["sessions"]) == 2))
        self.assertGreaterEqual(time.time() - first_at, 0.25)
        version = self.hub.mem.version
        w.offer([ASKING, PERMISSION])           # the same again: nothing new
        time.sleep(0.5)
        self.assertEqual(self.hub.mem.version, version)

    def clocked(self):
        """A writer with a clock of its own that never writes by itself: due() is what is looked at"""
        w = snapshot.Writer(name="desk", clock=lambda: self.now, config=lambda: self.cfg, pressing=snapshot.pressing)
        w.thread = True
        self.now = 1000.0
        return w

    def test_a_state_change_does_not_wait_for_the_gap(self):
        with mock.patch.object(snapshot, "MIN_GAP", 60):
            w = self.clocked()
            w.offer([{"id": "a", "state": "working", "last": "one"}])
            self.assertTrue(w.flush())
            self.now += 2
            w.offer([{"id": "a", "state": "working", "last": "two"}])
            self.assertEqual(w.due(), 58)                       # what it says goes with the gap
            w.offer([{"id": "a", "state": "waiting", "last": "two"}])
            self.assertEqual(w.due(), snapshot.QUICK_GAP - 2)
            w.offer([{"id": "a", "state": "working", "last": "two"}, {"id": "b", "state": "working"}])
            self.assertEqual(w.due(), snapshot.QUICK_GAP - 2)   # a new session too

    def test_a_failure_before_the_network_came_back_is_forgotten(self):
        w = self.clocked()
        w.offer([ASKING])
        real, self.cfg = self.cfg, {"url": "http://127.0.0.1:9"}
        with mock.patch("builtins.print"), mock.patch.object(snapshot, "MIN_GAP", 60):
            self.assertFalse(w.write())
            self.assertTrue(w.failing())
            self.assertEqual(w.due(), 60)
            self.now += snapshot.FAILED_FOR         # a sleep tries again sooner than the thread
            self.assertFalse(w.failing())
            self.assertGreater(w.due(), 0)
            w.back()
            self.assertEqual(w.due(), 0)
            # one that hung since before the sleep and fails only after the network is back
            with mock.patch.object(snapshot.hubclient.Client, "put",
                                   side_effect=lambda *a: w.back() or (_ for _ in ()).throw(snapshot.hubclient.Offline("x"))):
                self.assertFalse(w.write())
            self.assertEqual((w.due(), w.failing()), (0, False))
        self.cfg = real
        self.assertTrue(w.write())

    def test_a_flapping_state_does_not_flood_the_hub(self):
        with mock.patch.object(snapshot, "MIN_GAP", 60):
            w = self.clocked()
            writes, end, i = 0, self.now + 3600, 0
            while self.now < end:
                w.offer([{"id": "a", "state": ("working", "waiting")[i % 2]}])
                self.now, i = self.now + w.due(), i + 1
                self.assertTrue(w.write())
                writes += 1
            self.assertLessEqual(writes, 2 * 60 + snapshot.QUICK_MANY)

    def test_flush_writes_now(self):
        w = self.writer()
        w.written_at = time.time()              # as if just written: the thread would wait for the gap
        w.written = []
        w.latest = (snapshot.public([PERMISSION]), time.time())
        self.assertTrue(w.flush())
        self.assertEqual(self.on_hub()["sessions"][0]["task"], 4073)

    def test_a_file_already_on_the_hub(self):
        # written by this computer's server before it restarted: its version isn't known, the 409 tells it
        self.writer().offer([ASKING])
        self.assertTrue(self.wait_for(lambda: self.on_hub()))
        w = self.writer()
        w.latest = (snapshot.public([PERMISSION]), time.time())
        self.assertTrue(w.flush())
        self.assertEqual(self.on_hub()["sessions"][0]["id"], "run-77")

    def test_no_hub(self):
        w = snapshot.Writer(name="desk", config=lambda: None)
        self.assertFalse(w.joined())
        w.latest = (snapshot.public([ASKING]), time.time())
        self.assertFalse(w.flush())

    def test_hub_out_of_reach(self):
        self.hub.stop()
        w = self.writer()
        w.latest = (snapshot.public([ASKING]), time.time())
        with mock.patch("builtins.print"):
            self.assertFalse(w.flush())
        self.assertGreater(w.due(), 0)          # still to be written, but after a gap: not at the next look

    def test_a_failed_write_waits_through_offers(self):
        # the page open offers a look every 1.5 s, each waking the thread: an unreachable Hub got a put each time (#4779)
        self.hub.stop()
        w = self.writer()
        puts = []
        real = snapshot.hubclient.Client.put

        def put(client, *a, **k):
            puts.append(1)
            return real(client, *a, **k)
        with mock.patch.object(snapshot.hubclient.Client, "put", put), mock.patch("builtins.print"), \
                mock.patch.object(snapshot, "MIN_GAP", 5):
            w.offer([ASKING])
            self.assertTrue(self.wait_for(lambda: puts))
            for i in range(10):
                w.offer([ASKING, PERMISSION] if i % 2 else [ASKING])
                time.sleep(0.05)
            self.assertEqual(len(puts), 1)
            self.assertGreater(w.due(), 3)


if __name__ == "__main__":
    unittest.main()
